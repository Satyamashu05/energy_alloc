"""Arrays [day, hour, cluster] of what happened and what was known on D-1."""
from types import SimpleNamespace as NS

import numpy as np
import pandas as pd

from .config import CACHE, PROCESSED, TEST
from .forecast import TARGETS

Z80 = 1.2816


def load(period=TEST):
    df = pd.read_parquet(PROCESSED / "hourly_panel.parquet")
    C = df.cluster.nunique()
    ts = pd.DatetimeIndex(df[df.cluster == 0].ts)
    mask = np.asarray((ts >= period[0]) & (ts < period[1]))

    def cube(v):
        return np.asarray(v, float).reshape(C, -1).T

    def cut(v):
        return v[mask].reshape(-1, 24, C)

    def lag(v, h):
        out = np.full_like(v, np.nan)
        out[h:] = v[:-h]
        return out

    w = NS(dates=ts[mask][::24], act={}, naive={}, fc={}, sd_lo={}, sd_hi={})
    for t in TARGETS:
        v = cube(df[t].values)
        w.act[t] = cut(v)
        w.naive[t] = cut(lag(v, {"dc": 168, "swap": 168, "solar": 48, "wind": 48, "price": 24}[t]))
        f = pd.read_parquet(CACHE / f"forecast_{t}.parquet")
        f = f[(f.ts >= period[0]) & (f.ts < period[1])].sort_values(["cluster", "ts"])
        n = f.cluster.nunique()
        q = {k: f[k].values.astype(float).reshape(n, -1).T.reshape(-1, 24, n)
             for k in ("q10", "q50", "q90")}
        w.fc[t] = q["q50"]
        w.sd_lo[t] = (q["q50"] - q["q10"]) / Z80
        w.sd_hi[t] = (q["q90"] - q["q50"]) / Z80
    for d in (w.act, w.naive):
        d["price"] = d["price"][:, :, 0]
    for d in (w.fc, w.sd_lo, w.sd_hi):
        d["price"] = d["price"][:, :, 0]
    w.temp = cut(cube(df.temp.values))
    w.fc_temp = cut(cube(df.fc_temp.values))

    # Trailing 28-day swap demand, as known two days before each date
    daily = pd.DataFrame(cube(df.swap.values)).groupby(np.arange(len(ts)) // 24).sum()
    w.swap28 = daily.rolling(28, min_periods=1).mean().shift(2).bfill().values[mask[::24]]
    return w


def subset(w, days):
    out = NS()
    for k, v in vars(w).items():
        setattr(out, k, {t: a[days] for t, a in v.items()} if isinstance(v, dict) else v[days])
    return out


def perturb(w, demand=1.0, solar=1.0, wind=1.0, price=1.0, error=1.0, heat=0.0,
            surprise=False, price_series=None):
    """Stressed copy of the world. `surprise` means the forecasts do not see the shock."""
    o = NS(**{k: ({t: a.copy() for t, a in v.items()} if isinstance(v, dict) else v)
              for k, v in vars(w).items()})
    for t, k in (("dc", demand), ("swap", demand), ("solar", solar), ("wind", wind), ("price", price)):
        factor = np.asarray(k, float)
        known = 1.0 if surprise else factor
        miss = w.fc[t] - w.act[t]
        o.act[t] = w.act[t] * factor
        o.fc[t] = np.maximum((w.act[t] + miss * error) * known, 0)
        o.naive[t] = w.naive[t] * known
        o.sd_lo[t], o.sd_hi[t] = w.sd_lo[t] * known * error, w.sd_hi[t] * known * error
    o.swap28 = w.swap28 * demand
    if heat:
        o.temp, o.fc_temp = w.temp + heat, w.fc_temp + heat
        for d in (o.act, o.fc, o.naive):
            for t in ("dc", "swap"):
                d[t] = d[t] * (1 + 0.017 * np.minimum(np.maximum(w.temp + heat - 28, 0), heat))
    if price_series is not None:
        o.act["price"] = price_series
        o.naive["price"] = np.concatenate([price_series[:1], price_series[:-1]])
        o.fc["price"] = o.naive["price"]  # the model has not seen this regime: persistence only
    for d in (o.act, o.fc, o.naive):
        d["price"] = np.minimum(d["price"], 10.0)
    return o
