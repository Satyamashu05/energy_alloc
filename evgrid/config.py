"""Every assumption in one place.

Units: MW, MWh, INR/kWh. MWh x INR/kWh / 1e4 = INR crore.
Basis tags:  GIVEN (case study), SOURCED (public reference), ASSUMED (engineering or
commercial judgement), CALIBRATED (fitted on the status-quo policy only).
"""
from dataclasses import dataclass, field, replace
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"
OUT = ROOT / "outputs"
CACHE = OUT / "cache"

CLUSTERS = ["Delhi NCR", "Mumbai MMR", "Bengaluru", "Hyderabad", "Chennai"]
KEYS = ["del", "mum", "blr", "hyd", "che"]
START, END = "2021-04-01", "2026-04-01"
TEST = ("2025-04-01", "2026-04-01")  # FY26: untouched hold-out
VALID = ("2024-04-01", "2025-04-01")  # FY25: policy settings are chosen here


def arr(*v):
    return field(default_factory=lambda: np.array(v, float))


@dataclass
class Params:
    # GIVEN: 1,200 MW (60/40), 600 MWh, 5% reserve, +/-20% price band
    installed: np.ndarray = arr(336, 288, 240, 180, 156)
    dc_share: float = 0.60
    bess_mwh: np.ndarray = arr(67, 58, 48, 36, 31)  # ASSUMED split: 240 stationary
    pack_mwh: np.ndarray = arr(74, 62, 84, 74, 66)  # ASSUMED split: 360 in swap packs
    reserve: float = 0.05
    band: float = 0.20

    # ASSUMED demand at FY26 scale, average MW
    dc_avg: np.ndarray = arr(55, 44, 30, 20, 17)
    swap_avg: np.ndarray = arr(26, 18, 14, 9, 7)
    growth: float = 0.18

    # ASSUMED contracts, sized for about 35% of sourced energy (GIVEN)
    solar_mw: np.ndarray = arr(50, 35, 75, 60, 50)
    wind_mw: np.ndarray = arr(12, 12, 32, 22, 42)

    # Grid
    grid_frac: float = 0.25  # ASSUMED 4:1 oversubscription: sanctioned connection / installed charger MW
    discom_frac: float = 0.1499  # CALIBRATED: DISCOM contract demand / grid connection
    avail: float = 0.95  # ASSUMED charger availability
    loss_seg: np.ndarray = arr(0.015, 0.035, 0.055)  # ASSUMED marginal network loss
    loss_width: np.ndarray = arr(0.50, 0.30, 0.20)  # ASSUMED share of connection per loss segment

    # ASSUMED conversion and battery engineering
    eta_dc: float = 0.950
    standby: float = 0.005510  # CALIBRATED: energised-idle draw / rated MW
    warm_floor: float = 0.15
    warm_margin: float = 1.15
    aux: float = 0.00012  # cooling MW per MWh of storage per degree C above 22
    bess_c: float = 0.5
    bess_eta: np.ndarray = arr(0.975, 0.955)  # slow / fast charge
    bess_eta_dis: float = 0.96
    bess_sd: float = 0.0001
    bess_lo: float = 0.10
    bess_hi: float = 0.92
    pack_c: np.ndarray = arr(0.30, 1.20)
    pack_eta: np.ndarray = arr(0.975, 0.940)
    pack_sd: float = 0.0004
    pack_hi: float = 0.96
    wear_bess: float = 0.90  # INR/kWh discharged
    wear_pack: np.ndarray = arr(0.60, 1.10)  # INR/kWh charged, slow / fast

    # Commercial (INR/kWh, ex-GST)
    tariff_dc: np.ndarray = arr(17.0, 18.5, 17.5, 17.5, 18.0)  # SOURCED range 15-25
    tariff_swap: np.ndarray = arr(19.5, 21.0, 20.0, 20.0, 20.5)  # ASSUMED
    re_cost: np.ndarray = arr(4.6, 5.0, 4.3, 4.6, 4.5)  # ASSUMED landed, take-or-pay
    dam_adder: np.ndarray = arr(1.5, 1.9, 1.5, 1.6, 1.6)  # ASSUMED open-access adders
    # SOURCED base (BEE state EV tariff annexure) + ASSUMED surcharge and duty
    discom: np.ndarray = arr(5.6, 7.6, 6.0, 6.5, 7.2)
    tod_solar: float = 0.80  # ASSUMED time-of-day multiplier, 09:00-17:00
    tod_peak: float = 1.20  # ASSUMED time-of-day multiplier, 18:00-23:00
    demand_charge: np.ndarray = arr(0, 75, 200, 100, 138)  # SOURCED INR/kVA/month
    wheel_fee: float = 0.90  # ASSUMED inter-state scheduling charge
    wheel_loss: float = 0.035  # ASSUMED inter-state transmission loss
    revenue_share: float = 0.14  # ASSUMED site host, payments, aggregator
    fixed_opex: float = 9073.0  # CALIBRATED INR/kW/year
    platform_opex: float = 18.0  # ASSUMED INR crore/year
    platform_capex: float = 90.0  # ASSUMED INR crore
    move_cost: float = 120.0  # ASSUMED INR/kWh of pack inventory trucked between metros

    # ASSUMED behaviour
    elast_dc: float = -0.35
    elast_swap: float = -0.25
    shift: float = 0.75  # share of responsive demand that moves within +/-4 h

    cap_fill: float = 0.55  # ASSUMED pro-rata fill of buy bids when IEX clears at the INR 10 cap
    bid_margin: float = 0.25  # ASSUMED status quo: bid at expected price + INR 0.25

    # Policy settings, chosen on FY25 only
    voll: float = 8.0
    fair_floor: float = 0.90  # hourly service floor in each channel, soft
    fair_voll: float = 15.0   # extra INR/kWh short of that floor, so swaps cannot starve DC
    price_friction: float = 0.05  # INR/kWh cost of a full unit of tariff change
    scen_z: float = 0.5  # standard deviations for low / high day-ahead scenarios

    @property
    def dc_mw(self):
        return self.installed * self.dc_share

    @property
    def swap_mw(self):
        return self.installed * (1 - self.dc_share)

    @property
    def grid(self):
        return self.installed * self.grid_frac

    @property
    def usable_grid(self):
        return self.grid * (1 - self.reserve)

    @property
    def discom_mw(self):
        return self.grid * self.discom_frac

    def but(self, **kw):
        return replace(self, **kw)
