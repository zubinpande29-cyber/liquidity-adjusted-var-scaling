"""Liquidity-adjusted VaR and sqrt-of-time scaling test (SPY, IWM, XBI).
Run: python3 lvar_scaling.py   (writes CSV/PNG/results.txt next to this file)
"""
import os, time, math
import numpy as np, pandas as pd, yfinance as yf
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy import stats

HERE = os.path.dirname(os.path.abspath(__file__))
TICKERS = ["SPY", "IWM", "XBI"]          # XBI = less liquid, high-vol biotech ETF
START, END = "2007-01-01", "2026-09-01"  # starts pre-2008 so the GFC window is inside the sample
CONF, H, POS, PART = 0.99, 10, 5_000_000, 0.20
WINDOWS = {"GFC 2008-09..2009-06": ("2008-09-01", "2009-06-30"),
           "COVID 2020-02..2020-06": ("2020-02-01", "2020-06-30"),
           "Calm 2017": ("2017-01-01", "2017-12-31"),
           "Full sample": (START, END)}
out = []
def say(s=""):
    print(s); out.append(s)

# ---------- 1. data ----------
raw_path = os.path.join(HERE, "raw_prices.csv")
def download():
    for attempt in range(2):
        df = yf.download(TICKERS, start=START, end=END, auto_adjust=True, progress=False)
        if not df.empty: return df
        time.sleep(3)
    raise SystemExit("yfinance download failed twice; no data fabricated")
if os.path.exists(raw_path):
    px = pd.read_csv(raw_path, header=[0, 1], index_col=0, parse_dates=True)
else:
    px = download(); px.to_csv(raw_path)
say(f"Data: {px.index[0].date()} to {px.index[-1].date()}, {len(px)} trading days")

# ---------- helpers ----------
def var_hist(x, q=CONF): return -np.quantile(x.dropna(), 1 - q)   # loss as positive fraction

def corwin_schultz(hi, lo):
    """Corwin-Schultz (2012) two-day high-low FULL spread estimate, floored at 0."""
    k = 3 - 2 * math.sqrt(2)
    hl = np.log(hi / lo) ** 2
    beta = hl + hl.shift(1)
    gamma = np.log(pd.concat([hi, hi.shift(1)], axis=1).max(axis=1) /
                   pd.concat([lo, lo.shift(1)], axis=1).min(axis=1)) ** 2
    alpha = (np.sqrt(2 * beta) - np.sqrt(beta)) / k - np.sqrt(gamma / k)
    s = 2 * (np.exp(alpha) - 1) / (1 + np.exp(alpha))
    return s.clip(lower=0)

def variance_ratio(r, q=H):
    """Lo-MacKinlay VR(q) with overlapping sums and heteroskedasticity-robust z."""
    r = r.dropna().values; n = len(r); mu = r.mean()
    s1 = ((r - mu) ** 2).sum() / (n - 1)
    rq = pd.Series(r).rolling(q).sum().dropna().values
    sq = ((rq - q * mu) ** 2).sum() / (q * (n - q + 1) * (1 - q / n))
    vr = sq / s1
    d = (r - mu) ** 2
    theta = 0.0
    for j in range(1, q):
        dj = (d[j:] * d[:-j]).sum() / (d.sum() ** 2)
        theta += (2 * (q - j) / q) ** 2 * n * dj
    return vr, (vr - 1) / math.sqrt(theta / n)   # theta is asymptotic variance of sqrt(n)(VR-1)

rows, spr_rows, liq_rows, diag_rows, series = [], [], [], [], {}
for t in TICKERS:
    d = px.xs(t, axis=1, level=1).dropna()
    r1 = np.log(d["Close"]).diff().dropna()                 # daily log returns
    r10 = np.log(d["Close"]).diff(H).dropna()               # OVERLAPPING 10-day returns (step 1 day)
    cs = corwin_schultz(d["High"], d["Low"]).dropna()       # full spread, fraction of price
    cs_s = cs.rolling(20).mean()                            # 20-day smoothing tames estimator noise
    dv = (d["Close"] * d["Volume"])                         # dollar volume (adjusted price proxy)
    series[t] = (r1, r10, cs_s)

    # 2. sqrt-time scaling gap per window (10-day returns assigned by end date)
    for w, (a, b) in WINDOWS.items():
        v1 = var_hist(r1[a:b]); v10 = var_hist(r10[a:b]); sq = v1 * math.sqrt(H)
        # demeaned check: strip window drift (10*mean daily) from 10d returns to isolate drift effect
        v10dm = var_hist(r10[a:b] - H * r1[a:b].mean())
        rows.append(dict(ticker=t, window=w, n1=len(r1[a:b]), var1d=v1, var10_sqrt=sq,
                         var10_direct=v10, gap_pct=100 * (sq / v10 - 1),
                         var10_direct_demeaned=v10dm, gap_demeaned_pct=100 * (sq / v10dm - 1)))
    # diagnostics
    vr, z = variance_ratio(r1)
    calm_vr, calm_z = variance_ratio(r1["2017":"2017"])
    diag_rows.append(dict(ticker=t, ac1_full=r1.autocorr(1), ac1_sq_full=(r1**2).autocorr(1),
                          VR10_full=vr, VR10_z=z, VR10_2017=calm_vr, VR10_2017_z=calm_z,
                          ac1_gfc=r1["2008-09":"2009-06"].autocorr(1),
                          ac1_covid=r1["2020-02":"2020-06"].autocorr(1)))
    # 3. liquidity add-on: LVaR = VaR + 0.5 * pos * spread
    stress_S = cs_s.quantile(0.95); avg_S = cs.mean()
    for w, (a, b) in WINDOWS.items():
        if w == "Full sample": continue   # covered by average/95th-pct rows below
        v10 = var_hist(r10[a:b]) * POS; v10s = var_hist(r1[a:b]) * math.sqrt(H) * POS
        S_w = cs[a:b].mean()
        spr_rows.append(dict(ticker=t, window=w, mean_full_spread_bps=1e4 * S_w,
                             addon_usd=0.5 * POS * S_w, addon_pct_of_sqrtVaR10=100 * 0.5 * POS * S_w / v10s))
    v10s_full = var_hist(r1) * math.sqrt(H) * POS
    spr_rows.append(dict(ticker=t, window="Full: average spread", mean_full_spread_bps=1e4 * avg_S,
                         addon_usd=0.5 * POS * avg_S, addon_pct_of_sqrtVaR10=100 * 0.5 * POS * avg_S / v10s_full))
    spr_rows.append(dict(ticker=t, window="Full: 95th pct (stress) spread", mean_full_spread_bps=1e4 * stress_S,
                         addon_usd=0.5 * POS * stress_S, addon_pct_of_sqrtVaR10=100 * 0.5 * POS * stress_S / v10s_full))
    # 4. liquidation horizon: days = position / (participation * ADV$)
    adv_recent = dv.iloc[-60:].mean(); adv_full = dv.mean()
    adv_stress = dv["2020-02":"2020-06"].mean()
    v1 = var_hist(r1)
    for label, adv in [("ADV recent 60d", adv_recent), ("ADV full sample", adv_full), ("ADV COVID window", adv_stress)]:
        for pname, pos in [("$5M position", POS), ("position = 100% of ADV", adv), ("position = 20% of ADV", 0.2 * adv)]:  # 20% ADV => 1 day at 20% participation by construction
            days = max(1, math.ceil(pos / (PART * adv)))
            liq_rows.append(dict(ticker=t, adv_basis=label, adv_usd_m=adv / 1e6, position=pname,
                                 position_usd_m=pos / 1e6, days_to_liquidate=days,
                                 var_1d_pct=100 * v1, horizon_var_pct=100 * v1 * math.sqrt(days),
                                 horizon_var_usd_m=pos * v1 * math.sqrt(days) / 1e6))

pd.set_option("display.width", 250, "display.max_columns", 30, "display.float_format", lambda x: f"{x:,.3f}")
tabs = {"var_scaling_gap": pd.DataFrame(rows), "diagnostics": pd.DataFrame(diag_rows),
        "liquidity_addon": pd.DataFrame(spr_rows), "liquidation_horizon": pd.DataFrame(liq_rows)}
for k, df in tabs.items():
    df.to_csv(os.path.join(HERE, f"{k}.csv"), index=False)
    say(f"\n== {k} =="); say(df.to_string(index=False))

# ---------- 5. chart ----------
fig, ax = plt.subplots(2, 1, figsize=(10, 7), sharex=True)
col = {"SPY": "#1f77b4", "IWM": "#ff7f0e", "XBI": "#2ca02c"}
for t in TICKERS:
    r1, r10, cs_s = series[t]
    v1 = r1.rolling(750).apply(lambda x: -np.quantile(x, 0.01), raw=True)   # 3-year rolling windows
    v10 = r10.rolling(750).apply(lambda x: -np.quantile(x, 0.01), raw=True)
    ax[0].plot((100 * (v1 * math.sqrt(H) / v10 - 1)).dropna(), color=col[t], lw=1.2, label=t)
    ax[1].plot(1e4 * cs_s / 2, color=col[t], lw=1, label=t)
for a in ax:
    for (s, e) in [WINDOWS["GFC 2008-09..2009-06"], WINDOWS["COVID 2020-02..2020-06"]]:
        a.axvspan(pd.Timestamp(s), pd.Timestamp(e), color="grey", alpha=0.2)
ax[0].axhline(0, color="k", lw=0.8)
ax[0].set_ylabel("sqrt(10) VaR vs direct 10d VaR (%)"); ax[0].legend(loc="upper right")
ax[0].set_title("Sqrt-time scaling error (3-yr rolling, 99% VaR) and Corwin-Schultz half-spread; grey = stress windows")
ax[1].set_ylabel("20d avg half-spread (bps)"); ax[1].set_yscale("log")
plt.tight_layout(); plt.savefig(os.path.join(HERE, "chart_scaling_error_and_spread.png"), dpi=150)
open(os.path.join(HERE, "results.txt"), "w").write("\n".join(out))
