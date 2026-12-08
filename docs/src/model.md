## 5. Quantitative model

The model has five linked layers. Weather drives renewable supply and charging load (5.2 and 5.3). These become a joint net-load distribution (5.4), which the day-ahead program turns into bids, prices and transfers (5.5 and 5.6) under storage, degradation and grid limits (5.7 and 5.8). The hourly controller then executes within the same limits (5.9).

### 5.1 Notation

| Symbol | Meaning | Unit |
|---|---|---|
| *c, t, s* | cluster (5), hour (24), scenario (low, central, high net load) | |
| *D*<sup>dc</sup>, *D*<sup>sw</sup> | DC-charging and battery-swap demand at the reference tariff | MW |
| *G* | contracted solar and wind generation | MW |
| *q*, *x*<sup>out</sup>, *x*<sup>in</sup> | IEX volume and inter-cluster renewable schedule (first stage) | MW |
| *δ* | tariff change against the reference, within ±0.20 (first stage) | |
| *y*<sup>dc</sup>, *y*<sup>sw</sup> | demand served (second stage) | MW |
| *u, w* | DISCOM draw, and scheduled energy actually used | MW |
| *z*, *g*<sup>+</sup>, *g*<sup>−</sup> | pack charging, battery charge and discharge | MW |
| *e, b* | stationary and swap-pack state of charge | MWh |
| *i*<sub>k</sub>, *l*<sub>k</sub> | grid import in loss segment *k*, and its marginal loss | MW |
| *m* | energised charger capacity | MW |

### 5.2 Weather-driven renewable supply and its variance

Solar output follows irradiance and cell temperature. Wind follows a cubic power curve between cut-in (3 m/s) and rated speed (10.5 m/s).

$$G^{solar}=K^{pv}\,\min\left(1,\;1.3\,\frac{I}{1000}\,[1-0.004(T+0.03I-25)]\,(0.84)\right)$$

$$G^{wind}=K^{w}\,\min\left(1,\;\frac{v^{3}-3^{3}}{10.5^{3}-3^{3}}\right),\qquad 3\leq v\leq 25$$

Forecast variance passes through the slope of these curves. The cubic slope is why wind is the least predictable input: a 1 m/s error near 8 m/s moves output by about 17% of nameplate.

$$\sigma^{2}_{G}\approx\left(\frac{\partial G}{\partial I}\right)^{2}\sigma^{2}_{I}+\left(\frac{\partial G}{\partial v}\right)^{2}\sigma^{2}_{v}+\left(\frac{\partial G}{\partial T}\right)^{2}\sigma^{2}_{T}$$

### 5.3 Cluster-level demand and weather-driven load variance

For channel *j* (DC or swap), segment *n* (retail, ride-hailing, logistics) and cluster *c*:

$$D^{j}_{c,t}=\bar{D}^{j}_{c}\,(1+g)^{\tau}\,H_{c,t}\,\sum_{n}\omega^{j}_{c,n}\,S_{n,h(t)}\,C_{n,d(t)}\,R_{n,t}\;e^{\eta_{d}+\epsilon_{c,t}}$$

$$H_{c,t}=1+0.017\,[T_{c,t}-28]^{+}+0.008\,[15-T_{c,t}]^{+}$$

*S* is the intraday shape and *C* the weekday, holiday and festival-eve factor. *R* is the rain response, which is positive for ride-hailing and negative for retail. *η* is a shock common to all metros and *ε* is a local autocorrelated shock, so errors are correlated across clusters.

$$\mathrm{Var}(\ln D_{c,t})\approx\left(\frac{0.017}{H_{c,t}}\right)^{2}\sigma^{2}_{T}+\sigma^{2}_{rain}+\sigma^{2}_{\eta}+\sigma^{2}_{\epsilon}$$

### 5.4 From forecast quantiles to joint scenarios

Quantile models give P10, P50 and P90 for each series. Conformal calibration widens or narrows the band using the last 56 days of errors known at bid time:

$$\hat{q}^{\,cal}_{0.9}=\hat{q}_{0.9}+Q_{0.9}\{y-\hat{q}_{0.9}\}_{56\,days},\qquad\hat{\sigma}^{+}=\frac{\hat{q}^{\,cal}_{0.9}-\hat{q}_{0.5}}{1.2816}$$

The risk that matters is net load, so the scenarios move demand and renewables in opposite directions. The high scenario is high demand with low renewables. Their weights are 0.25, 0.50 and 0.25.

$$N_{c,t,s}=D^{dc}_{c,t,s}+D^{sw}_{c,t,s}-G_{c,t,s},\qquad D_{s}=\hat{D}\pm z\hat{\sigma}_{D},\quad G_{s}=\hat{G}\mp z\hat{\sigma}_{G}$$

### 5.5 Price response

Demand reacts to the price in its own hour. A share φ = 0.75 of the response moves to hours within ±4 h through kernel *K*, and the rest is lost. The relation is linear in δ, so prices and dispatch are solved in one linear program.

$$D'=D+M\delta,\qquad M=(I-\phi K)\,\mathrm{diag}(\epsilon D),\qquad \epsilon^{dc}=-0.35,\;\;\epsilon^{sw}=-0.25$$

$$0.8\,\bar{p}_{c,d-1}\leq p^{ref}_{c}(1+\delta_{c,t})\leq 1.2\,\bar{p}_{c,d-1}$$

$$\sum_{t}\hat{D}_{c,t}\,\delta_{c,t}=0.20\,|\epsilon|\sum_{t}\hat{D}_{c,t}\,|\delta_{c,t}|$$

The last equation keeps the average tariff near the reference. Without it, a ±20% band anchored on *yesterday's* average could compound upward every day.

### 5.6 Day-ahead objective (two-stage stochastic LP)

Solved at 10:00 on D-1. The first-stage decisions *q, δ, x* are common to all scenarios, and operations adapt to each scenario.

$$\min\;\sum_{c,t}f_{t}(\hat{P}_{t}+a_{c})\,q_{c,t}+c^{w}x^{out}_{c,t}+\rho\hat{D}_{c,t}|\delta_{c,t}|+\sum_{s}\pi_{s}\,\Phi_{s}$$

$$\Phi_{s}=\sum_{c,t}\left[P^{D}_{c,t}u-(r^{dc}_{c}+V)\,y^{dc}-(r^{sw}_{c}+V)\,y^{sw}+k^{b}g^{-}+k^{p}z+F\,\xi\right]_{c,t,s}+\Psi_{s}$$

*f* is the expected fill, because bids are pro-rated when IEX clears at its ₹10 cap. *a* is the open-access adder and *r* the tariff net of site revenue share. *V* is the value of lost service and *F* the penalty on shortfall ξ below a 90% service floor per channel, which stops swaps from starving DC drivers. Ψ prices any shortfall against the midnight state-of-charge target.

### 5.7 Energy balance, grid and renewable pooling

$$w_{c,t,s}\leq G_{c,t,s}-x^{out}_{c,t}+x^{in}_{c,t}+f_{t}\,q_{c,t},\qquad w+u=\sum_{k}i_{k}$$

$$\sum_{k}(1-l_{k})\,i_{k}+\eta^{d}g^{-}=\frac{y^{dc}}{\eta^{dc}}+\kappa\,m+\sum_{v}z_{v}+\sum_{v}g^{+}_{v}+L^{cool}(T)$$

$$\sum_{k}i_{k,c,t}\leq(1-0.05)\,\bar{I}_{c},\qquad u_{c,t}\leq\bar{U}_{c},\qquad\sum_{c}x^{in}_{c,t}=(1-l^{w})\sum_{c}x^{out}_{c,t}$$

Batteries in one metro cannot serve another. Clusters are linked only by scheduled renewable transfers, which pay wheeling charges and losses, and by quarterly trucking of packs.

### 5.8 Storage, swap inventory and degradation

$$e_{t}=(1-\sigma^{e})\,e_{t-1}+\eta_{1}g^{+}_{1,t}+\eta_{2}g^{+}_{2,t}-g^{-}_{t},\qquad(0.10+0.05)E\leq e_{t}\leq 0.92E$$

$$b_{t}=(1-\sigma^{b})\,b_{t-1}+\eta^{p}_{1}z_{1,t}+\eta^{p}_{2}z_{2,t}-y^{sw}_{t},\qquad 0.05B\leq b_{t}\leq 0.96B$$

$$z_{1,t}+z_{2,t}\leq 1.2\,(0.96B-b_{t-1}),\qquad z_{1,t}\leq 0.3B$$

$$y^{dc}_{t}\leq 0.95\,A\,K^{dc},\qquad m^{dc}_{t}\geq\max(0.15K^{dc},\;1.15\,y^{dc}_{t})$$

Slow charging (up to 0.3C) is more efficient and wears less (₹0.60/kWh against ₹1.10/kWh), so the optimiser uses fast charging only when a swap would otherwise be missed. Wear is a cash cost inside EBITDA. For fleet planning, state of health follows:

$$\Delta SOH=-0.0012\cdot(1.07)^{T-25}-0.20\,\frac{n^{cycles}}{6000}\quad\mathrm{(per\;month)}$$

### 5.9 Bids and the hourly controller

Each metro submits two price-quantity steps for each IEX block, with the hourly volume repeated over four 15-minute blocks:

$$B^{(1)}=q\;\;\mathrm{at\;the\;cap},\qquad B^{(2)}=\min(\hat{u},\;0.95\bar{I}-q)\;\;\mathrm{at}\;\;P^{D}-a-0.30$$

Step 2 clears only if IEX is cheaper than DISCOM. Every hour, each metro then re-solves the second stage from the current hour to midnight, using the cleared volume, the live state of charge and a nowcast of the rest of the day. Only the first hour is executed.

### 5.10 Goal metrics

$$Reliability=\frac{\sum_{d,c,j}\min(Y^{j}_{d,c},\;D^{j}_{d,c})}{\sum_{d,c,j}D^{j}_{d,c}}$$

$$Losses=\frac{E^{in}-\Delta E^{stored}-Y}{E^{in}},\qquad EBITDA_{c}=1-\frac{Energy_{c}+OM_{c}+Share_{c}+Wear_{c}+AI_{c}}{Revenue_{c}}$$

*D* here is demand at the **reference** tariff. Demand suppressed by a high price counts as not served, and induced demand earns no extra credit. Reliability against the forecast, which is the case study's wording, is reported beside it.
