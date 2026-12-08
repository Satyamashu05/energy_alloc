"""Choose policy settings on FY25 (validation). FY26 is not read here."""
from concurrent.futures import ProcessPoolExecutor

import pandas as pd

from . import simulate, world
from .config import OUT, VALID, Params

GRID = [
    ("default", {}, {}),
    ("no dynamic price", {}, dict(price=False)),
    ("no scenarios", {}, dict(stochastic=False)),
    ("no bid ladder", {}, dict(ladder=False)),
    ("scen_z 1.5", dict(scen_z=1.5), {}),
    ("voll 15", dict(voll=15.0), {}),
    ("voll 30", dict(voll=30.0), {}),
    ("no fairness floor", dict(fair_voll=0.0), {}),
    ("fair_voll 30", dict(fair_voll=30.0), {}),
    ("fair_floor 0.95", dict(fair_floor=0.95), {}),
    ("price_friction 1.0", dict(price_friction=1.0), {}),
    ("price_friction 3.0", dict(price_friction=3.0), {}),
    ("scen_z 1.0", dict(scen_z=1.0), {}),
    ("price_friction 0.15", dict(price_friction=0.15), {}),
]


def one(case):
    name, pk, fk = case
    r = simulate.run(Params().but(**pk), world.load(VALID),
                     simulate.Policy(**{**vars(simulate.FULL), **fk}))
    s = simulate.summary(r)
    return dict(s, policy=name, rel_dc=100 * r.kpi["reliability_dc"]["all"],
                rel_swap=100 * r.kpi["reliability_swap"]["all"])


if __name__ == "__main__":
    with ProcessPoolExecutor() as pool:
        t = pd.DataFrame(pool.map(one, GRID)).round(2)
    t.to_csv(OUT / "policy_tuning_fy25.csv", index=False)
    print(t.to_string())
