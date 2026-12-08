"""All evidence used in the report. `python -m evgrid.experiments [section ...]`."""
import json
import platform
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import asdict, replace
from types import SimpleNamespace as NS

import numpy as np
import pandas as pd
from scipy.optimize import brentq

from . import model, simulate, world
from .config import CACHE, CLUSTERS, OUT, RAW, TEST, Params
from .lp import new_solver

BASE, FULL = simulate.BASE, simulate.FULL
MC_RUNS = 500
_world = {}


def test_world():
    if "test" not in _world:
        _world["test"] = world.load(TEST)
    return _world["test"]


def jdump(obj, name):
    def enc(o):
        return o.tolist() if hasattr(o, "tolist") else str(o)

    (OUT / name).write_text(json.dumps(obj, indent=1, default=enc))


def save(rows, name):
    df = pd.DataFrame(rows)
    df.round(4).to_csv(OUT / name, index=False)
    print(f"\n== {name}\n{df.round(1).to_string()}", flush=True)
    return df


# -------------------------------------------------------------- ladder and attribution
def ladder_one(pol):
    keep = pol in (BASE, FULL)
    r = simulate.run(Params(), test_world(), pol, keep)
    if keep:
        tag = "base" if pol == BASE else "full"
        np.savez_compressed(CACHE / f"hourly_{tag}.npz", **r.hourly)
        if tag == "full":
            write_bid_sheet(r.bids, 349)
    return dict(summary=simulate.summary(r), kpi=r.kpi, cost=r.cost, losses=r.losses,
                intake=r.intake, revenue=r.revenue, ebitda=r.ebitda, delivered=r.delivered,
                demand=r.demand, imbalance=r.imbalance)


def write_bid_sheet(bids, d):
    """An example day of IEX-ready bids: 96 blocks, two price-quantity steps per cluster."""
    day = pd.Timestamp(TEST[0]) + pd.Timedelta(days=d)
    b, rows = bids[d], []
    for c, city in enumerate(CLUSTERS):
        for block in range(96):
            h = block // 4
            start = day + pd.Timedelta(minutes=15 * block)
            for step, mw, limit in ((1, b.firm[h, c], 10.0), (2, b.flexible[h, c], b.limit[h, c])):
                if mw >= 0.1:
                    rows.append(dict(delivery_date=day.date(), cluster=city, block=block + 1,
                                     start=f"{start:%H:%M}", step=step, buy_mw=round(mw, 1),
                                     limit_inr_per_mwh=round(1000 * limit)))
    pd.DataFrame(rows).to_csv(OUT / "sample_iex_bid_sheet.csv", index=False)


def ladder(pool):
    rows = list(pool.map(ladder_one, simulate.LADDER))
    jdump(rows, "ladder.json")
    save([r["summary"] for r in rows], "ladder.csv")
    full = rows[5]
    save([dict(cluster=c,
               reliability_before=100 * rows[0]["kpi"]["reliability"]["by"][i],
               reliability_after=100 * full["kpi"]["reliability"]["by"][i],
               losses_before=100 * rows[0]["kpi"]["losses"]["by"][i],
               losses_after=100 * full["kpi"]["losses"]["by"][i],
               margin_before=100 * rows[0]["kpi"]["margin"]["by"][i],
               margin_after=100 * full["kpi"]["margin"]["by"][i])
          for i, c in enumerate(CLUSTERS)], "clusters.csv")


def loo_one(case):
    name, kw = case
    s = simulate.summary(simulate.run(Params(), test_world(), replace(FULL, **kw)))
    return dict(s, policy=name)


def leave_one_out(pool):
    cases = [("Full system", {}), ("Without ML forecasts", dict(ml=False)),
             ("Without balancing", dict(pool=False)), ("Without dynamic pricing", dict(price=False)),
             ("Without module sleep", dict(sleep=False)),
             ("Without scenarios", dict(stochastic=False)), ("Without bid ladder", dict(ladder=False))]
    save(list(pool.map(loo_one, cases)), "leave_one_out.csv")


# -------------------------------------------------------------- stress tests
UPGRADE = np.array([1.15, 1.10, 1, 1, 1])  # Delhi +15%, Mumbai +10% connection
UPGRADE_CR_PER_MW = 1.5  # ASSUMED substation and line augmentation


def upgraded(p):
    # grid scales with installed, so express the upgrade through a per-cluster fraction
    return p.but(grid_frac=p.grid_frac * UPGRADE, discom_frac=p.discom_frac / UPGRADE)

STRESS = [
    ("Expected FY26", {}, {}),
    ("IEX prices +30%", dict(price=1.3), {}),
    ("IEX prices +60%", dict(price=1.6), {}),
    ("FY23 price crisis (real series)", dict(crisis=True), {}),
    ("Cap-hour fill only 35%", {}, dict(cap_fill=0.35)),
    ("Solar -30% (cloudy year)", dict(solar=0.7), {}),
    ("Wind -40% (lull year)", dict(wind=0.6), {}),
    ("Heatwave +3 C all year", dict(heat=3.0), {}),
    ("Demand +10%, forecast", dict(demand=1.1), {}),
    ("Demand +10%, unforecast", dict(demand=1.1, surprise=True), {}),
    ("Demand -15%", dict(demand=0.85), {}),
    ("Forecast errors x2", dict(error=2.0), {}),
    ("DISCOM tariff +20%", {}, dict(discom_x=1.2)),
    ("No price response", {}, dict(elast_dc=0.0, elast_swap=0.0)),
    ("Charger availability 80%", {}, dict(avail=0.8)),
    ("Combined: heat, low RE, price +30%", dict(heat=2.0, solar=0.8, wind=0.8, price=1.3), {}),
    ("Remedy: Delhi/Mumbai connection upgrade", {}, dict(upgrade=True)),
]


def crisis_prices(days):
    s = pd.read_parquet(RAW / "iex_dam_15min_2021_2024.parquet").p.astype(float)
    s = s.resample("h").mean().loc["2022-04-01":"2023-03-31"].values.reshape(-1, 24)
    return s[:days]


def stressed(p, wkw, pkw):
    wkw, pkw = dict(wkw), dict(pkw)
    w = test_world()
    if wkw.pop("crisis", False):
        wkw["price_series"] = crisis_prices(len(w.dates))
    if "discom_x" in pkw:
        pkw["discom"] = p.discom * pkw.pop("discom_x")
    if pkw.pop("upgrade", False):
        p = upgraded(p)
    return p.but(**pkw), world.perturb(w, **wkw)


def stress_one(job):
    (name, wkw, pkw), pol = job
    p, w = stressed(Params(), wkw, pkw)
    r = simulate.run(p, w, pol)
    k = r.kpi
    return dict(simulate.summary(r), scenario=name, policy="AI" if pol == FULL else "Status quo",
                **{f"margin_{i}": 100 * k["margin"]["by"][i] for i in range(5)},
                **{f"rel_{i}": 100 * k["reliability"]["by"][i] for i in range(5)})


def stress(pool):
    save(list(pool.map(stress_one, [(s, pol) for s in STRESS for pol in (BASE, FULL)])),
         "stress_tests.csv")


# -------------------------------------------------------------- calibration robustness
def robust_one(case):
    """Other status-quo worlds, each recalibrated to 78%, then the same AI policy."""
    name, kw = case
    w = test_world()
    p = Params().but(**kw)

    def gap(v):
        return simulate.run(p.but(discom_frac=v), w, BASE).kpi["reliability"]["all"] - 0.78

    if gap(0.02) > 0:
        p, note = p.but(discom_frac=0.02), "cannot be calibrated down to 78%"
    elif gap(0.9) < 0:
        p, note = p.but(discom_frac=0.9), "cannot be calibrated up to 78%"
    else:
        p, note = p.but(discom_frac=brentq(gap, 0.02, 0.9, xtol=5e-4)), "recalibrated to 78%"
    b, a = (simulate.summary(simulate.run(p, w, pol)) for pol in (BASE, FULL))
    return dict(case=name, discom_frac=p.discom_frac, note=note, base=b["reliability"],
                ai=a["reliability"], uplift_pct=100 * (a["reliability"] / b["reliability"] - 1),
                loss_base=b["losses"], loss_ai=a["losses"], min_margin_ai=a["min_margin"])


def bid_rule_one(margin):
    p = Params().but(bid_margin=margin)
    pol = replace(BASE, firm_bid=margin >= 10)
    s = simulate.summary(simulate.run(p, test_world(), pol))
    return dict(bid_margin="at cap" if margin >= 10 else margin, **s)


def robustness(pool):
    save(list(pool.map(robust_one, [
        ("Reference", {}), ("Grid 4.35:1 (0.23)", dict(grid_frac=0.23)),
        ("Grid 3.7:1 (0.27)", dict(grid_frac=0.27)), ("Grid 3.3:1 (0.30)", dict(grid_frac=0.30)),
        ("Status quo bids at expected price", dict(bid_margin=0.0)),
        ("Status quo bids expected + 0.50", dict(bid_margin=0.5))])), "robustness.csv")
    save(list(pool.map(bid_rule_one, [0.0, 0.25, 0.5, 1.0, 2.0, 10.0])), "status_quo_bid_rule.csv")


# -------------------------------------------------------------- Monte Carlo
def mc_one(i):
    rng = np.random.default_rng(1000 + i)
    g = lambda mu, sd, lo, hi: float(np.clip(rng.normal(mu, sd), lo, hi))
    x = dict(demand=g(1, .05, .85, 1.15), solar=g(1, .08, .7, 1.2), wind=g(1, .12, .6, 1.3),
             price=float(np.exp(rng.normal(0, .15))), error=float(rng.uniform(.8, 1.6)))
    base = Params()
    e = float(rng.uniform(.4, 1.6))
    q = dict(elast_dc=base.elast_dc * e, elast_swap=base.elast_swap * e,
             discom=base.discom * g(1, .06, .85, 1.2),
             fixed_opex=base.fixed_opex * g(1, .04, .88, 1.12),
             avail=g(.95, .02, .85, .99), cap_fill=float(rng.uniform(.4, .75)),
             eta_dc=g(.95, .004, .94, .96))
    # One random week per quarter: 28 days that carry the year's seasonality
    starts = [int(rng.integers(91 * k, 91 * k + 84)) for k in range(4)]
    days = np.concatenate([np.arange(s, s + 7) for s in starts])
    # A year's four relocations fall inside these 28 days, so pro-rate their cost
    p = base.but(**q, move_cost=base.move_cost * 28 / 365)
    w = world.subset(world.perturb(test_world(), **x), days)
    b, a = (simulate.summary(simulate.run(p, w, pol)) for pol in (BASE, FULL))
    u = simulate.summary(simulate.run(upgraded(p), w, FULL))
    return dict(run=i, **x, elasticity_x=e, fixed_opex=q["fixed_opex"], avail=q["avail"],
                cap_fill=q["cap_fill"],
                **{f"base_{k}": v for k, v in b.items() if k != "policy"},
                **{f"ai_{k}": v for k, v in a.items() if k != "policy"},
                **{f"plan_{k}": v for k, v in u.items() if k != "policy"},
                uplift_pct=100 * (a["reliability"] / b["reliability"] - 1),
                loss_cut_pct=100 * (1 - a["losses"] / b["losses"]),
                ebitda_gain_cr_year=(a["ebitda"] - b["ebitda"]) * 365 / 28)


def montecarlo(pool):
    rows = []
    for f in as_completed([pool.submit(mc_one, i) for i in range(MC_RUNS)]):
        rows.append(f.result())
        if len(rows) % 100 == 0:
            print("monte carlo", len(rows), flush=True)
    df = pd.DataFrame(rows).sort_values("run")
    df.round(4).to_csv(OUT / "monte_carlo.csv", index=False)
    cols = ["base_reliability", "ai_reliability", "uplift_pct", "base_losses", "ai_losses",
            "loss_cut_pct", "base_margin", "ai_margin", "ai_min_margin", "ebitda_gain_cr_year",
            "plan_reliability", "plan_losses", "plan_min_margin"]
    stats = {c: {f"p{q}": float(np.percentile(df[c], q)) for q in (5, 10, 50, 90, 95)} for c in cols}
    stats["probability"] = dict(
        reliability_level=float((df.ai_reliability >= 89.7).mean()),
        reliability_uplift=float((df.uplift_pct >= 15).mean()),
        loss_level=float((df.ai_losses <= 8).mean()),
        loss_cut=float((df.loss_cut_pct >= 20).mean()),
        margin_all_clusters=float((df.ai_min_margin >= 12).mean()),
        portfolio_margin=float((df.ai_margin >= 12).mean()),
        all_three=float(((df.ai_reliability >= 89.7) & (df.ai_losses <= 8)
                         & (df.ai_min_margin >= 12)).mean()),
        plan_reliability=float((df.plan_reliability >= 89.7).mean()),
        plan_loss=float((df.plan_losses <= 8).mean()),
        plan_margin_all_clusters=float((df.plan_min_margin >= 12).mean()),
        plan_all_three=float(((df.plan_reliability >= 89.7) & (df.plan_losses <= 8)
                              & (df.plan_min_margin >= 12)).mean()),
        better_than_status_quo=float(((df.ai_reliability > df.base_reliability)
                                      & (df.ai_ebitda > df.base_ebitda)).mean()),
        runs=len(df))
    jdump(stats, "monte_carlo_summary.json")
    print(json.dumps(stats, indent=1))


# -------------------------------------------------------------- scalability
def replicate(p, w, reps):
    """A larger network made of copies of the five real cluster profiles."""
    kw = {k: np.tile(v, reps) for k, v in asdict(p).items()
          if isinstance(v, np.ndarray) and len(v) == len(p.installed)}
    wide = NS(**vars(w))
    for k, v in vars(w).items():
        if isinstance(v, dict):
            setattr(wide, k, {t: (a if a.ndim == 2 else np.tile(a, (1, 1, reps)))
                              for t, a in v.items()})
        elif k == "swap28":
            setattr(wide, k, np.tile(v, (1, reps)))
        elif k != "dates":
            setattr(wide, k, np.tile(v, (1, 1, reps)))
    return p.but(**kw), wide


def scalability(_pool):
    w = world.subset(test_world(), np.arange(20, 23))
    solver, rows = new_solver(), []
    for reps in (1, 2, 4, 8, 16, 32):
        p, big = replicate(Params(), w, reps)
        took = []
        for d in range(3):
            f = simulate.scenarios(p, big, d, FULL)
            f.aux = simulate.aux_load(p, p.pack_mwh, big.fc_temp[d])
            t = time.perf_counter()
            r = model.plan_day(p, f, p.pack_mwh, solver=solver)
            took.append(time.perf_counter() - t)
        lim = model.storage_limits(p, p.pack_mwh)
        tariff, lat = model.discom_tariff(p, model.HOURS), []
        for i in range(400):
            c, h = i % len(p.installed), i % 24
            flat = np.full(24 - h, 0.8 * p.usable_grid[c])
            t = time.perf_counter()
            model.control_hour(p, c, h, lim, flat, big.fc["dc"][0, h:, c], big.fc["swap"][0, h:, c],
                               np.full(24 - h, 0.1), tariff, 0.5 * lim.E[c], 0.6 * lim.K[c], True, solver)
            lat.append(time.perf_counter() - t)
        rows.append(dict(clusters=5 * reps, installed_gw=1.2 * reps,
                         variables=r.size[0], constraints=r.size[1],
                         day_ahead_seconds=float(np.median(took)),
                         hourly_ms_p50=1000 * float(np.percentile(lat, 50)),
                         hourly_ms_p95=1000 * float(np.percentile(lat, 95)),
                         hourly_cycle_seconds_one_core=5 * reps * float(np.mean(lat)),
                         python=platform.python_version()))
        print("scaled to", 5 * reps, flush=True)
    save(rows, "scalability.csv")


def expansion_one(reps):
    days = np.concatenate([np.arange(s, s + 7) for s in (30, 121, 212, 303)])
    p, w = replicate(Params(), world.subset(test_world(), days), reps)
    p = p.but(move_cost=p.move_cost * 28 / 365,  # four relocations inside 28 sampled days
              platform_opex=Params().platform_opex * reps ** 0.4)  # software costs scale sub-linearly
    s = simulate.summary(simulate.run(p, w, FULL))
    return dict(clusters=5 * reps, installed_gw=1.2 * reps, reliability=s["reliability"],
                losses=s["losses"], margin=s["margin"], min_margin=s["min_margin"],
                ebitda_cr_year=s["ebitda"] * 365 / 28)


def expansion(pool):
    save(list(pool.map(expansion_one, [1, 2, 4])), "expansion.csv")


# -------------------------------------------------------------- economics
def irr(cf):
    f = lambda r: sum(c / (1 + r) ** i for i, c in enumerate(cf))
    return brentq(f, -0.9, 20.0) if f(-0.9) * f(20.0) < 0 else float("nan")


def economics(_pool):
    ebitda = [sum(r["ebitda"]) for r in json.loads((OUT / "ladder.json").read_text())]
    p, rows = Params(), []
    s = pd.read_csv(OUT / "stress_tests.csv")
    plan = s[(s.policy == "AI") & s.scenario.str.startswith("Remedy")].ebitda.iloc[0]
    wires = float((p.grid * (UPGRADE - 1)).sum() * UPGRADE_CR_PER_MW)
    soft = p.platform_capex
    cases = [("AI + grid upgrade (recommended)", plan - ebitda[0], 1.0, soft + wires),
             ("AI alone vs status quo", ebitda[5] - ebitda[0], 1.0, soft),
             ("AI alone vs bid fix only", ebitda[5] - ebitda[2], 1.0, soft),
             ("Half of the AI gain", ebitda[5] - ebitda[0], 0.5, soft),
             ("Quarter of the AI gain", ebitda[5] - ebitda[0], 0.25, soft),
             ("Quarter of gain beyond bid fix", ebitda[5] - ebitda[2], 0.25, soft)]
    for name, gain, haircut, capex in cases:
        flows = [-capex]
        for year in range(5):
            # The gain is already net of platform opex; that opex does not ramp
            gross = (gain + p.platform_opex) * haircut * (0.5, 0.8, 1, 1, 1)[year]
            before_tax = gross - p.platform_opex
            flows.append(before_tax - 0.2517 * (before_tax - capex / 5))
        total, payback = flows[0], float("nan")
        for i, c in enumerate(flows[1:]):
            if total < 0 <= total + c:
                payback = 12 * (i - total / c)
            total += c
        rows.append(dict(case=name, annual_gain_cr=gain, realised=haircut, capex_cr=capex,
                         npv_12pct_cr=sum(c / 1.12 ** i for i, c in enumerate(flows)),
                         irr_pct=100 * irr(flows), payback_months=payback,
                         **{f"cf_y{i}": c for i, c in enumerate(flows)}))
    save(rows, "economics.csv")


def assumptions(_pool):
    import re

    from . import config

    rows, section = [], ""
    values = asdict(Params())
    for line in open(config.__file__).read().split("class Params:")[1].split("@property")[0].splitlines():
        head = re.match(r"\s*# (.*)", line)
        item = re.match(r"\s{4}(\w+): [\w.]+ = [^#]*(?:# (.*))?", line)
        if head:
            section = head.group(1)
        elif item and item.group(1) in values:
            note = item.group(2) or ""
            tag = re.search(r"GIVEN|SOURCED|ASSUMED|CALIBRATED", note) or re.search(
                r"GIVEN|SOURCED|ASSUMED|CALIBRATED", section)
            v = values[item.group(1)]
            rows.append(dict(parameter=item.group(1),
                             value=" / ".join(f"{x:g}" for x in np.ravel(v)),
                             basis=tag.group(0) if tag else "POLICY (chosen on FY25)",
                             note=note, group=section))
    pd.DataFrame(rows).to_csv(OUT / "assumptions.csv", index=False)


SECTIONS = dict(assumptions=assumptions, ladder=ladder, leave_one_out=leave_one_out, stress=stress,
                robustness=robustness, scalability=scalability, expansion=expansion,
                economics=economics, montecarlo=montecarlo)


def main(names):
    OUT.mkdir(exist_ok=True)
    CACHE.mkdir(exist_ok=True)
    for name in names or SECTIONS:
        t = time.time()
        with ProcessPoolExecutor() as pool:
            SECTIONS[name](pool)
        print(f"-- {name} finished in {time.time() - t:.0f}s", flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
