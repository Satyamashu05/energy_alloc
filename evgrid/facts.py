"""Single source for every number quoted in the report, deck and dashboard."""
import json

import pandas as pd

from .config import CLUSTERS, OUT, Params
from .experiments import UPGRADE


def md(df, fmt=None):
    df = df.copy()
    numeric = [pd.api.types.is_numeric_dtype(df[c]) for c in df]
    for c in df:
        if pd.api.types.is_float_dtype(df[c]):
            f = (fmt or {}).get(c, "{:.1f}")
            df[c] = df[c].map(lambda v: "–" if pd.isna(v) else f.format(v))
    lines = ["| " + " | ".join(map(str, df.columns)) + " |",
             "|" + "|".join("--:" if n else "---" for n in numeric) + "|"]
    lines += ["| " + " | ".join(map(str, r)) + " |" for r in df.values]
    return "\n".join(lines)


def facts():
    csv = lambda name: pd.read_csv(OUT / f"{name}.csv")
    L, C, LO, S = csv("ladder"), csv("clusters"), csv("leave_one_out"), csv("stress_tests")
    R, B, X = csv("robustness"), csv("status_quo_bid_rule"), csv("scalability")
    E, G, F = csv("economics"), csv("expansion"), csv("forecast_scorecard")
    M = json.loads((OUT / "monte_carlo_summary.json").read_text())
    prob, p = M["probability"], Params()
    ai = S[S.policy == "AI"].set_index("scenario")
    sq = S[S.policy == "Status quo"].set_index("scenario")
    plan = ai.loc["Remedy: Delhi/Mumbai connection upgrade"]
    loo = LO.set_index("policy")
    one, zero = "{:.1f}".format, "{:,.0f}".format
    pc = lambda v: "over 99" if 0.995 <= v < 1 else f"{100 * v:.0f}"

    k = {}
    for i, r in L.iterrows():
        for short, col in (("r", "reliability"), ("rf", "reliability_fc"), ("l", "losses"),
                           ("m", "margin"), ("mm", "min_margin"), ("re", "re_used"), ("so", "stockout")):
            k[f"{short}{i}"] = one(r[col])
        k[f"e{i}"] = zero(r.ebitda)
    for short, col in (("r", "reliability"), ("rf", "reliability_fc"), ("l", "losses"),
                       ("m", "margin"), ("mm", "min_margin"), ("re", "re_used")):
        k[f"{short}u"] = one(plan[col])
    base, full = L.iloc[0], L.iloc[5]
    cap = B.iloc[-1].reliability
    k.update(
        eu=zero(plan.ebitda),
        upl=one(100 * (full.reliability / base.reliability - 1)),
        uplu=one(100 * (plan.reliability / base.reliability - 1)),
        cut=one(100 * (1 - full.losses / base.losses)),
        cutu=one(100 * (1 - plan.losses / base.losses)),
        gain=one(full.reliability - base.reliability),
        egain=zero(full.ebitda - base.ebitda),
        g1=one(L.reliability[1] - L.reliability[0]), g2=one(L.reliability[2] - L.reliability[1]),
        g3=one(L.reliability[3] - L.reliability[2]), g4=one(L.reliability[4] - L.reliability[3]),
        g5=one(L.reliability[5] - L.reliability[4]),
        tariff_up=one(100 * ((full.revenue / full.delivered_gwh)
                             / (L.revenue[4] / L.delivered_gwh[4]) - 1)),
        e_price=zero(full.ebitda - L.ebitda[4]),
        more=zero(100 * (full.delivered_gwh / base.delivered_gwh - 1)),
        r5_del=one(C.reliability_after[0]), ru_del=one(plan.rel_0), l5_mum=one(C.losses_after[1]),
        r_cap=one(cap), gain_cap=one(full.reliability - cap),
        r_noml=one(loo.loc["Without ML forecasts"].reliability),
        mm_noml=one(loo.loc["Without ML forecasts"].min_margin),
        l_nosleep=one(loo.loc["Without module sleep"].losses),
        up_mw=zero((p.grid * (UPGRADE - 1)).sum()),
        r_d10=one(ai.loc["Demand +10%, forecast"].reliability),
        r_crisis=one(ai.loc["FY23 price crisis (real series)"].reliability),
        mm_crisis=one(ai.loc["FY23 price crisis (real series)"].min_margin),
        mm_low=one(ai.loc["Demand -15%"].min_margin),
        r_err=one(ai.loc["Forecast errors x2"].reliability),
        mm_err=one(ai.loc["Forecast errors x2"].min_margin),
        mc_n=str(prob["runs"]), p_rel=pc(prob["reliability_level"]), p_loss=pc(prob["loss_level"]),
        p_mar=pc(prob["margin_all_clusters"]), p_port=pc(prob["portfolio_margin"]),
        p_all=pc(prob["all_three"]), p_rel_u=pc(prob["plan_reliability"]),
        p_loss_u=pc(prob["plan_loss"]), p_mar_u=pc(prob["plan_margin_all_clusters"]),
        p_all_u=pc(prob["plan_all_three"]), p_better=pc(prob["better_than_status_quo"]),
        p_cut=pc(prob["loss_cut"]), p_uplift=pc(prob["reliability_uplift"]),
        t_da=f"{X.day_ahead_seconds[0]:.2f}", t_160=zero(X.day_ahead_seconds.iloc[-1]),
        t_rt=one(X.hourly_ms_p95[0]), vars=zero(X.variables[0]),
        cd=one(100 * p.discom_frac), sb=f"{100 * p.standby:.2f}", opex=zero(p.fixed_opex),
        npv=zero(E.npv_12pct_cr[0]), npv_ai=zero(E.npv_12pct_cr[1]),
        npv_q=zero(E.npv_12pct_cr[4]), capex=zero(E.capex_cr[0]),
        payback=zero(E.payback_months[0]), payback_q=zero(E.payback_months[4]),
    )

    k["ladder_table"] = md(L[["policy", "reliability", "losses", "margin", "min_margin", "re_used", "ebitda"]]
        .set_axis(["Step", "Reliability %", "Losses %", "EBITDA %", "Weakest %", "RE used %", "EBITDA ₹ cr"], axis=1),
        {"EBITDA ₹ cr": "{:,.0f}"})
    k["loo_table"] = md(LO[["policy", "reliability", "losses", "min_margin", "ebitda"]]
        .set_axis(["Variant", "Reliability %", "Losses %", "Weakest EBITDA %", "EBITDA ₹ cr"], axis=1),
        {"EBITDA ₹ cr": "{:,.0f}"})
    k["cluster_table"] = md(C.set_axis(["Cluster", "Reliability before", "Reliability after", "Losses before",
                                        "Losses after", "EBITDA before", "EBITDA after"], axis=1))
    t = pd.DataFrame({"Scenario": ai.index, "Reliability, status quo": sq.reliability.values,
                      "Reliability, AI": ai.reliability.values, "Losses, AI": ai.losses.values,
                      "Portfolio EBITDA, AI": ai.margin.values, "Weakest EBITDA, AI": ai.min_margin.values,
                      "Gain ₹ cr": ai.ebitda.values - sq.ebitda.values})
    k["stress_table"] = md(t, {"Gain ₹ cr": "{:,.0f}"})

    q = lambda key: "{p50:.1f} ({p10:.1f} to {p90:.1f})".format(**M[key])
    k["mc_table"] = md(pd.DataFrame({
        "Goal": ["Reliability at least 89.7%", "Losses at most 8%", "Every cluster above 12% EBITDA", "All three together"],
        "AI: median (P10 to P90)": [q("ai_reliability"), q("ai_losses"), q("ai_min_margin"), ""],
        "AI: probability": [f"{k[x]}%" for x in ("p_rel", "p_loss", "p_mar", "p_all")],
        "AI + upgrade: median (P10 to P90)": [q("plan_reliability"), q("plan_losses"), q("plan_min_margin"), ""],
        "AI + upgrade: probability": [f"{k[x]}%" for x in ("p_rel_u", "p_loss_u", "p_mar_u", "p_all_u")]}))
    k["robust_table"] = md(R[["case", "base", "ai", "uplift_pct", "loss_ai", "min_margin_ai"]].set_axis(
        ["World", "Status quo %", "AI %", "Relative uplift %", "AI losses %", "AI weakest EBITDA %"], axis=1))
    label = [f"Expected price + ₹{float(v):.2f}" if v != "at cap" else "Already at the cap"
             for v in B.bid_margin.astype(str)]
    k["bid_table"] = md(pd.DataFrame({"Today's bid rule": label, "Status-quo reliability %": B.reliability,
                                      "AI gain, points": full.reliability - B.reliability}))
    k["scale_table"] = md(X[["clusters", "installed_gw", "variables", "constraints", "day_ahead_seconds",
                             "hourly_ms_p95"]].set_axis(["Clusters", "GW", "Variables", "Constraints",
                                                         "Day-ahead s", "Hourly p95 ms"], axis=1),
                          {"Day-ahead s": "{:.2f}"})
    k["expansion_table"] = md(G.set_axis(["Clusters", "GW", "Reliability %", "Losses %", "EBITDA %",
                                          "Weakest %", "EBITDA ₹ cr/yr"], axis=1), {"EBITDA ₹ cr/yr": "{:,.0f}"})
    k["econ_table"] = md(E[["case", "capex_cr", "npv_12pct_cr", "irr_pct", "payback_months"]].set_axis(
        ["Case", "Capital ₹ cr", "NPV ₹ cr", "IRR %", "Payback, months"], axis=1),
        {"Capital ₹ cr": "{:,.0f}", "NPV ₹ cr": "{:,.0f}", "Payback, months": "{:.0f}"})
    f = F[(F.period == "FY26 test")]
    names = dict(dc="DC load", swap="Swap load", solar="Solar", wind="Wind", price="IEX price")
    k["fc_table"] = md(pd.DataFrame([{
        "Target": names[n], "Status quo WAPE %": g.wape.iloc[0], "Model WAPE %": g.wape.iloc[2],
        "Improvement %": 100 * (1 - g.wape.iloc[2] / g.wape.iloc[0]),
        "80% band, raw coverage": g.cover80_raw.iloc[2], "80% band, calibrated": g.cover80.iloc[2]}
        for n, g in f.groupby("target", sort=False)]))
    A = csv("assumptions").fillna("")
    A["value"] = A["value"].astype(str)
    k["assump_table"] = md(A[["parameter", "value", "basis", "note"]].set_axis(
        ["Parameter", "Value", "Basis", "Note"], axis=1))
    k["tune_table"] = md(csv("policy_tuning_fy25")[["policy", "reliability", "losses", "min_margin", "ebitda"]]
        .set_axis(["Setting", "Reliability %", "Losses %", "Weakest EBITDA %", "EBITDA ₹ cr"], axis=1),
        {"EBITDA ₹ cr": "{:,.0f}"})
    k["cluster_names"] = ", ".join(CLUSTERS)
    return k
