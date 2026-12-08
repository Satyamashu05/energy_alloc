"""Invariants: case constraints, physics, accounting and absence of look-ahead."""
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from evgrid import forecast, model, simulate, world
from evgrid.config import PROCESSED, Params

DAYS = np.arange(88, 95)  # crosses a quarterly pack relocation


@pytest.fixture(scope="module")
def p():
    return Params()


@pytest.fixture(scope="module")
def w():
    return world.subset(world.load(), DAYS)


@pytest.fixture(scope="module", params=[simulate.BASE, simulate.LADDER[3], simulate.FULL],
                ids=["status_quo", "mpc", "full"])
def run(request, p, w):
    return request.param, simulate.run(p, w, request.param, keep_hourly=True)


def test_case_study_numbers(p):
    assert p.installed.sum() == 1200
    assert p.dc_mw.sum() == pytest.approx(720)
    assert p.swap_mw.sum() == pytest.approx(480)
    assert p.bess_mwh.sum() + p.pack_mwh.sum() == 600
    assert p.reserve == 0.05 and p.band == 0.20


def test_energy_balance_closes(run):
    assert abs(run[1].imbalance) < 0.01  # MWh over the week


def test_grid_connection_keeps_reserve(run, p):
    h = run[1].hourly
    assert (h["i0"] + h["i1"] + h["i2"] <= p.usable_grid + 1e-5).all()


def test_charger_reserve(run, p):
    h = run[1].hourly
    limit = p.avail * (1 - p.reserve)
    assert (h["dc"] <= p.dc_mw * limit + 1e-5).all()
    assert (h["z0"] + h["z1"] <= p.swap_mw * limit + 1e-5).all()


def test_discom_contract_demand(run, p):
    assert (run[1].hourly["u"] <= p.discom_mw + 1e-5).all()


def test_only_available_energy_is_used(run):
    h = run[1].hourly
    assert (h["sched"] <= h["avail"] + 1e-5).all()


def test_never_serves_more_than_demand(run):
    h = run[1].hourly
    assert (h["dc"] <= h["demand"][:, 0] + 1e-5).all()
    assert (h["sw"] <= h["demand"][:, 1] + 1e-5).all()


def test_state_of_charge_and_inventory_reserve(run, p):
    h = run[1].hourly
    for d in range(len(DAYS)):
        lim = model.storage_limits(p, h["packs"][d])
        assert (h["e"][d] <= lim.e_hi + 1e-4).all()
        # Below the reserve only through self-discharge, never through dispatch
        assert (h["e"][d] >= np.minimum(lim.e_lo, h["e0"][d] * (1 - p.bess_sd)) - 1e-4).all()
        assert (h["b"][d] >= np.minimum(lim.b_lo, h["b0"][d] * (1 - p.pack_sd)) - 1e-4).all()


def test_price_band(run, p, w):
    h = run[1].hourly
    prev = np.ones((2, 5))
    for d in range(len(DAYS)):
        rel = 1 + h["delta"][d]
        assert (rel >= (1 - p.band) * prev[:, None, :] - 1e-6).all()
        assert (rel <= (1 + p.band) * prev[:, None, :] + 1e-6).all()
        prev = (rel * h["demand"][d]).sum(1) / h["demand"][d].sum(1)


def test_tariffs_do_not_ratchet(run):
    h = run[1].hourly
    avg = ((1 + h["delta"]) * h["demand"]).sum() / h["demand"].sum()
    assert abs(avg - 1) < 0.02


def test_balancing_conserves_energy_and_packs(run, p):
    pol, r = run
    h = r.hourly
    assert h["packs"].sum(1) == pytest.approx(p.pack_mwh.sum())
    if pol.pool:
        assert h["inn"].sum() == pytest.approx(h["out"].sum() * (1 - p.wheel_loss), rel=1e-5)
    else:
        assert h["inn"].sum() == 0 and h["out"].sum() == 0


def test_reliability_cannot_exceed_one(run):
    k = run[1].kpi
    assert 0 < k["reliability"]["all"] <= 1 and 0 < k["reliability_vs_forecast"]["all"] <= 1


def test_price_suppressed_demand_still_counts(p, w):
    """Cutting demand through price must not raise reliability's numerator or shrink its base."""
    res = simulate.run(p.but(elast_dc=-0.9, shift=0.0), w, simulate.FULL)
    assert res.demand.sum() == pytest.approx((w.act["dc"] + w.act["swap"]).sum())


def test_bids_respect_connection_and_cap(p, w):
    r = simulate.run(p, w, simulate.FULL, keep_hourly=True)
    for b in r.bids:
        assert (b.firm + b.flexible <= p.usable_grid + 1e-5).all()
        assert (b.limit <= 10).all() and (b.limit >= 0).all()


def test_demand_response_conserves_shifted_energy():
    d = np.ones(24) * 10
    m = model.response_matrix(d, -0.35, 1.0)
    assert (m @ np.linspace(-0.2, 0.2, 24)).sum() == pytest.approx(0, abs=1e-9)


@pytest.mark.parametrize("target", forecast.TARGETS)
def test_no_look_ahead_in_features(target):
    """Corrupt everything measured after 10:00 on D-1: features for day D must not move."""
    df = pd.read_parquet(PROCESSED / "hourly_panel.parquet")
    df = df[(df.ts >= "2025-01-01") & (df.ts < "2025-07-01")].reset_index(drop=True)
    day = pd.Timestamp("2025-05-15")
    cutoff = day - pd.Timedelta(hours=14)
    bad = df.copy()
    late = bad.ts >= cutoff
    if target == "price":
        late = bad.ts >= day  # day D-1 prices were published on D-2
    bad.loc[late, target] = 999.0
    cols = lambda x: x[(x.ts >= day) & (x.ts < day + pd.Timedelta(days=1))].drop(columns="y")
    pd.testing.assert_frame_equal(cols(forecast.features(df, target)),
                                  cols(forecast.features(bad, target)))


def test_perfect_foresight_is_an_upper_bound(p, w):
    full = simulate.run(p, w, simulate.FULL)
    best = simulate.run(p, w, replace(simulate.FULL, perfect=True))
    assert best.ebitda.sum() >= full.ebitda.sum()
