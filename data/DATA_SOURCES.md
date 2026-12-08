# Data sources and provenance

The case study supplied no dataset and says five years of hourly history may be assumed.
This project builds that history (April 2021 to March 2026) from real public data wherever
it exists and labels everything else.

## What is real and what is not

| Series | Status | Source or method |
|---|---|---|
| Weather, 15 sites, hourly, 5 years | **Real** (reanalysis) | ERA5 through the [Open-Meteo archive](https://open-meteo.com/en/docs/historical-weather-api), CC BY 4.0 |
| IEX DAM, Apr 2021 to Dec 2022, 15-minute | **Real** | [Mendeley Data 7t5jg4ms99](https://data.mendeley.com/datasets/7t5jg4ms99/1), CC BY 4.0 |
| IEX DAM, Jan 2022 to Jan 2024, 15-minute | **Real** | [Mendeley Data wzkrczdbhs](https://data.mendeley.com/datasets/wzkrczdbhs), CC BY 4.0. Rebuilt from its lag-feature table; 99.75% identical to the first dataset over the 2022 overlap |
| IEX DAM, Jan to Mar 2026, 15-minute | **Real** | [India Energy Atlas market-coupling-backtest](https://github.com/India-Energy-Atlas/market-coupling-backtest), a snapshot of IEX published data |
| IEX DAM, Feb 2024 to Dec 2025 | **Reconstructed** | See below |
| Solar and wind generation | **Derived** | PV and turbine power curves applied to real weather at plausible contract sites |
| Charging and swap demand | **Simulated** | Segment shapes x real weather x calendar x growth x correlated noise x random events |
| Day-ahead weather forecasts | **Simulated** | Real weather plus autocorrelated forecast error |
| Battery state of health | **Simulated** | Heat-accelerated calendar fade plus cycle fade |
| Operator costs, contracts, capacities by metro | **Assumed** | Listed with a basis tag in `outputs/assumptions.csv` |

## How the February 2024 to December 2025 price gap was filled

* **Intraday shape:** the same month and weekday in real 2023 data, adjusted for the deeper
  solar-hour trough seen in real January to March 2026 data.
* **Daily variation, FY25:** a public daily IEX price file
  ([source](https://github.com/pranavpatil0087/Power-Shortage-Predictor-for-Indian-States)).
  It is labelled day-ahead but does not match the 15-minute day-ahead data on overlapping
  dates (MAE INR 0.81/kWh), so it is used only for day-to-day variation.
* **Level, FY25:** scaled to INR 4.47/kWh, implied by IEX's reported FY26 average of INR 3.86
  being 13.7% lower ([report](https://www.kotakneo.com/news/market-news/iex-fy26-results-volume-141-bu-power-prices-fall/)).
* **Level, April to December 2025:** April, May, August, September and October are derived
  from reported 2026 levels and year-on-year changes
  ([Apr](https://scanx.trade/stock-market-news/companies/iex-power-market-update-april-26-monthly-volume-surges-16-6-yoy-to-12-341-mu-rtm-sets-new-single-day-record/39536853),
  [May](https://www.psuconnect.in/power-sector-news/iex-achieves-monthly-electricity-traded-volume-of-12983-mu-in-may-26-an-increase-of-18-6-yoy),
  [Aug](https://upstox.com/news/market-news/stocks/iex-shares-in-focus-on-reporting-highest-ever-monthly-electricity-traded-volume-at-13-938-m-us-in-august-key-details/article-199772/),
  [Sep](https://www.business-standard.com/amp/industry/news/spot-market-power-prices-more-than-doubled-in-september-on-high-demand-iex-126100600254_1.html),
  [Oct](https://www.investywise.com/indian-energy-exchange-power-market-update-october26)).
  June, July, November and December are assumed so that FY26 averages the reported 3.86.

The FY26 test year therefore has three months of fully real prices. The price-crisis stress
test uses a full year of real FY23 prices.

## Parameter references

* Public DC fast-charging tariff, about INR 15 to 25/kWh:
  [Bolt.Earth](https://bolt.earth/blog/ev-charging-station-cost-in-india),
  [Spinny](https://www.spinny.com/blog/ev-charging-costs-at-ev-charging-stations-in-india/).
  These are industry blogs, so treat them as indicative.
* State EV tariffs and demand charges: [BEE, Annexure A](https://beeindia.gov.in/sites/default/files/annexure-A.pdf).
  Surcharges and duty on top of these are assumed. Check the current tariff orders before real use.
* Storage cost context: [IEEFA and JMK on standalone BESS tariffs](https://ieefa.org/resources/viability-standalone-battery-energy-storage-tariffs-discovered-2025).
* Open-access cost context: [CEEW](https://www.ceew.in/publications/tariff-reforms-decarbonisation-corporate-clean-energy-india).
  The per-kWh adders in the model are assumed.
* INR 10/kWh exchange price cap: [CERC record of proceedings, 60/MP/2026](https://cercind.gov.in/2026/ROP/60-MP-2026_130526.pdf).

## Redistribution

IEX publishes the underlying prices and its terms of use apply to them. The copies here are
for research and demonstration. Check those terms before redistributing commercially.
