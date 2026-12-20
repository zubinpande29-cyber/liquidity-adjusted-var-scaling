# Liquidity-Adjusted VaR and Square-Root-of-Time Scaling Test

A reproducible Python study (`lvar_scaling.py`) that tests whether the Basel-style shortcut "10-day VaR = sqrt(10) x 1-day VaR" holds, then adds a liquidity charge. Assets: SPY (very liquid), IWM (liquid small-cap), XBI (biotech ETF; chosen as the less liquid, higher-volatility, wider-spread name; average dollar volume about $0.4bn/day vs $24bn for SPY). Data: yfinance daily adjusted OHLCV, 2007-01-03 to 2026-08-31 (4,946 days, ~19.6 years; started in 2007 so the 2008-09 stress window is inside the sample). Raw data in `raw_prices.csv`; outputs in `var_scaling_gap.csv`, `diagnostics.csv`, `liquidity_addon.csv`, `liquidation_horizon.csv`, `chart_scaling_error_and_spread.png`.

Method: 99% historical VaR from empirical 1st percentile of log returns. 10-day VaR computed (a) as sqrt(10) x 1-day VaR and (b) directly from OVERLAPPING 10-day returns (window slides one day, so ~4,936 heavily overlapping observations; point estimate is fine but observations are not independent, so the tail estimate is noisier than the count suggests). Gap = sqrt-scaled VaR / direct VaR - 1 (positive = sqrt-time overstates risk).

## How to run
Python 3 with: matplotlib, numpy, scipy.
```
pip install matplotlib numpy scipy
python3 lvar_scaling.py
```
Run from this folder. Cached data files are included, so no network is needed unless noted.

## Results (from the included run)
**Sqrt-time gap (99% 10-day VaR, sqrt-scaled vs direct):**
| Asset | Full sample | GFC 2008-09..2009-06 | COVID 2020-02..06 | Calm 2017 |
|---|---|---|---|---|
| SPY | +4.4% | +2.9% | +23.3% | +168.8% |
| IWM | -4.4% | -4.1% | -1.9% | +49.2% |
| XBI | -2.9% | -12.3% | +4.6% | +115.8% |

- Over the full sample sqrt-time scaling is within about 5% of direct 10-day VaR for all three assets. It is not a catastrophic understatement on average.
- Results by window are inconsistent in sign: it understated risk for IWM/XBI in the GFC (-4% / -12%) but overstated SPY in COVID (+23%). The single-window gaps rest on 104-251 daily observations, so the 1% tail is set by 1-3 data points; treat window numbers as illustrative, not precise.
- The 2017 "gap" (+49% to +169%) is mostly a drift/small-sample effect: SPY rose steadily, so 10-day losses were rare. Removing the window mean from 10-day returns shrinks the SPY 2017 gap from +169% to +80% (still large, and a sign that the sample tail is very thin in calm markets). Sqrt scaling is conservative in calm periods.
- Diagnostics: daily lag-1 autocorrelation is negative (SPY -0.103, IWM -0.076, XBI -0.033; SPY -0.345 in the COVID window). Lo-MacKinlay variance ratio VR(10) = 0.764 (SPY), 0.852 (IWM), 0.906 (XBI), all below 1 (mean reversion means 10-day variance is less than 10x daily); heteroskedasticity-robust z = -2.01, -1.56, -1.45, so only SPY is significant at 5%. Autocorrelation of squared returns (volatility clustering) is 0.272 / 0.289 / 0.184, showing strong clustering, which makes the unconditional-VaR scaling assumption of i.i.d. returns wrong in both directions depending on the regime.

**Liquidity add-on (LVaR = VaR + 0.5 x $5M x spread), Corwin-Schultz spread:**
| Asset | Avg spread (bps) | 95th pct 20d-avg spread (bps) | Add-on at avg (% of 10d VaR) | Add-on at 95th pct (% of 10d VaR) |
|---|---|---|---|---|
| SPY | 26.1 | 61.2 | 1.13% ($6,524) | 2.65% ($15,297) |

(Full results in [NOTES.md](NOTES.md).)

Full details: [NOTES.md](NOTES.md).

## Limitations

