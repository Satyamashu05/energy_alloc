"""Closed-loop replay: plan on D-1, clear the bids, operate hour by hour, settle in INR crore."""
from dataclasses import dataclass
from types import SimpleNamespace as NS

import numpy as np
from scipy.stats import norm

from . import model
from .lp import new_solver

FIELDS = ("sched u dc sw i0 i1 i2 c0 c1 dis z0 z1 on e b e0 b0").split()


@dataclass(frozen=True)
class Policy:
    name: str
    ml: bool = False        # ML forecasts instead of last week / D-2
    firm_bid: bool = False  # bid needed volume at the cap, not at the expected price
    opt: bool = False       # stochastic planning, bid ladder, MPC, module sleep
    pool: bool = False      # inter-cluster RE pooling and pack rebalancing
    price: bool = False     # dynamic pricing
    perfect: bool = False   # upper bound only
    sleep: bool = True
    stochastic: bool = True
    ladder: bool = True


LADDER = [
    Policy("S0 Status quo"),
    Policy("S1 + ML forecasts", ml=True),
    Policy("S2 + Bid redesign", ml=True, firm_bid=True),
    Policy("S3 + Storage & loss-aware MPC", ml=True, firm_bid=True, opt=True),
    Policy("S4 + Cross-cluster balancing", ml=True, firm_bid=True, opt=True, pool=True),
    Policy("S5 + Dynamic pricing (full)", ml=True, firm_bid=True, opt=True, pool=True, price=True),
    Policy("S6 Perfect foresight (bound)", ml=True, firm_bid=True, opt=True, pool=True, price=True,
           perfect=True),
]
BASE, FULL, BOUND = LADDER[0], LADDER[5], LADDER[6]


def aux_load(p, pack, temp):
    return p.aux * np.maximum(temp - 22, 0) * (p.bess_mwh + pack)


def inventory(p, w, pol):
    """Pack inventory by day. With balancing, reset quarterly towards recent demand share."""
    D = len(w.dates)
    packs, moved = np.empty((D, len(p.installed))), np.zeros((D, len(p.installed)))
    cur, total, last = p.pack_mwh.copy(), p.pack_mwh.sum(), None
    for d, day in enumerate(w.dates):
        key = (day.year, (day.month - 1) // 3)
        if pol.pool and key != last:
            new = total * w.swap28[d] / w.swap28[d].sum()
            moved[d], cur = np.maximum(cur - new, 0), new
            last = key
        packs[d] = cur
    return packs, moved


def scenarios(p, w, d, pol):
    if pol.perfect:
        a = {t: w.act[t][d] for t in ("dc", "swap", "solar", "wind")}
        return NS(dc=np.stack([a["dc"]] * 3), swap=np.stack([a["swap"]] * 3),
                  gen=np.stack([a["solar"] + a["wind"]] * 3), price=w.act["price"][d],
                  fill=model.fill_ratio(p, w.act["price"][d]))
    z = p.scen_z

    def three(t):
        m = (w.fc if pol.ml else w.naive)[t][d]
        return np.maximum(np.stack([m - z * w.sd_lo[t][d], m, m + z * w.sd_hi[t][d]]), 0)

    # Scenario 0 is low net load (low demand, high RE); scenario 2 the reverse
    mid, sd = (w.fc if pol.ml else w.naive)["price"][d], np.maximum(w.sd_hi["price"][d], 0.05)
    at_cap = norm.sf((9.9 - mid) / sd)
    return NS(fill=1 - (1 - p.cap_fill) * at_cap, dc=three("dc"), swap=three("swap"), gen=(three("solar") + three("wind"))[::-1],
              price=mid)


def rule_bid(p, w, d, pol, packs):
    f = w.fc if pol.ml else w.naive
    hour = model.HOURS[:, None]
    standby = p.standby * (p.dc_mw + p.swap_mw)
    load = (f["dc"][d] / p.eta_dc + f["swap"][d] / p.pack_eta[1] + standby
            + aux_load(p, packs, w.fc_temp[d])
            + (hour < 6) * (0.4 * p.bess_mwh / 6)) / (1 - p.loss_seg[1] * 0.5)
    return np.clip(load - f["solar"][d] - f["wind"][d] - 0.5 * p.discom_mw, 0, p.usable_grid)


def plan_all(p, w, pol, packs):
    D, C = len(w.dates), len(p.installed)
    out = NS(q=np.zeros((D, 24, C)), out=np.zeros((D, 24, C)), inn=np.zeros((D, 24, C)),
             delta=np.zeros((D, 2, 24, C)), bids=[])
    solver = new_solver() if pol.opt else None
    for d in range(D):
        if not pol.opt:
            q = rule_bid(p, w, d, pol, packs[d])
            if not pol.firm_bid:  # a single price-quantity bid at the expected price
                limit = (w.fc if pol.ml else w.naive)["price"][d] + p.bid_margin
                q = q * (w.act["price"][d] <= np.minimum(limit + 1e-6, 10.0))[:, None]
            out.q[d] = q * model.fill_ratio(p, w.act["price"][d])[:, None]
            continue
        f = scenarios(p, w, d, pol)
        f.aux = aux_load(p, packs[d], w.fc_temp[d])
        r = model.plan_day(p, f, packs[d], pol.pool, pol.price, pol.sleep,
                           pol.stochastic and not pol.perfect, solver)
        if pol.ladder and not pol.perfect:
            bid = model.bid_ladder(p, r)
            out.q[d] = model.clear_bids(p, bid, w.act["price"][d])
            out.bids.append(bid)
        else:
            out.q[d] = r.q * model.fill_ratio(p, w.act["price"][d])[:, None]
        out.out[d], out.inn[d], out.delta[d] = r.out, r.inn, r.delta
    return out


def post_prices(p, w, plan):
    """Enforce the band against the previous day's realised average, then apply the response."""
    D, _, H, C = plan.delta.shape
    posted, demand = np.zeros_like(plan.delta), np.zeros_like(plan.delta)
    prev = np.ones((2, C))  # previous day's average, relative to the reference tariff
    for d in range(D):
        for ch, (t, eps) in enumerate((("dc", p.elast_dc), ("swap", p.elast_swap))):
            rel = np.clip(1 + plan.delta[d, ch], (1 - p.band) * prev[ch], (1 + p.band) * prev[ch])
            posted[d, ch] = rel - 1
            d0 = w.act[t][d]
            for c in range(C):
                demand[d, ch, :, c] = np.maximum(
                    d0[:, c] + model.response_matrix(d0[:, c], eps, p.shift) @ posted[d, ch, :, c], 0)
            prev[ch] = (rel * demand[d, ch]).sum(0) / np.maximum(demand[d, ch].sum(0), 1e-9)
    return posted, demand


def through_grid(p, c, imp):
    total, left = 0.0, imp
    for width, loss in zip(p.loss_width * p.grid[c], p.loss_seg):
        x = min(left, width)
        total += x * (1 - loss)
        left -= x
    return total


def from_grid(p, c, delivered):
    parts, left = [], delivered
    for width, loss in zip(p.loss_width * p.grid[c], p.loss_seg):
        x = min(max(left, 0) / (1 - loss), width)
        parts.append(x)
        left -= x * (1 - loss)
    return parts


def rule_hour(p, c, h, lim, sched_avail, dc_d, sw_d, aux, e0, b0, ml):
    """Status-quo operations: DC first, recharge packs on return, storage on a timer."""
    rated_dc, rated_sw = p.dc_mw[c], p.swap_mw[c]
    on = rated_dc + rated_sw  # every module stays energised
    fixed = p.standby * on + aux
    e0 *= 1 - p.bess_sd
    b0 *= 1 - p.pack_sd
    top = through_grid(p, c, min(sched_avail + p.discom_mw[c], p.usable_grid[c]))

    dc_want = min(dc_d, rated_dc * p.avail * (1 - p.reserve))
    slow = p.pack_c[0] * lim.K[c]

    def charged(x):
        return p.pack_eta[0] * min(x, slow) + p.pack_eta[1] * max(x - slow, 0)

    def charge_for(gain):
        gain = max(gain, 0)
        first = min(gain / p.pack_eta[0], slow)
        return first + max(gain - first * p.pack_eta[0], 0) / p.pack_eta[1]

    z_max = min(rated_sw * p.avail * (1 - p.reserve), p.pack_c[1] * max(lim.b_hi[c] - b0, 0))
    z_want = min(z_max, charge_for(lim.b_hi[c] - b0 + sw_d))
    need = fixed + dc_want / p.eta_dc + z_want

    P = p.bess_c * lim.E[c]
    can = min(P, max(e0 - lim.e_lo[c], 0))
    if ml:
        dis = min(can, max(need - top, 0) / p.bess_eta_dis) if h >= 7 else 0.0
    else:
        dis = min(can, need / p.bess_eta_dis) if 18 <= h < 22 else 0.0
    left = max(top + dis * p.bess_eta_dis - fixed, 0)
    dc = min(dc_want, left * p.eta_dc)
    left -= dc / p.eta_dc
    z = min(z_want, max(left, 0))
    sw = min(sw_d, max(b0 + charged(z) - lim.b_lo[c], 0))
    z = min(z, charge_for(lim.b_hi[c] - b0 + sw))
    sw = min(sw, max(b0 + charged(z) - lim.b_lo[c], 0))
    left = max(top + dis * p.bess_eta_dis - fixed - dc / p.eta_dc - z, 0)
    c0 = c1 = 0.0
    if h < 6:
        x = min(left, P, max(lim.e_hi[c] - e0, 0) / p.bess_eta[0])  # never overfills
        c0, c1 = min(x, P / 2), max(x - P / 2, 0)

    i0, i1, i2 = from_grid(p, c, fixed + dc / p.eta_dc + z + c0 + c1 - dis * p.bess_eta_dis)
    used = min(i0 + i1 + i2, sched_avail)
    return dict(sched=used, u=i0 + i1 + i2 - used, dc=dc, sw=sw, i0=i0, i1=i1, i2=i2,
                c0=c0, c1=c1, dis=dis, z0=min(z, slow), z1=max(z - slow, 0), on=on,
                e=e0 + p.bess_eta[0] * c0 + p.bess_eta[1] * c1 - dis, b=b0 + charged(z) - sw)


def operate(p, w, pol, plan, packs, posted, demand, inn, out):
    D, C = len(w.dates), len(p.installed)
    r = {k: np.zeros((D, 24, C)) for k in FIELDS}
    gen = w.act["solar"] + w.act["wind"]
    avail = np.maximum(gen - out + inn + plan.q, 0)
    seen = w.act if pol.perfect else w.fc if pol.ml else w.naive
    gen_fc = seen["solar"] + seen["wind"]
    avail_fc = avail if pol.perfect else np.maximum(gen_fc - plan.out + plan.inn + plan.q, 0)
    tariff = model.discom_tariff(p, model.HOURS)
    solver = new_solver() if pol.opt else None

    e_now = model.E_TARGET * p.bess_mwh * model.SOH
    b_now = model.B_TARGET * packs[0] * model.SOH
    for d in range(D):
        lim = model.storage_limits(p, packs[d])
        if d and not np.array_equal(packs[d], packs[d - 1]):
            # Relocated packs take their charge with them
            change = (packs[d] - packs[d - 1]) * model.SOH
            soc = b_now / (packs[d - 1] * model.SOH)
            carried = (np.maximum(-change, 0) * soc).sum()
            gained = np.maximum(change, 0)
            b_now = (b_now - np.maximum(-change, 0) * soc
                     + carried * gained / max(gained.sum(), 1e-12))
        for c in range(C):
            e, b = e_now[c], b_now[c]
            aux = aux_load(p, packs[d], w.temp[d])[:, c]
            aux_fc = aux_load(p, packs[d], w.fc_temp[d])[:, c]
            act = demand[d, :, :, c]
            exp = np.empty((2, 24))
            for ch, (t, eps) in enumerate((("dc", p.elast_dc), ("swap", p.elast_swap))):
                d0 = seen[t][d, :, c]
                exp[ch] = np.maximum(
                    d0 + model.response_matrix(d0, eps, p.shift) @ posted[d, ch, :, c], 0)
            level = np.ones(2)
            for h in range(24):
                if pol.opt:
                    if not pol.perfect:  # nowcast from what this day has shown so far
                        miss = np.clip(act[:, h] / np.maximum(exp[:, h], 0.1), 0.5, 1.8)
                        level = 0.7 * level + 0.3 * miss
                    ahead = exp[:, h:] * level[:, None]
                    ahead[:, 0] = act[:, h]
                    av = avail_fc[d, h:, c].copy()
                    av[0] = avail[d, h, c]
                    a = aux_fc[h:].copy()
                    a[0] = aux[h]
                    x = model.control_hour(p, c, h, lim, av, ahead[0], ahead[1], a, tariff,
                                           e, b, pol.sleep, solver)
                else:
                    x = rule_hour(p, c, h, lim, avail[d, h, c], act[0, h], act[1, h], aux[h],
                                  e, b, pol.ml)
                x["e0"], x["b0"] = e, b
                for k in FIELDS:
                    r[k][d, h, c] = x[k]
                e, b = x["e"], x["b"]
            e_now[c], b_now[c] = e, b
    r["avail"] = avail
    return r


def run(p, w, pol, keep_hourly=False):
    packs, moved = inventory(p, w, pol)
    plan = plan_all(p, w, pol, packs)
    posted, demand = post_prices(p, w, plan)
    gen = w.act["solar"] + w.act["wind"]
    out = np.minimum(plan.out, gen)
    got = out.sum(2, keepdims=True) / np.maximum(plan.out.sum(2, keepdims=True), 1e-9)
    inn = plan.inn * got
    r = operate(p, w, pol, plan, packs, posted, demand, inn, out)
    res = settle(p, w, pol, plan, packs, moved, posted, demand, inn, out, r)
    if keep_hourly:
        res.hourly = dict(r, q=plan.q, out=out, inn=inn, delta=posted, demand=demand,
                          gen=gen, packs=packs)
        res.bids = plan.bids
    return res


def settle(p, w, pol, plan, packs, moved, posted, demand, inn, out, r):
    cr = 1e-4  # MWh x INR/kWh to INR crore
    D = len(w.dates)
    gen = w.act["solar"] + w.act["wind"]
    total = lambda a: a.sum((0, 1))
    tariff = model.discom_tariff(p, model.HOURS).T
    years = D / 365

    rev = (total(r["dc"] * p.tariff_dc * (1 + posted[:, 0]))
           + total(r["sw"] * p.tariff_swap * (1 + posted[:, 1]))) * cr
    re_own = total(gen) * p.re_cost * cr
    export_credit = total(out) * p.re_cost * cr
    pooled = export_credit.sum() + out.sum() * p.wheel_fee * cr
    import_share = total(inn) / max(inn.sum(), 1e-9)
    dam = total(plan.q * (w.act["price"][:, :, None] + p.dam_adder)) * cr
    discom = total(r["u"] * tariff) * cr
    cost = {
        "Renewable PPA": re_own - export_credit + pooled * import_share,
        "IEX DAM": dam,
        "DISCOM energy": discom,
        "Grid demand charge": p.grid * 1000 * p.demand_charge * 12 / 0.95 / 1e7 * years,
        "Revenue share": p.revenue_share * rev,
        "Site O&M": p.installed * 1000 * p.fixed_opex / 1e7 * years,
        "Battery wear": (total(r["dis"]) * p.wear_bess + total(r["z0"]) * p.wear_pack[0]
                         + total(r["z1"]) * p.wear_pack[1]) * cr,
        "Pack relocation": moved.sum(0) * p.move_cost * cr,
        "AI platform": (p.platform_opex * years * rev / rev.sum()
                        if pol.ml else np.zeros_like(rev)),
    }
    ebitda = rev - sum(cost.values())

    imp = r["i0"] + r["i1"] + r["i2"]
    stored0 = model.E_TARGET * p.bess_mwh * model.SOH + model.B_TARGET * packs[0] * model.SOH
    losses = {
        "Distribution": total(sum(r[f"i{k}"] * p.loss_seg[k] for k in range(3))),
        "Charger conversion": total(r["dc"]) * (1 / p.eta_dc - 1),
        "Idle charger standby": p.standby * total(r["on"]),
        "Pack charging": total(r["z0"]) * (1 - p.pack_eta[0]) + total(r["z1"]) * (1 - p.pack_eta[1]),
        "Stationary round trip": (total(r["c0"]) * (1 - p.bess_eta[0])
                                  + total(r["c1"]) * (1 - p.bess_eta[1])
                                  + total(r["dis"]) * (1 - p.bess_eta_dis)),
        "Idle self-discharge": p.bess_sd * total(r["e0"]) + p.pack_sd * total(r["b0"]),
        "Battery cooling": sum(aux_load(p, packs[d], w.temp[d]).sum(0) for d in range(D)),
        "Inter-cluster wheeling": out.sum() * p.wheel_loss * import_share,
    }
    intake = total(imp) + losses["Inter-cluster wheeling"]

    # Reliability never credits more than that day's demand at the reference tariff, so
    # neither price-suppressed nor price-induced demand can flatter it.
    def delivered_against(base):
        return (np.minimum(r["dc"].sum(1), base["dc"].sum(1)).sum(0)
                + np.minimum(r["sw"].sum(1), base["swap"].sum(1)).sum(0))

    d0 = total(w.act["dc"] + w.act["swap"])
    f0 = total(w.fc["dc"] + w.fc["swap"])
    served = delivered_against(w.act)
    served_fc = delivered_against(w.fc)
    lost = sum(losses.values())
    spill = np.maximum(r["avail"] - r["sched"], 0)
    re_unused = np.minimum(spill, np.maximum(gen - out + inn, 0))

    def pair(num, den):
        return dict(all=float(num.sum() / den.sum()),
                    by=(num / np.maximum(den, 1e-12)).tolist())

    kpi = dict(
        reliability=pair(served, d0),
        reliability_vs_forecast=pair(served_fc, f0),
        reliability_dc=pair(np.minimum(r["dc"].sum(1), w.act["dc"].sum(1)).sum(0), total(w.act["dc"])),
        reliability_swap=pair(np.minimum(r["sw"].sum(1), w.act["swap"].sum(1)).sum(0),
                              total(w.act["swap"])),
        losses=pair(lost, intake),
        margin=pair(ebitda, rev),
        re_used=pair(total(gen - out + inn) - total(re_unused), total(gen - out + inn)),
        stockout_hours=pair(total(r["sw"] < demand[:, 1] * 0.5 - 1e-3),
                            np.full(len(p.installed), D * 24.0)),
    )
    kpi["re_share"] = dict(all=float((gen.sum() - re_unused.sum()) / imp.sum()))
    return NS(name=pol.name, kpi=kpi, revenue=rev, ebitda=ebitda, cost=cost, losses=losses,
              intake=intake, delivered=total(r["dc"] + r["sw"]), demand=d0,
              dam_volume=total(plan.q), spill=total(spill),
              imbalance=float((intake + stored0
                               - np.array([r["e"][-1, -1], r["b"][-1, -1]]).sum(0)
                               - total(r["dc"] + r["sw"]) - lost).sum()),
              price_mean_shift=float(np.mean(posted)))


def summary(res):
    k = res.kpi
    return dict(policy=res.name, reliability=100 * k["reliability"]["all"],
                reliability_fc=100 * k["reliability_vs_forecast"]["all"],
                losses=100 * k["losses"]["all"], margin=100 * k["margin"]["all"],
                min_margin=100 * min(k["margin"]["by"]), revenue=float(res.revenue.sum()),
                ebitda=float(res.ebitda.sum()), delivered_gwh=float(res.delivered.sum() / 1000),
                re_used=100 * k["re_used"]["all"], re_share=100 * k["re_share"]["all"],
                stockout=100 * k["stockout_hours"]["all"])
