"""Day-ahead probabilistic forecasts, as issued at 10:00 on D-1 (before IEX gate closure).

Walk-forward LightGBM quantile models, refitted every quarter, then conformalised on the
previous 56 days of out-of-sample errors. No feature uses anything after 10:00 on D-1.
"""
from concurrent.futures import ProcessPoolExecutor

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge

from .config import CACHE, OUT, PROCESSED, Params

TARGETS = ["dc", "swap", "solar", "wind", "price"]
QS = [0.1, 0.5, 0.9]
ORIGINS = pd.date_range("2024-01-01", "2026-04-01", freq="QS")
SETS = dict(num_leaves=40, learning_rate=0.05, n_estimators=220, subsample=0.8,
            subsample_freq=1, colsample_bytree=0.85, min_child_samples=80,
            n_jobs=3, verbose=-1, random_state=1)


def features(df, target):
    """Return (frame, scale). Non-price targets are learned as a ratio to `scale`."""
    parts = []
    for c, g in df.groupby("cluster"):
        if target == "price" and c > 0:
            break
        g = g.reset_index(drop=True)
        y = g[target].astype(float)
        day = np.arange(len(g)) // 24
        daily = y.groupby(day).mean()
        last = 24 if target == "price" else 48  # D-1 prices cleared on D-2; loads have not
        known = 1 if target == "price" else 2

        x = pd.DataFrame(dict(ts=g.ts, cluster=c, y=y))
        x["hour"] = g.ts.dt.hour
        x["dow"] = g.ts.dt.day_of_week
        x["doy"] = g.ts.dt.day_of_year
        for k in ("holiday", "eve", "fc_temp", "fc_rain"):
            x[k] = g[k].astype(float)
        x["lead"] = x.hour + 14
        roll28 = daily.rolling(28, min_periods=7).mean().shift(known)
        if target in ("dc", "swap"):
            scale = roll28.values[day]
            x["hot"] = np.clip(x.fc_temp - 28, 0, None)
        elif target in ("solar", "wind"):
            scale = np.full(len(g), getattr(Params(), f"{target}_mw")[c])
            # nameplate is a contract term, so using it leaks nothing
            for k in ("fc_ghi", "fc_pv", "fc_cloud", "fc_wind", "fc_wcf"):
                x[k] = g[k].astype(float)
        else:
            scale = np.ones(len(g))
            for k in ("fc_temp", "fc_rain", "fc_pv", "fc_wcf"):
                x[f"india_{k}"] = df.groupby("ts", sort=True)[k].mean().values
        x["scale"] = scale
        for lag in sorted({last, 72, 168, 336}):
            x[f"lag{lag}"] = y.shift(lag) / scale
        for window in (1, 7):
            x[f"day_mean{window}"] = daily.rolling(window).mean().shift(known).values[day] / scale
        morning = y[g.ts.dt.hour < 10].groupby(day[g.ts.dt.hour < 10]).mean().shift(1)
        x["morning_d1"] = morning.values[day] / scale
        parts.append(x)
    x = pd.concat(parts, ignore_index=True)
    return x.dropna().reset_index(drop=True)


def run_target(target):
    df = pd.read_parquet(PROCESSED / "hourly_panel.parquet")
    x = features(df, target)
    cols = [c for c in x if c not in ("ts", "y", "scale")]
    ratio = (x.y / x.scale).values
    out, gain = [], None
    for a, b in zip(ORIGINS[:-1], ORIGINS[1:]):
        seen = a - pd.Timedelta(days=2)  # the first D-1 issue cannot see the last two days
        tr = ((x.ts < seen) & (x.ts >= a - pd.DateOffset(years=3))).values
        te = ((x.ts >= a) & (x.ts < b)).values
        age = ((a - x.ts[tr]) / pd.Timedelta(days=1)).values
        weight = np.exp(-age / (180 if target == "price" else 420))
        got = x.loc[te, ["ts", "cluster", "y"]].copy()
        scale = x.scale.values[te]
        for q in QS:
            m = lgb.LGBMRegressor(objective="quantile", alpha=q, **SETS)
            m.fit(x.loc[tr, cols], ratio[tr], sample_weight=weight)
            got[f"q{int(q * 100)}"] = m.predict(x.loc[te, cols]) * scale
            if q == 0.5:
                gain = pd.Series(m.booster_.feature_importance("gain"), cols)
        lin = cols + ["hour_sin", "hour_cos"]
        z = x.assign(hour_sin=np.sin(x.hour * np.pi / 12), hour_cos=np.cos(x.hour * np.pi / 12))
        r = Ridge(1.0).fit(z.loc[tr, lin], ratio[tr], sample_weight=weight)
        got["ridge"] = r.predict(z.loc[te, lin]) * scale
        out.append(got)
    f = pd.concat(out, ignore_index=True)
    if target == "price":
        f = blend(f, df)
    return target, conformalise(f, target), gain / gain.sum()


def blend(f, df):
    """Stack GBM, ridge and D-1 price, with weights refitted daily on the trailing 56 days."""
    base = df[df.cluster == 0].set_index("ts").price.shift(24).astype(float)
    parts = np.column_stack([f.q50, f.ridge, base.reindex(f.ts).values])
    grid = [np.array([a, b, 1 - a - b]) for a in np.arange(0, 1.01, .1)
            for b in np.arange(0, 1.01 - a, .1)]
    daily = np.column_stack([np.abs(parts @ w - f.y.values).reshape(-1, 24).sum(1) for w in grid])
    mixed = f.q50.values.copy()
    for d in range(14, len(daily)):
        w = grid[int(daily[max(0, d - 57):d - 1].sum(0).argmin())]
        mixed[d * 24:(d + 1) * 24] = parts[d * 24:(d + 1) * 24] @ w
    move = mixed - f.q50.values
    return f.assign(q10=f.q10 + move, q50=mixed, q90=f.q90 + move)


def conformalise(f, target):
    """Rolling one-sided CQR, separately for each cluster and 4-hour block."""
    f = f.sort_values(["cluster", "ts"]).reset_index(drop=True)
    f["raw10"], f["raw90"] = f.q10, f.q90
    block = f.ts.dt.hour // 4
    for _, g in f.groupby([f.cluster, block]):
        day = np.arange(len(g)) // 4
        for col, sign in (("q10", -1), ("q90", 1)):
            e = (sign * (g.y - g[col])).values
            shift = np.zeros(len(g))
            for d in range(30, day[-1] + 1):
                hist = e[(day >= d - 57) & (day < d - 1)]  # errors known by 10:00 D-1
                shift[day == d] = np.quantile(hist, 0.9)
            f.loc[g.index, col] = g[col].values + sign * shift
    cap = 10.0 if target == "price" else np.inf
    for col in ("q10", "q50", "q90", "ridge"):
        f[col] = f[col].clip(0, cap)
    if target == "solar":
        night = (f.ts.dt.hour < 5) | (f.ts.dt.hour > 19)
        f.loc[night, ["q10", "q50", "q90", "ridge"]] = 0
    f["q10"] = np.minimum(f.q10, f.q50)
    f["q90"] = np.maximum(f.q90, f.q50)
    return f


def naive(df, target):
    """The status-quo forecast: last week for load, D-2 for renewables, D-1 for price."""
    lag = {"dc": 168, "swap": 168, "solar": 48, "wind": 48, "price": 24}[target]
    return df.groupby("cluster")[target].shift(lag)


def pinball(y, f, q):
    return np.mean(np.maximum(q * (y - f), (q - 1) * (y - f)))


def scorecard(df, results):
    rows = []
    for t, f in results.items():
        base = df[["ts", "cluster"]].assign(naive=naive(df, t))
        x = f.merge(base, on=["ts", "cluster"])
        for year, a in (("FY25 validation", "2024-04-01"), ("FY26 test", "2025-04-01")):
            g = x[(x.ts >= a) & (x.ts < pd.Timestamp(a) + pd.DateOffset(years=1))]
            for name, col in (("Status quo", "naive"), ("Ridge", "ridge"), ("LightGBM + CQR", "q50")):
                e = g[col] - g.y
                row = dict(period=year, target=t, model=name, mae=e.abs().mean(),
                           rmse=np.sqrt((e ** 2).mean()), wape=100 * e.abs().sum() / g.y.sum(),
                           bias=100 * e.sum() / g.y.sum())
                if col == "q50":
                    row["cover80"] = 100 * ((g.y >= g.q10 - 1e-6) & (g.y <= g.q90 + 1e-6)).mean()
                    row["cover80_raw"] = 100 * ((g.y >= g.raw10 - 1e-6) & (g.y <= g.raw90 + 1e-6)).mean()
                    row["pinball"] = np.mean([pinball(g.y, g[f"q{k}"], k / 100) for k in (10, 50, 90)])
                rows.append(row)
    return pd.DataFrame(rows)


def main():
    CACHE.mkdir(parents=True, exist_ok=True)
    results, gains = {}, {}
    with ProcessPoolExecutor(5) as pool:
        for t, f, gain in pool.map(run_target, TARGETS):
            f.to_parquet(CACHE / f"forecast_{t}.parquet", index=False)
            results[t], gains[t] = f, gain
    score = scorecard(pd.read_parquet(PROCESSED / "hourly_panel.parquet"), results)
    score.round(3).to_csv(OUT / "forecast_scorecard.csv", index=False)
    pd.DataFrame(gains).round(4).to_csv(OUT / "forecast_feature_importance.csv")
    return score


if __name__ == "__main__":
    print(main().round(2).to_string())
