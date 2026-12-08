"""Fit three parameters so that the STATUS QUO matches the case study.

Reliability 78% -> DISCOM contract demand, losses 10% -> idle standby draw,
EBITDA at the 12% floor -> fixed site opex. The AI policy is never run here.
"""
from scipy.optimize import brentq

from . import simulate, world
from .config import Params


def calibrate(p=Params()):
    w = world.load()
    for _ in range(3):
        def kpi(key, **kw):
            return simulate.run(p.but(**kw), w, simulate.BASE).kpi[key]["all"]

        p = p.but(discom_frac=brentq(lambda v: kpi("reliability", discom_frac=v) - 0.78,
                                     0.02, 0.80, xtol=2e-4))
        p = p.but(standby=brentq(lambda v: kpi("losses", standby=v) - 0.10, 0.001, 0.015, xtol=2e-6))
        p = p.but(fixed_opex=brentq(lambda v: kpi("margin", fixed_opex=v) - 0.12, 500, 25000, xtol=1))
    return p, simulate.summary(simulate.run(p, w, simulate.BASE))


if __name__ == "__main__":
    p, s = calibrate()
    print(f"discom_frac={p.discom_frac:.4f} standby={p.standby:.6f} fixed_opex={p.fixed_opex:.0f}")
    print(s)
