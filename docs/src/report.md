<div class="cover">
<div class="kicker">Hackathon case study</div>

# An AI decision framework for EV charging and battery-swap networks

<p class="sub">Real-time energy allocation, storage optimisation, IEX bidding and dynamic pricing across Delhi NCR, Mumbai MMR, Bengaluru, Hyderabad and Chennai</p>

<div class="kpis">
<div><b>{r0} → {r5}%</b><span>service reliability<br>target 89.7%</span></div>
<div><b>{l0} → {l5}%</b><span>energy losses<br>target 8%</span></div>
<div><b>{mm0} → {mm5}%</b><span>EBITDA, weakest cluster<br>target above 12%</span></div>
</div>

<p class="note">Results come from an hourly closed-loop replay of FY26 (April 2025 to March 2026). Weather is real. IEX prices are real where public and reconstructed elsewhere. Charging demand and operator economics are simulated, because the case supplies no data. They are evidence that the method works, not a forecast for a particular company.</p>
</div>

## 1. Executive summary

**We recommend deploying a forecast–plan–bid–operate system in all five metros, together with a {up_mw} MW grid-connection upgrade in Delhi and Mumbai.** The software alone meets the three goals in the base-case replay. The upgrade gives the headroom to keep meeting the reliability goal when conditions worsen.

| Goal | Status quo | Target | AI system | AI + grid upgrade |
|---|--:|--:|--:|--:|
| Service reliability | {r0}% | 89.7% | **{r5}%** | **{ru}%** |
| Relative improvement | | 15% | **{upl}%** | **{uplu}%** |
| Reliability against forecast demand | {rf0}% | | {rf5}% | {rfu}% |
| Storage and conversion losses | {l0}% | 8% | **{l5}%** | **{lu}%** |
| Relative reduction | | 20% | **{cut}%** | **{cutu}%** |
| EBITDA margin, portfolio | {m0}% | above 12% | **{m5}%** | **{mu}%** |
| EBITDA margin, weakest cluster | {mm0}% | above 12% | **{mm5}%** | **{mmu}%** |
| Annual EBITDA | ₹{e0} cr | | ₹{e5} cr | ₹{eu} cr |
| Contracted renewables used | {re0}% | | {re5}% | {reu}% |

**What creates the improvement**

1. **Bids that clear.** A single bid at the expected price fails in the evening hours when demand peaks. Separating must-have from opportunistic volume is the largest reliability lever ({g2} points).
2. **Storage used as a time machine.** Charging packs and batteries ahead of the evening peak, and putting idle charger modules to sleep, takes losses from {l2}% to {l3}%. It also cuts hours with severe swap stock-outs from {so0}% to {so5}%.
3. **Renewables and packs moved to where they are short.** Pooling lifts renewable use from {re3}% to {re4}%. It also lifts the weakest cluster's margin from {mm3}% to {mm4}%.
4. **Forecasts with honest uncertainty.** Without the ML forecasts, the full system falls to {r_noml}% reliability and {mm_noml}% weakest-cluster margin, and misses both goals.
5. **Prices that shift load without inflating tariffs.** Pricing adds {g5} points of reliability and ₹{e_price} cr a year, while the average realised tariff moves by only {tariff_up}%.

**What leadership should know before approving**

* **The target has little slack with software alone.** Delhi reaches only {r5_del}%, because its grid connection is full at peak. Even perfect forecasts would give only {r6}% network-wide.
* **The result depends on how the company bids today.** The case does not say. If it already bids at the price cap, the status quo would be about {r_cap}%, and the reliability gain would be about {gain_cap} points instead of {gain} points.
* **Joint success is not guaranteed.** In {mc_n} Monte Carlo runs, all three goals hold together in {p_all}% of runs with software alone and in {p_all_u}% with the upgrade. The AI beat the status quo on both reliability and EBITDA in {p_better}% of runs.

## 2. Reading the problem correctly

Six details in the case change the design.

| Detail in the case | Why it matters | How we handle it |
|---|---|---|
| Surplus and deficit clusters | Electrons in a Chennai battery cannot serve Delhi | Link metros only by scheduled renewable transfers (with fee and loss) and quarterly pack trucking |
| 1,200 MW installed | Charger nameplate is not deliverable power | Model the sanctioned connection (4:1 oversubscription). It is the true bottleneck |
| 600 MWh of storage | About half an hour at nameplate, so it cannot cover a shortage | Use it for intraday shifting and pre-charged swap inventory |
| Prices within ±20% of yesterday's average | A rule anchored on yesterday can compound daily | Enforce the band and hold the daily average near a fixed reference |
| Reliability against forecast demand | Can be gamed by under-forecasting, or by pricing customers away | Headline uses actual demand at the reference tariff, with the case's definition beside it |
| Hourly decisions and IEX windows | IEX clears 15-minute blocks, day-ahead | Optimise hourly, submit 96 blocks, re-optimise operations every hour |

**Targets in numbers.** A 15% relative rise from 78% is 89.7%. A 20% relative cut from 10% is 8%. "Margins above 12% across all clusters" is tested on each cluster separately, not on the portfolio. Hubs and swap stations are assumed to run round the clock, so every hour is an operational hour.

### Diagnosis of today's operation

![Weather, seasonality and timing](../../outputs/figures/09_variance.png)

* **Timing mismatch.** Load peaks around 21:00. Solar has gone by then and IEX prices are often at the ₹10 cap.
* **Weather on both sides.** Heat raises charging load. The monsoon moves the renewable mix from solar to wind within weeks, and wind is the hardest series to forecast.
* **Misplaced resources.** Delhi and Mumbai run out of grid headroom, while southern clusters let contracted renewable energy lapse and hold idle packs.
* **Rule-based operation.** Packs are recharged as soon as they return, which competes with drivers at the peak. Batteries follow a timer and every charger module stays energised.

## 3. End-to-end strategy

![Architecture](../../outputs/figures/02_architecture.png)

### The operating day

| Time | Decision | Engine | Output | Human role |
|---|---|---|---|---|
| 10:00, D-1 | Forecast load, swaps, solar, wind and price | LightGBM quantiles with conformal calibration | P10, P50 and P90 by cluster and hour | Alert if coverage drifts |
| By 10:30, D-1 | Volume, prices, transfers and storage targets | Stochastic LP, solved in {t_da} s | One joint plan for five metros | Review exceptions |
| Before gate closure | Bid | Two-step price-quantity ladder | 96-block bid file | Trader signs off |
| After clearing, D-1 | Publish | Band and fairness checks | Tariffs and fleet slots | Commercial override |
| Every hour on day D | Allocate power | One receding-horizon LP per metro, {t_rt} ms | Set-points for DC, packs, batteries and modules | Operator can override |
| D+1 | Settle and learn | P&L, loss and forecast attribution | KPI report, retraining trigger | Weekly review |
| Quarterly | Rebalance | Demand-share rule | Pack trucking orders | Logistics approval |

### Three levers, one objective

* **Demand forecasting** supplies a distribution rather than a single number, so the plan knows how much a wrong bid could cost.
* **Storage management** decides when to charge, how fast, and for whom. Every kWh carries its efficiency and wear cost.
* **Pricing** sits inside the same program as dispatch. A price moves only when shifting load relieves a real constraint or cuts cost.

AI and optimisation have separate jobs. **ML predicts and optimisation decides.** We did not use reinforcement learning for control, because the constraints here are hard, the decisions must be auditable by traders and regulators, and the program solves exactly in milliseconds.

## 4. Data, assumptions and forecasting

### 4.1 Five-year dataset

The case supplies no data and allows five years of hourly history to be assumed. We built 43,824 hours for each of the five clusters, from April 2021 to March 2026.

| Series | Status | Method |
|---|---|---|
| Weather at 15 sites | **Real** | ERA5 reanalysis for five cities, five solar sites and five wind sites |
| IEX day-ahead prices, Apr 2021 to Jan 2024 and Jan to Mar 2026 | **Real** | 15-minute market clearing prices |
| IEX day-ahead prices, Feb 2024 to Dec 2025 | Reconstructed | Real intraday shapes scaled to published levels |
| Solar and wind output | Derived | Physical power curves on real weather |
| Charging and swap demand | Simulated | Three customer segments, weather, calendar, growth and correlated shocks |
| Weather forecasts, battery health | Simulated | Realistic forecast errors, heat and cycle fade |

![IEX prices](../../outputs/figures/10_prices.png)

### 4.2 Key assumptions

| Parameter | Value | Basis |
|---|---|---|
| Installed capacity | 1,200 MW: 720 DC, 480 swap | Given |
| Installed by metro (Delhi / Mumbai / Bengaluru / Hyderabad / Chennai) | 336 / 288 / 240 / 180 / 156 MW | Assumed |
| Storage | 240 MWh stationary and 360 MWh in packs | Assumed split of the given 600 |
| Average demand, FY26 | 166 MW DC and 74 MW swap | Assumed |
| Renewable contracts | 270 MW solar and 120 MW wind, take-or-pay | Sized for about 35% of energy |
| Grid connection | 25% of installed, of which 5% is held in reserve | Assumed, reserve given |
| DISCOM contract demand | {cd}% of connection | Calibrated |
| Reference tariff, excluding GST | DC ₹17.0–18.5 and swap ₹19.5–21.0 per kWh | Market range ₹15–25 |
| Landed renewable cost | ₹4.3–5.0 per kWh | Assumed |
| IEX landed cost | Clearing price + ₹1.5–1.9 per kWh | Assumed adders |
| DISCOM energy | ₹5.6–7.6 per kWh, time-of-day 0.8 to 1.2 times | State EV tariffs plus surcharges |
| Conversion | 95% DC, 94–97.5% pack charging, 96% battery discharge | Assumed |
| Idle standby | {sb}% of rated power | Calibrated |
| Battery wear | ₹0.60–1.10 per kWh | Assumed |
| Price elasticity | DC −0.35, swap −0.25, 75% shifts in time | Assumed |
| Fill of bids at the ₹10 cap | 55% (tested at 35%) | Assumed |
| Site O&M, revenue share | ₹{opex} per kW-year, 14% | Calibrated, assumed |
| AI platform | ₹90 cr capital, ₹18 cr a year | Assumed |

The full machine-readable list is in `outputs/assumptions.csv`, and sources are in `data/DATA_SOURCES.md`.

### 4.3 How we avoided tuning to the answer

* **Calibration used the status quo only.** Three parameters were fitted so that today's policy shows 78% reliability, 10% losses and a 12% EBITDA margin (the floor the case asks to sustain). The AI policy was not run during calibration.
* **Policy settings were chosen on FY25.** The tested alternatives are in Appendix B. FY26 runs were also inspected while fixing implementation errors, so FY26 is a hold-out for the models but not a blind test of the whole design.
* **Both policies face the same physics.** Demand, weather, prices, efficiencies and contracts are identical.
* **Invariants are tested.** 43 automated tests cover energy conservation, reserves, the price band, bid limits and look-ahead leakage.

### 4.4 Forecasting

One pooled gradient-boosting model per target learns demand relative to its trailing 28-day level, so growth does not break the trees. It is refitted quarterly on a rolling three-year window. Inputs are calendar and festivals, forecast weather, lags available by 10:00 on D-1, and rolling levels. Conformal calibration corrects the interval width daily. The price model is stacked with ridge regression and persistence, weighted on recent errors.

![Forecast error](../../outputs/figures/08_forecasts.png)

{fc_table}

Price is the weakest forecast, only slightly better than persistence. This is why the bid ladder is designed to be safe when the price forecast is wrong.

{model}

## 6. Simulation results

The simulator replays all 8,760 hours of FY26 in closed loop: forecast, plan, clear bids against the price series, operate against actual demand and weather, then settle in INR.

![Headline results](../../outputs/figures/01_headline.png)

### 6.1 Value of each layer

Each step adds one capability to the one before it. The last bar is an unattainable upper bound with perfect foresight.

![Ladder](../../outputs/figures/03_ladder.png)

{ladder_table}

The order affects attribution, so we also removed one component at a time from the full system.

{loo_table}

### 6.2 Cluster results

![Clusters](../../outputs/figures/04_clusters.png)

{cluster_table}

The goals for reliability and losses are network-level goals and are met. Two clusters miss the same numbers locally. Delhi's reliability is limited by its connection, and Mumbai's losses are {l5_mum}% because its network runs heavily loaded. Every cluster meets the margin goal.

### 6.3 Dynamic bidding, storage and pricing in action

![Day replay](../../outputs/figures/07_day_replay.png)

* **Bidding.** Step 1 is bid at the cap for volume the plan cannot do without. Step 2 clears only when IEX undercuts DISCOM. A sample file for this day is `outputs/sample_iex_bid_sheet.csv`.
* **Storage.** Packs are filled through the cheap solar hours and again before the evening, then drawn down at the peak when power is scarce and expensive.
* **Pricing.** Discounts pull load into uncongested hours and premiums push it out of full ones. In production, limit changes to a few price periods a day so that drivers can follow them.
* **Fairness.** A soft 90% service floor for each channel stops the optimiser serving higher-margin swaps at the expense of DC drivers.

### 6.4 Losses

![Losses](../../outputs/figures/05_losses.png)

Most of the saving is idle standby. Forecast-driven sleep and wake keeps 15% of modules warm, plus a 15% margin over expected load. Without it, losses are {l_nosleep}%, so module-level control must be confirmed with the charger makers during the pilot. Some components rise slightly because the AI delivers {more}% more energy through the same network and cycles storage deliberately.

### 6.5 EBITDA bridge

![EBITDA bridge](../../outputs/figures/06_ebitda_bridge.png)

Most of the gain is recovered revenue from sessions that used to be lost. Battery wear and the AI platform's operating cost are charged inside EBITDA.

## 7. Scenarios and robustness

### 7.1 Seventeen stress tests

Each scenario replays the full year for both policies.

![Stress tests](../../outputs/figures/11_stress.png)

{stress_table}

**Where it breaks, and the response**

| Failure | Evidence | Response |
|---|---|---|
| Demand outgrows the connection | +10% demand gives {r_d10}% reliability | Upgrade connections, and trigger this at 85% peak utilisation |
| Sustained price shock | FY23 crisis prices give {r_crisis}% reliability and {mm_crisis}% weakest margin | Hedge 20–30% of evening volume through term-ahead or storage contracts, and allow a controlled tariff pass-through |
| Demand slump | −15% demand gives {mm_low}% weakest margin | Renegotiate southern take-or-pay volumes and make site fees variable |
| Poor forecasts | Doubled errors give {r_err}% reliability and {mm_err}% weakest margin | Drift alarms, retraining and wider scenarios |
| Charger outages | 80% availability changes nothing | Chargers are not the bottleneck, so capital should go to connections first |

### 7.2 Monte Carlo

We ran {mc_n} joint draws of demand, solar, wind, price level, forecast error, elasticity, DISCOM tariff, O&M, availability, cap fill and efficiency. Each draw samples one random week per quarter.

![Monte Carlo](../../outputs/figures/12_montecarlo.png)

{mc_table}

Measured against the status quo in the same draw, the 20% loss cut holds in {p_cut}% of runs and the 15% reliability uplift in {p_uplift}%. The absolute 8% loss level is missed mainly when charger conversion efficiency is drawn low, which no dispatch policy can fix.

The margin and reliability goals pull against each other. High demand strains reliability while low demand strains the margin of the smallest clusters. This is why joint probability is lower than each probability alone, and why the plan pairs software with connection and contract actions.

### 7.3 Does the conclusion survive a different calibration?

We changed the structural assumptions, recalibrated the status quo to 78% each time, and reran the unchanged AI policy.

{robust_table}

The status-quo bidding rule is the most influential unknown, so we also varied it without recalibration.

{bid_table}

The first pilot task should therefore be an audit of twelve months of actual bids, fills and lost sessions.

## 8. Scalability

![Scalability](../../outputs/figures/13_scalability.png)

{scale_table}

* **Computation.** The day-ahead program has about {vars} variables for five clusters. At 160 clusters (38 GW) it solves in {t_160} seconds on one core. The hourly controller decomposes by metro, so it scales out horizontally and one metro's failure does not stop the others.
* **Cloud design.** Use an event stream for charger, battery and meter telemetry, a time-series store and feature store, scheduled containers for training and planning, and one autoscaled stateless controller per metro. Edge controllers hold the last safe schedule if the cloud link drops.
* **Business.** A new city needs configuration (contracts, tariff and connection) and starts on the pooled model before its own history accumulates.

{expansion_table}

The expansion test copies the five existing profiles. It proves computational and cost scaling, but says nothing about demand in new cities.

## 9. Economic feasibility

![NPV](../../outputs/figures/14_economics.png)

{econ_table}

Cases use a five-year life, a 50%, 80% then 100% ramp, 25.17% tax, straight-line depreciation and a 12% discount rate. The grid upgrade is priced at ₹1.5 cr per MW, which is an assumption to replace with DISCOM quotations. The investment still pays back if only a quarter of the simulated gain is realised. Its NPV turns slightly negative only if that shortfall is combined with crediting the whole bidding fix to the status quo.

## 10. Implementation

### 10.1 Roadmap

| Phase | Months | Work | Gate to proceed |
|---|---|---|---|
| 0. Prove the baseline | 0–1 | Audit bids, fills, lost sessions, standby draw and meter losses | Baseline reproduced within 2 points |
| 1. Shadow mode | 2–3 | Forecasts and recommended bids run beside the traders | Better than current forecasts for 30 days |
| 2. Bid and forecast live | 3–5 | Two-step bids with trader sign-off | Fewer unfilled must-have hours |
| 3. Storage control | 4–7 | Bengaluru pilot: MPC, pack scheduling, module sleep | Losses down 1.5 points with no safety events |
| 4. Balancing and pricing | 6–9 | Inter-state schedules, pack moves, A/B-tested tariffs | Positive margin with stable complaints |
| 5. Scale and de-bottleneck | 6–12 | All metros, Delhi and Mumbai connection upgrade | All three goals met for 60 days |

### 10.2 Guardrails and compliance

| Area | Control |
|---|---|
| Reserve | 5% of connection, charger capacity, battery and pack inventory is never offered to the optimiser |
| Priority customers | Emergency and priority fleets draw on the reserve and are exempt from dynamic premiums |
| Pricing | Hard ±20% band, a stable daily average and advance publication. Check state ceilings on EV service charges before launch |
| Market conduct | Bids never exceed connection capacity, so pro-rata fills are not gamed. Every bid is logged with its forecast |
| Grid rules | Open access, GNA, scheduling and deviation settlement to be confirmed with each SLDC and CERC's current regulations |
| Battery safety | The battery management system overrides the optimiser, with SoC, C-rate and temperature limits |
| Privacy | Forecast on aggregated hub data and minimise personal data under the DPDP Act, 2023 |
| Failure | If a solver or data feed fails, fall back to the last safe schedule and then to rules, and alert an operator |

### 10.3 Risk register

| Risk | Likelihood | Impact | Mitigation | Owner |
|---|---|---|---|---|
| Simulated gains do not transfer | Medium | High | Shadow mode and staged gates | Programme lead |
| Evening cap-hour curtailment | High | Medium | Pre-charge, hedge, DISCOM backstop | Head of trading |
| Connection approvals are late | Medium | High | File early, use mobile batteries meanwhile | Infrastructure |
| Open-access charges rise | Medium | Medium | Costs are parameters, so re-plan daily | Regulatory affairs |
| Module sleep unsupported | Medium | Medium | Vendor test in phase 3 | Engineering |
| Customer backlash on prices | Medium | Medium | Discount-led messaging, fleet caps | Commercial |
| Cyber attack on controls | Low | High | Signed commands, network separation, edge limits | Security |

## 11. Limitations

* Demand, costs and the status-quo policy are simulated. Absolute rupee values should not be quoted as a forecast for a real operator.
* Nine months of FY26 prices are reconstructed. Only January to March 2026 is real within the test year.
* Each metro is one node, so queues at individual hubs and feeder limits inside a city are not modelled. Real reliability would be lower under both policies.
* Operation is hourly. Deviations inside the hour, deviation-settlement charges, real-time market purchases and bid-area price splits are outside the model. Unused scheduled energy is treated, conservatively, as fully paid and lost.
* The controller sees the current hour's demand at the start of that hour, as a stand-in for 15-minute telemetry.
* Demand and its drivers come from our own generator, so forecast accuracy on real charging logs is likely to be worse.
* Elasticities are assumed and need an A/B test.

## Appendix A. Full parameter list

{assump_table}

## Appendix B. Policy selection on FY25

{tune_table}

## Appendix C. Reproducibility and sources

All numbers in this report are generated by `python run_all.py`. See `README.md` for instructions and `data/DATA_SOURCES.md` for provenance and licences.

* Weather: [Open-Meteo historical archive, ERA5](https://open-meteo.com/en/docs/historical-weather-api)
* IEX prices: [Mendeley 7t5jg4ms99](https://data.mendeley.com/datasets/7t5jg4ms99/1), [Mendeley wzkrczdbhs](https://data.mendeley.com/datasets/wzkrczdbhs), [India Energy Atlas snapshot](https://github.com/India-Energy-Atlas/market-coupling-backtest)
* FY26 average IEX price: [IEX FY26 results coverage](https://www.kotakneo.com/news/market-news/iex-fy26-results-volume-141-bu-power-prices-fall/)
* State EV tariffs: [BEE Annexure A](https://beeindia.gov.in/sites/default/files/annexure-A.pdf)
* Public DC tariffs: [Bolt.Earth](https://bolt.earth/blog/ev-charging-station-cost-in-india), [Spinny](https://www.spinny.com/blog/ev-charging-costs-at-ev-charging-stations-in-india/)
* Exchange price cap: [CERC 60/MP/2026](https://cercind.gov.in/2026/ROP/60-MP-2026_130526.pdf)
* Open access: [CEEW](https://www.ceew.in/publications/tariff-reforms-decarbonisation-corporate-clean-energy-india)
* Storage economics: [IEEFA and JMK](https://ieefa.org/resources/viability-standalone-battery-energy-storage-tariffs-discovered-2025)
