"""The mathematical model: physics, stochastic day-ahead plan and real-time MPC.

Both optimisers use the same `physics` block, so a plan is always executable.
"""
from types import SimpleNamespace as NS

import numpy as np

from .lp import LP

HOURS = np.arange(24)
WEIGHTS = np.array([0.25, 0.50, 0.25])  # low, central, high net-load scenario
E_TARGET, B_TARGET = 0.50, 0.75  # midnight state of charge
E_VALUE, B_VALUE = 8.0, 14.0  # INR/kWh short of the midnight target
SOH = 0.95


def discom_tariff(p, hour):
    hour = np.asarray(hour)
    tod = np.where((hour >= 9) & (hour < 17), p.tod_solar,
                   np.where((hour >= 18) & (hour < 23), p.tod_peak, 1.0))
    return p.discom[:, None] * tod  # [cluster, hour]


def _kernel():
    k = np.zeros((24, 24))
    for s in HOURS:
        for t in HOURS:
            if 0 < abs(t - s) <= 4:
                k[t, s] = 5 - abs(t - s)
        k[:, s] /= k[:, s].sum()
    return k


KERNEL = _kernel()


def fill_ratio(p, price):
    """Share of a buy bid at the cap that is delivered."""
    return np.where(np.asarray(price) >= 9.9, p.cap_fill, 1.0)


def service_floor(m, p, v, dc_d, sw_d, weight=1.0):
    """Soft floor per channel and hour, for fairness between DC and swap customers."""
    for served, d in ((v.dc, dc_d), (v.sw, sw_d)):
        deep = m.var(len(d), cost=weight * p.fair_voll)
        m.row(p.fair_floor * d, np.inf, (served, 1), (deep, 1))


def response_matrix(demand, elasticity, shift):
    """D' = D + M @ delta: own-price response, part of which moves to nearby hours."""
    return (np.eye(24) - shift * KERNEL) * (elasticity * demand)


def storage_limits(p, pack):
    E, K = p.bess_mwh * SOH, pack * SOH
    return NS(E=E, K=K, e_lo=(p.bess_lo + p.reserve) * E, e_hi=p.bess_hi * E,
              b_lo=p.reserve * K, b_hi=p.pack_hi * K)


def physics(m, p, c, hours, lim, aux, e0, b0, cost_u, weight=1.0, sleep=True):
    """Feasible hourly operation of one cluster; returns the variable handles."""
    T = len(hours)
    grid, rated_dc, rated_sw = p.grid[c], p.dc_mw[c], p.swap_mw[c]
    cap_dc = rated_dc * p.avail * (1 - p.reserve)
    cap_sw = rated_sw * p.avail * (1 - p.reserve)
    margin = 1 - p.revenue_share
    w = weight

    sched = m.var(T)  # RE and DAM energy actually taken
    u = m.var(T, ub=p.discom_mw[c], cost=w * cost_u)
    imp = m.var((3, T), ub=(p.loss_width * grid)[:, None])
    dc = m.var(T, ub=cap_dc, cost=-w * (p.tariff_dc[c] * margin + p.voll))
    sw = m.var(T, cost=-w * (p.tariff_swap[c] * margin + p.voll))
    P = p.bess_c * lim.E[c]
    chg = m.var((2, T), ub=np.array([[0.5 * P], [0.5 * P]]))
    dis = m.var(T, ub=P, cost=w * p.wear_bess)
    z = m.var((2, T), ub=np.array([[p.pack_c[0] * lim.K[c]], [np.inf]]),
              cost=w * p.wear_pack[:, None])
    floor = p.warm_floor if sleep else 1.0
    on_dc = m.var(T, lb=floor * rated_dc)
    on_sw = m.var(T, lb=floor * rated_sw)

    keep = np.arange(1, T + 1)
    e = m.var(T, lb=np.minimum(lim.e_lo[c], e0 * (1 - p.bess_sd) ** keep - 1e-7),
              ub=lim.e_hi[c])
    b = m.var(T, lb=np.minimum(lim.b_lo[c], b0 * (1 - p.pack_sd) ** keep - 1e-7),
              ub=lim.b_hi[c])
    short_e = m.var(1, cost=w * E_VALUE)
    short_b = m.var(1, cost=w * B_VALUE)

    m.row(0, 0, (sched, 1), (u, 1), (imp[0], -1), (imp[1], -1), (imp[2], -1))
    m.row(-np.inf, p.usable_grid[c], (imp[0], 1), (imp[1], 1), (imp[2], 1))
    keep_in = 1 - p.loss_seg
    m.row(aux, aux, (imp[0], keep_in[0]), (imp[1], keep_in[1]), (imp[2], keep_in[2]),
          (dis, p.bess_eta_dis), (dc, -1 / p.eta_dc), (on_dc, -p.standby), (on_sw, -p.standby),
          (chg[0], -1), (chg[1], -1), (z[0], -1), (z[1], -1))
    m.row(-np.inf, 0, (dc, p.warm_margin), (on_dc, -1))
    m.row(-np.inf, 0, (z[0], p.warm_margin), (z[1], p.warm_margin), (on_sw, -1))
    m.row(-np.inf, cap_sw, (z[0], 1), (z[1], 1))

    start = np.zeros(T)
    start[0] = e0 * (1 - p.bess_sd)
    r = m.row(start, start, (e, 1), (chg[0], -p.bess_eta[0]), (chg[1], -p.bess_eta[1]), (dis, 1))
    if T > 1:
        m.entries(r[1:], e[:-1], -(1 - p.bess_sd))
    start = np.zeros(T)
    start[0] = b0 * (1 - p.pack_sd)
    r = m.row(start, start, (b, 1), (z[0], -p.pack_eta[0]), (z[1], -p.pack_eta[1]), (sw, 1))
    if T > 1:
        m.entries(r[1:], b[:-1], -(1 - p.pack_sd))
    # Charging power tapers as fewer depleted packs remain
    room = np.full(T, p.pack_c[1] * lim.b_hi[c])
    room[0] -= p.pack_c[1] * b0
    r = m.row(-np.inf, room, (z[0], 1), (z[1], 1))
    if T > 1:
        m.entries(r[1:], b[:-1], p.pack_c[1])

    m.row(E_TARGET * lim.E[c], np.inf, (e[-1:], 1), (short_e, 1))
    m.row(B_TARGET * lim.K[c], np.inf, (b[-1:], 1), (short_b, 1))
    return NS(sched=sched, u=u, imp=imp, dc=dc, sw=sw, chg=chg, dis=dis, z=z,
              on_dc=on_dc, on_sw=on_sw, e=e, b=b)


def plan_day(p, f, pack, pool=True, price=True, sleep=True, stochastic=True, solver=None):
    """Two-stage stochastic LP solved at 10:00 on D-1.

    First stage (here and now): DAM volume, hourly prices, inter-cluster RE schedule.
    Second stage (per scenario): DISCOM draw, charging, storage and swaps.
    `f` holds arrays [scenario, 24, cluster] for dc, swap, gen, plus price[24], aux[24, cluster].
    """
    C, weights = len(p.installed), WEIGHTS if stochastic else np.ones(1)
    picked = range(3) if stochastic else [1]
    lim = storage_limits(p, pack)
    tariff = discom_tariff(p, HOURS)
    m = LP()

    # Bids never exceed the connection, so pro-rata fills cannot be gamed by bid inflation
    q = m.var((C, 24), ub=p.usable_grid[:, None],
              cost=f.fill * (f.price + p.dam_adder[:, None]))
    surplus = f.gen.min(0).T if pool else 0.0
    out = m.var((C, 24), ub=surplus, cost=p.wheel_fee)
    inn = m.var((C, 24), ub=np.inf if pool else 0.0)
    r = m.row(0, 0, (inn[0], 1), (out[0], -(1 - p.wheel_loss)))
    for c in range(1, C):
        m.entries(r, inn[c], 1.0)
        m.entries(r, out[c], -(1 - p.wheel_loss))

    band = p.band if price else 0.0
    delta = m.var((2, C, 24), lb=-band, ub=band)
    size = np.array([f.dc[1].T, f.swap[1].T])
    moved = m.var((2, C, 24), cost=p.price_friction * size)  # only move prices when it pays
    if price:
        m.row(0, np.inf, (moved, 1), (delta, -1))
        m.row(0, np.inf, (moved, 1), (delta, 1))
        # Revenue neutral each day, so the +/-20% band cannot ratchet tariffs upward. The
        # second term offsets what is lost when shifted load pays the off-peak price.
        offset = np.abs([p.elast_dc, p.elast_swap])[:, None, None] * p.band * size
        r = m.row(0, 0, (delta[:, :, 0], size[:, :, 0]))
        m.entries(r[:, :, None], delta[:, :, 1:], size[:, :, 1:])
        m.entries(r[:, :, None], moved, -offset)

    ops = {}
    for c in range(C):
        for k, s in enumerate(picked):
            v = physics(m, p, c, HOURS, lim, f.aux[:, c], E_TARGET * lim.E[c],
                        B_TARGET * lim.K[c], tariff[c], weights[k], sleep)
            m.row(-np.inf, f.gen[s, :, c], (v.sched, 1), (q[c], -f.fill), (out[c], 1), (inn[c], -1))
            for ch, (served, d, eps) in enumerate(((v.dc, f.dc[s, :, c], p.elast_dc),
                                                   (v.sw, f.swap[s, :, c], p.elast_swap))):
                r = m.row(-np.inf, d, (served, 1))
                if price:
                    m.entries(r[:, None], delta[ch, c][None, :],
                              -response_matrix(d, eps, p.shift))
            service_floor(m, p, v, f.dc[s, :, c], f.swap[s, :, c], weights[k])
            if s == 1:
                ops[c] = v

    x, obj = m.solve(solver)
    u_mid = np.array([x[ops[c].u] for c in range(C)]).T
    return NS(q=x[q].T, out=x[out].T, inn=x[inn].T, delta=x[delta].transpose(0, 2, 1),
              u=u_mid, obj=obj, size=(m.n, m.m))


def bid_ladder(p, plan):
    """Convert the plan into two price-quantity steps.

    Step 1 is the volume the stochastic plan needs: bid at the price cap, as a missed bid
    costs a lost session. Step 2 is the DISCOM energy in the plan, bid at the DISCOM landed
    cost less open-access adders and a risk discount: it clears only if IEX is cheaper.
    The hourly volumes apply equally to the four 15-minute IEX blocks of that hour.
    """
    limit = discom_tariff(p, HOURS).T - p.dam_adder - 0.30
    flexible = np.minimum(plan.u, p.usable_grid - plan.q)
    return NS(firm=plan.q, flexible=np.maximum(flexible, 0),
              limit=np.clip(limit, 0, 10))


def clear_bids(p, bid, mcp):
    return fill_ratio(p, mcp)[:, None] * (bid.firm + bid.flexible * (mcp[:, None] <= bid.limit))


def control_hour(p, c, hour, lim, avail, dc_d, sw_d, aux, tariff, e0, b0, sleep, solver):
    """Receding-horizon LP from `hour` to midnight; only the first hour is executed."""
    hours = HOURS[hour:]
    m = LP()
    v = physics(m, p, c, hours, lim, aux, e0, b0, tariff[c, hour:], 1.0, sleep)
    m.row(-np.inf, avail, (v.sched, 1))
    m.row(-np.inf, dc_d, (v.dc, 1))
    m.row(-np.inf, sw_d, (v.sw, 1))
    service_floor(m, p, v, dc_d, sw_d)
    x, _ = m.solve(solver)

    g = lambda idx: max(float(x[idx]), 0.0)
    return dict(sched=g(v.sched[0]), u=g(v.u[0]), dc=g(v.dc[0]), sw=g(v.sw[0]),
                i0=g(v.imp[0, 0]), i1=g(v.imp[1, 0]), i2=g(v.imp[2, 0]),
                c0=g(v.chg[0, 0]), c1=g(v.chg[1, 0]), dis=g(v.dis[0]),
                z0=g(v.z[0, 0]), z1=g(v.z[1, 0]),
                on=g(v.on_dc[0]) + g(v.on_sw[0]), e=g(v.e[0]), b=g(v.b[0]))
