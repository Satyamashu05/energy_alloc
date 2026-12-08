# Presenter guide

For you, not for submission. Read it once fully, then rehearse from section 4.

## 1. The problem in plain words

* The company sells electricity to EVs in two ways: plug in (DC fast charging) or swap a battery.
* It buys power from three places: renewable contracts (paid for whether used or not),
  the IEX auction (held the day before, for each 15-minute slot), and the local DISCOM.
* Each city has a limited grid connection. Demand peaks around 9 pm, when there is no solar
  and IEX power is most expensive.
* It loses customers (78% served), wastes energy (10%) and must keep margins above 12%.

## 2. The solution in five sentences

1. **Forecast** tomorrow's demand, solar, wind and price as a range.
2. **Plan** at 10:00: how much to buy, what prices to post, what renewables to move between cities.
3. **Bid** in two steps: must-have volume at the price cap, optional volume only if cheap.
4. **Operate**: every hour, decide again who gets power (drivers, packs, batteries) and which charger modules sleep.
5. **Learn**: settle in rupees, retrain, and rebalance packs every quarter.

## 3. Terms you must be able to explain

| Term | One-line explanation |
|---|---|
| P10 / P50 / P90 | Low, middle and high forecast. 80% of outcomes should fall between P10 and P90 |
| Quantile regression | A model trained to predict a percentile instead of the average |
| Conformal calibration | Widen or narrow that band using recent forecast errors |
| LightGBM | Many small decision trees, each correcting the previous ones |
| WAPE | Total absolute error divided by total actual |
| Linear program (LP) | Best decision when costs and limits are linear, with a guaranteed optimum |
| Two-stage stochastic LP | Decide now (bid, price), adapt later (dispatch), averaged over scenarios |
| MPC | Re-plan to the end of the day every hour, execute only the first hour |
| DAM / MCP | Day-ahead market, and its market clearing price |
| Cap-hour pro-rating | At the price cap too many buyers bid, so each gets only part of the volume |
| Open access | Right to buy power from someone other than the DISCOM, for a fee |
| Take-or-pay | You pay for contracted renewables even if you do not use them |
| Value of lost load | Rupee penalty the optimiser feels for each kWh not served |
| Elasticity -0.35 | A 10% price rise cuts that hour's demand by 3.5% |
| Round-trip efficiency | Energy out of a battery divided by energy put in |
| C-rate | Charging speed. 1C fills a battery in an hour |
| EBITDA | Profit before interest, tax, depreciation and amortisation |
| NPV | Value today of future cash flows, minus the investment |

## 4. Eight-minute running order

| Time | Slides | Say |
|---|---|---|
| 0:00–0:50 | 1–2 | The answer first: three goals, three numbers, one recommendation |
| 0:50–1:40 | 3–4 | It is a timing and location problem. The traps in the brief |
| 1:40–2:50 | 5–7 | The loop, the forecasts, the one optimisation behind it |
| 2:50–3:50 | 8, then dashboard | Live demo |
| 3:50–4:50 | 9–12 | What each lever contributes |
| 4:50–6:00 | 13–14 | Where it breaks. Say it before they ask |
| 6:00–7:00 | 15–16 | Scale and money |
| 7:00–8:00 | 17–18 | Roadmap and the ask. Keep 19 for questions |

### One-minute demo

1. Open `submission/Demo_Dashboard.html`. It starts on 16 March 2026.
2. Point at the evening: the grey line collapses, the blue line holds up.
3. Point at packs: the AI refills before the evening.
4. Choose cluster **Delhi NCR**: it misses reliability, because the grid is full.
5. Choose scenario **Remedy: Delhi/Mumbai connection upgrade**: it now meets the target.
6. Choose **FY23 price crisis**: show that you do not hide failures.

## 5. Questions judges will ask

**Where did the data come from? None was given.**
The brief lets us assume five years of history. Weather is real (ERA5). IEX prices are real for
April 2021 to January 2024 and January to March 2026, and reconstructed in between. Demand is
simulated from segments, weather and calendar.

**So are the results real?**
No. They are a simulation that tests the decision method. That is why our ask is a shadow pilot
on real data.

**Did you tune it to hit the targets?**
The status quo was calibrated to the case's 78% and 10% without running the AI. Policy settings
were picked on FY25. We did look at FY26 while fixing bugs, so it is not a fully blind test.

**Why does the status quo fail so much?**
We assumed it bids at the expected price plus 25 paise, so its bids fail when prices spike.
If it already bids at the cap it would be at 88.2% and our reliability gain would be about 2.4 points.
The loss and margin gains would largely remain. Auditing this is pilot task one.

**Isn't the bid fix trivial then?**
It is simple and it is the biggest reliability lever, but alone it reaches 88.9% reliability,
9.7% losses and a 6.5% weakest margin. It misses all three goals.

**What does AI add over optimisation?**
Remove the ML forecasts and the full system drops to 88.9% reliability and a 9.5% weakest margin.

**Why not reinforcement learning or deep learning?**
Constraints are hard and bids must be auditable. The LP gives the exact optimum in milliseconds.
With about 44,000 rows per city of tabular data, boosted trees are the right tool. Perfect
forecasts would add only 0.7 points, so a fancier model has little room to help.

**How can batteries balance demand between cities?**
They cannot. Only scheduled renewable energy moves (with a fee and 3.5% loss), and packs move
by truck once a quarter.

**Can dynamic pricing exploit customers?**
The band is hard, the daily average stays near the reference, and priority fleets are exempt
(a proposed operating rule, not simulated). Demand lost to pricing counts against our reliability.

**How do you define reliability?**
Delivered divided by actual demand at the reference tariff: 90.6%. Against forecast demand,
as the case words it: 90.4%. Both pass.

**How do losses fall by a fifth when conversion physics is fixed?**
Mostly idle standby: modules sleep when not needed. Without that, losses are 9.8%. It needs
vendor confirmation, and we say so.

**Do all clusters meet all goals?**
All meet the margin goal. Reliability and loss goals are network-level: Delhi is at 83.5%
reliability and Mumbai at 8.2% losses. The upgrade takes Delhi to 90.4%.

**What is the probability of success?**
All three together: 24% with software alone, 47% with the upgrade. The portfolio margin is above
12% in over 99% of runs. The fragile piece is the smallest clusters' margin, which needs contract
renegotiation.

**Is a 173% IRR believable?**
Not at face value. It assumes the simulated gain is realised. At a quarter of the gain, the AI
alone still returns 42.5% with a 27-month payback. That is the number to defend.

**Why 15-minute bids from an hourly model?**
The brief says hourly decisions. We repeat each hour's volume in its four blocks. The model
extends to 96 blocks by changing the time index.

**How does it scale?**
160 clusters plan in about 13 seconds on one core. The hourly controller is independent per city.

**How is this a cloud system?**
Event stream for telemetry, feature store, scheduled training and planning containers, one
stateless autoscaled controller per city, and edge controllers with a safe fallback schedule.

**How do you know the simulator is correct?**
43 automated tests: energy balance to within 0.01 MWh, every limit, the price band, and a test
that corrupts future data to prove the forecasts cannot see it.

## 6. Check before submitting

* Add team and member names to slide 1 and, if required, to the report cover (`docs/src/report.md`).
* Check the hackathon's page or slide limit, and its rules on AI assistance and disclosure.
* Open the .pptx in PowerPoint once. It was checked through a Chromium rendering, not in PowerPoint.
* Tariffs and open-access charges are indicative. Do not present them as current regulatory orders.
* Run `python run_all.py --quick` once, so you have seen it work before anyone asks.
