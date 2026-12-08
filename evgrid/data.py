"""Build the five-year hourly panel.

REAL       weather (ERA5), IEX 15-minute DAM Apr-21..Jan-24 and Jan-26..Mar-26
PROXY      IEX prices Feb-24..Dec-25: published levels with analogue intraday shapes
SIMULATED  charging and swap demand, weather forecast error, battery state of health
DERIVED    solar and wind generation from real weather
"""
import numpy as np
import pandas as pd

from .config import CACHE, END, KEYS, PROCESSED, RAW, START, Params

IDX = pd.date_range(START, END, freq="h", inclusive="left")

# DAM monthly levels (INR/kWh). Reported or derived from reported year-on-year changes
# for Apr, May, Aug, Sep, Oct; the rest are assumed so that FY26 averages the reported 3.86.
DAM_FY26 = {4: 5.20, 5: 4.12, 6: 3.91, 7: 4.18, 8: 3.99, 9: 3.56, 10: 2.67, 11: 3.07, 12: 3.80}
DAM_FY25_AVG = 4.47

FESTIVE = """2021-11-04 2022-10-24 2023-11-12 2024-10-31 2025-10-20 2021-10-15 2022-10-05
2023-10-24 2024-10-12 2025-10-02 2022-03-18 2023-03-08 2024-03-25 2025-03-14 2026-03-04""".split()
FIXED_HOLIDAYS = [(1, 1), (1, 26), (5, 1), (8, 15), (10, 2), (12, 25)]


def holiday_flags(idx):
    day = idx.normalize()
    fixed = np.array([(m, d) in FIXED_HOLIDAYS for m, d in zip(idx.month, idx.day)])
    festive = pd.to_datetime(FESTIVE)
    eve = day.isin(festive - pd.Timedelta(days=1)) | day.isin(festive - pd.Timedelta(days=2))
    return (fixed | day.isin(festive)).astype(float), eve.astype(float)


def scale_to_mean(values, target, cap=10.0):
    lo, hi = 0.05, 20.0
    for _ in range(40):
        mid = (lo + hi) / 2
        if np.minimum(values * mid, cap).mean() < target:
            lo = mid
        else:
            hi = mid
    return np.minimum(values * lo, cap)


def build_prices():
    real = pd.concat([pd.read_parquet(RAW / "iex_dam_15min_2021_2024.parquet").p,
                      pd.read_parquet(RAW / "iex_dam_15min_2026q1.parquet").set_index("ts").p])
    real = real.astype(float).resample("h").mean().reindex(IDX)
    source = np.where(real.notna(), "REAL", "PROXY")

    def shape(a, b):
        x = real.loc[a:b]
        return x.groupby(x.index.hour).mean().values / x.mean()

    evolution = shape("2026-01-01", "2026-03-31") / shape("2023-01-01", "2023-03-31")
    proxy = pd.read_parquet(RAW / "iex_daily_proxy_2022_2025.parquet").p.astype(float)

    out = real.copy()
    for day in pd.date_range("2024-02-01", "2025-12-31"):
        fy26 = day >= pd.Timestamp("2025-04-01")
        a = day.replace(year=2023 if day.month > 1 else 2024, day=min(day.day, 28))
        a += pd.Timedelta(days=(day.weekday() - a.weekday() + 3) % 7 - 3)  # same weekday
        v = real.loc[a:a + pd.Timedelta(hours=23)].values
        v = v / v.mean() * evolution ** (1.0 if fy26 else 0.4)
        if fy26:
            month = real.loc[f"{a:%Y-%m}"]
            day_level = real.loc[a:a + pd.Timedelta(hours=23)].mean() / month.mean()
            level = DAM_FY26[day.month] * day_level
        else:
            level = proxy.get(day, 4.2) * 1.06
        out.loc[day:day + pd.Timedelta(hours=23)] = scale_to_mean(v, min(level, 9.5))

    m = (IDX >= "2024-04-01") & (IDX < "2025-04-01")
    out[m] = scale_to_mean(out[m].values, DAM_FY25_AVG)
    for month, level in DAM_FY26.items():
        m = (IDX.year == 2025) & (IDX.month == month)
        out[m] = scale_to_mean(out[m].values, level)
    return out.values, source


def ar1(rng, n, rho, sd):
    e = rng.normal(0, sd * np.sqrt(1 - rho * rho), n)
    x = np.empty(n)
    x[0] = rng.normal(0, sd)
    for i in range(1, n):
        x[i] = rho * x[i - 1] + e[i]
    return x


def bump(h, mu, width):
    d = (h - mu + 12) % 24 - 12
    return np.exp(-0.5 * (d / width) ** 2)


def pv_cf(ghi, temp):
    cell = temp + 0.03 * ghi
    return np.clip(1.3 * ghi / 1000 * (1 - 0.004 * (cell - 25)) * 0.84, 0, 1)


def wind_cf(v):
    cf = np.clip((v ** 3 - 3 ** 3) / (10.5 ** 3 - 3 ** 3), 0, 1)
    return np.where(v > 25, 0, cf)


def build(p=Params(), seed=7):
    wx = pd.read_parquet(RAW / "weather_era5_hourly.parquet")
    wx["site"] = wx.site.astype(str)
    sites = {s: g.set_index("ts").reindex(IDX) for s, g in wx.groupby("site")}
    rng = np.random.default_rng(seed)
    n, hour, dow = len(IDX), IDX.hour.values, IDX.day_of_week.values
    weekend = dow >= 5
    holiday, eve = holiday_flags(IDX)
    years = np.asarray((IDX - pd.Timestamp("2025-10-01")) / pd.Timedelta(days=365))
    trend = (1 + p.growth) ** years
    national_shock = np.repeat(ar1(rng, n // 24, 0.7, 0.04), 24)

    # Intraday shapes by customer segment
    retail = (0.12 + 0.55 * bump(hour, 9.5, 1.8) + 1.0 * bump(hour, 19.5, 2.2)
              + 0.35 * bump(hour, 14, 2.5))
    ride = (0.25 + 0.8 * bump(hour, 14, 1.8) + 0.9 * bump(hour, 22, 1.8)
            + 0.5 * bump(hour, 6, 1.3))
    logistics = (0.2 + 0.75 * bump(hour, 13, 1.6) + 1.0 * bump(hour, 20.5, 1.9)
                 + 0.45 * bump(hour, 8, 1.3))
    retail, ride, logistics = [s / s[:24].mean() for s in (retail, ride, logistics)]
    # DC segment mix (retail, ride-hail, logistics)
    mix = np.array([[.35, .45, .20], [.35, .40, .25], [.30, .50, .20],
                    [.40, .40, .20], [.45, .30, .25]])

    panel = []
    for c, key in enumerate(KEYS):
        city, sol, win = sites[f"city_{key}"], sites[f"solar_{key}"], sites[f"wind_{key}"]
        temp, rain = city.temp.values.astype(float), city.rain.values.astype(float)
        hot = np.clip(temp - 28, 0, None)
        cold = np.clip(15 - temp, 0, None)
        rain3 = pd.Series(rain).rolling(3, min_periods=1).sum().values
        wet = np.tanh(rain3 / 6)

        w_retail = np.where(weekend, 1.18, 0.94) * (1 + .10 * holiday + .28 * eve) * (1 - .18 * wet)
        w_ride = np.where(weekend, 1.06, 0.98) * (1 - .05 * holiday + .20 * eve) * (1 + .14 * wet)
        w_log = np.where(dow == 6, 0.62, 1.06) * (1 - .25 * holiday + .22 * eve) * (1 - .08 * wet)
        heat = 1 + 0.017 * hot + 0.008 * cold  # cabin cooling and lower range

        local = np.repeat(ar1(rng, n // 24, 0.55, 0.06), 24) + ar1(rng, n, 0.85, 0.05)
        event = np.ones(n)
        for start in rng.choice(n - 8, 5 * 14, replace=False):  # unannounced local events
            event[start:start + 5] *= rng.uniform(1.15, 1.4)

        dc = (mix[c, 0] * retail * w_retail + mix[c, 1] * ride * w_ride
              + mix[c, 2] * logistics * w_log)
        sw = 0.55 * ride * w_ride + 0.45 * logistics * w_log
        common = heat * trend * event * np.exp(national_shock + local)
        dc = dc * common * np.exp(rng.normal(0, .035, n))
        sw = sw * common * np.exp(rng.normal(0, .035, n))
        fy26 = IDX >= "2025-04-01"
        dc *= p.dc_avg[c] / dc[fy26].mean()
        sw *= p.swap_avg[c] / sw[fy26].mean()

        ghi, wind = sol.ghi.values.astype(float), win.wind.values.astype(float)
        sol_t = sol.temp.values.astype(float)

        # Numerical weather prediction as it would stand at 10:00 on D-1
        cloud_err = np.exp(ar1(rng, n, .92, .17) * (0.4 + sol.cloud.values / 100))
        fc_ghi = np.clip(ghi * cloud_err, 0, 1150)
        fc_wind = np.clip(wind + ar1(rng, n, .93, 1.1), 0, None)
        fc_temp = temp + ar1(rng, n, .9, 1.1)
        fc_rain = np.clip(rain3 * np.exp(ar1(rng, n, .9, .7)), 0, None)

        avail = 0.97 + 0.02 * np.tanh(ar1(rng, n, .98, 1.0))  # plant availability
        panel.append(pd.DataFrame(dict(
            ts=IDX, cluster=c, dc=dc, swap=sw,
            solar=p.solar_mw[c] * pv_cf(ghi, sol_t) * avail,
            wind=p.wind_mw[c] * wind_cf(wind) * avail,
            temp=temp, rain=rain, ghi=ghi, wind_speed=wind,
            fc_temp=fc_temp, fc_rain=fc_rain, fc_ghi=fc_ghi, fc_wind=fc_wind,
            fc_pv=pv_cf(fc_ghi, sol_t), fc_wcf=wind_cf(fc_wind),
            fc_cloud=np.clip(sol.cloud.values + ar1(rng, n, .9, 12), 0, 100),
            holiday=holiday, eve=eve)))

    df = pd.concat(panel, ignore_index=True)
    price, source = build_prices()
    df["price"] = np.tile(price, len(KEYS))
    df["price_source"] = np.tile(source, len(KEYS))
    return df


def soh_records(df, p=Params(), seed=11):
    """Monthly fleet state of health from calendar fade and an Arrhenius-like heat term."""
    rng, rows = np.random.default_rng(seed), []
    for c, key in enumerate(KEYS):
        x = df[df.cluster == c].set_index("ts").resample("MS").agg({"temp": "mean", "swap": "sum"})
        for asset, cap, cycles_mo in [
            ("stationary", np.full(len(x), p.bess_mwh[c]), np.full(len(x), 25.0)),
            ("swap_packs", np.full(len(x), p.pack_mwh[c]), x.swap.values / p.pack_mwh[c])]:
            heat = 1.07 ** (x.temp.values - 25)
            fade = 0.0012 * heat + 0.20 * cycles_mo / 6000
            soh = np.clip(1 - np.cumsum(fade) + rng.normal(0, .002, len(x)), 0, 1)
            rows.append(pd.DataFrame(dict(month=x.index, cluster=key, asset=asset, mwh=cap,
                                          cycles=cycles_mo.round(2), soh=soh.round(4))))
    return pd.concat(rows, ignore_index=True)


def main():
    CACHE.mkdir(parents=True, exist_ok=True)
    PROCESSED.mkdir(parents=True, exist_ok=True)
    df = build()
    for col in df.select_dtypes("float64"):
        df[col] = df[col].astype("float32")
    df.to_parquet(PROCESSED / "hourly_panel.parquet", compression="zstd", index=False)
    soh_records(df).to_csv(PROCESSED / "battery_soh_monthly.csv", index=False)
    df[(df.ts >= "2026-03-01") & (df.ts < "2026-03-08")].to_csv(
        PROCESSED / "sample_week.csv", index=False, float_format="%.3f")
    return df


if __name__ == "__main__":
    main()
