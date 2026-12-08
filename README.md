# AI decision framework for EV charging and battery-swap energy allocation

A working forecast → plan → bid → operate system for a five-metro Indian operator
(1,200 MW, 600 MWh), with an hourly simulator, stress tests and Monte Carlo analysis.

| Goal | Status quo | Target | AI system | AI + 20 MW grid upgrade |
|---|--:|--:|--:|--:|
| Service reliability | 78.0% | 89.7% | **90.6%** | **94.0%** |
| Storage and conversion losses | 10.0% | 8.0% | **7.8%** | **7.8%** |
| EBITDA, weakest cluster | 5.0% | above 12% | **14.2%** | **14.2%** |
| EBITDA, portfolio | 12.0% | above 12% | **20.5%** | **21.8%** |

These come from a replay of FY26. Weather is real, IEX prices are partly real and partly
reconstructed, and demand and economics are simulated because the case supplies no data.
See `data/DATA_SOURCES.md` and section 11 of the report.

The base case has limited slack. With all inputs uncertain, the three goals hold together
in 24% of Monte Carlo runs with software alone and 47% with the grid upgrade. The size of
the reliability gain also depends on the assumed bidding rule of the status quo
(report, section 7.3).

## What to open

| File | Purpose |
|---|---|
| `submission/Case_Study_Report.pdf` | Full solution |
| `submission/Presentation.pptx`, `.pdf` | Slides, with speaker notes in the .pptx |
| `submission/Demo_Dashboard.html` | Interactive demo. Double-click; works offline |
| `outputs/sample_iex_bid_sheet.csv` | Example 96-block IEX bid file |
| `outputs/assumptions.csv` | Every parameter with its basis |

## Where each requirement is answered

| Case requirement | Report | Code |
|---|---|---|
| End-to-end strategy | 3, 10 | whole pipeline |
| AI/ML demand forecasting | 4.4 | `evgrid/forecast.py` |
| Pricing optimisation | 5.5, 5.6 | `evgrid/model.py` (`plan_day`) |
| Storage management | 5.8, 5.9 | `evgrid/model.py` (`physics`, `control_hour`) |
| Dynamic bidding | 5.9, 6.3 | `evgrid/model.py` (`bid_ladder`) |
| Weather-driven supply and load variance | 5.2 to 5.4 | `evgrid/data.py`, `evgrid/world.py` |
| Cluster demand patterns | 5.3 | `evgrid/data.py` |
| Storage, degradation and grid constraints | 5.7, 5.8 | `evgrid/model.py` (`physics`) |
| Assumptions | 4.2, Appendix A | `evgrid/config.py` |
| Simulation and scenarios | 6, 7 | `evgrid/simulate.py`, `evgrid/experiments.py` |
| Scalability | 8 | `evgrid/experiments.py` |
| Economic feasibility | 9 | `evgrid/experiments.py` |

## Run it

Python 3.12 or newer. On OneDrive, create the virtual environment outside the synced folder.

```bash
python3 -m venv ~/venvs/evgrid
source ~/venvs/evgrid/bin/activate
pip install -r requirements.txt
playwright install chromium     # only needed to build the PDFs

python run_all.py --quick       # data, forecasts, 43 tests, headline replay (about 6 min)
python run_all.py               # everything (about 75 min on 16 cores)
python run_all.py --build       # rebuild report, deck, dashboard (needs a previous full run)
```

Individual parts:

```bash
python -m evgrid.calibrate                  # fits the status quo only
python -m evgrid.tune                       # policy selection on FY25
python -m evgrid.experiments stress         # any section: ladder, robustness, montecarlo, ...
python -m pytest tests                      # needs data and forecasts built first
```

## Layout

```
evgrid/
  config.py       parameters
  data.py         five-year hourly dataset
  forecast.py     walk-forward quantile forecasts with conformal calibration
  lp.py           small sparse LP builder on HiGHS
  model.py        physics, stochastic day-ahead LP, bid ladder, hourly MPC
  world.py        replay inputs and scenario perturbations
  simulate.py     closed-loop simulator, settlement and KPIs
  calibrate.py    status-quo calibration
  tune.py         FY25 policy selection
  experiments.py  stress, Monte Carlo, robustness, scalability, economics
  figures.py, facts.py, report.py, deck.py, deck_pdf.py, dashboard.py
tests/            invariants and look-ahead tests
data/             raw inputs, processed panel, provenance
outputs/          every result as CSV or JSON
```
