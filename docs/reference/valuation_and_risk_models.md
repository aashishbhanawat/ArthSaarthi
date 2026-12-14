# Valuation, Forensics & Risk-Return Models Reference

**Applies to:** ArthSaarthi Asset Detail Workbench (`/assets/:assetId`)  
**Source Services:**
- `backend/app/services/valuation_service.py`
- `backend/app/services/forensics_service.py`
- `backend/app/services/risk_service.py`
- `backend/app/services/providers/shareholding_provider.py`

This document describes every quantitative valuation, accounting forensics, risk-return, and governance model currently implemented in ArthSaarthi, including exact formulas, parameters, sector applicability, and interpretation thresholds.

---

## 1. Sector Playbook Detection & Style Classification

### 1.1. Sector Playbook (`detect_sector_playbook`)
ArthSaarthi automatically selects a valuation and forensics playbook from the asset's `sector`, `industry`, and latest balance sheet:

| Playbook | Detection Rule | Primary Valuation Models | Disabled / Hidden |
| :--- | :--- | :--- | :--- |
| `INSURANCE` | `"insurance"` in sector/industry | Residual Income ($\omega=0.7$), DDM, Graham, Peter Lynch, Earnings Multiple | 2-Stage FCFF DCF, SSGR DCF, EV/EBITDA, Dhandho, EV/Sales, Altman Z, Beneish M |
| `BANK_NBFC` | `"bank"`, `"nbfc"`, `"credit"`, `"financial"` in sector/industry, or `"deposits"` on balance sheet | Residual Income ($\omega=0.7$), DDM, Graham, Peter Lynch, Earnings Multiple | 2-Stage FCFF DCF, SSGR DCF, EV/EBITDA, Dhandho, EV/Sales, Altman Z, Beneish M |
| `IT_TECH` | `"technology"`, `"software"`, `"it services"`, `"saas"` | 2-Stage DCF, SSGR DCF, Graham, Dhandho, Peter Lynch, EV/EBITDA, EV/Sales (Rule of 40), Reverse DCF, Monte Carlo | Inventory Days |
| `CONSUMER_PHARMA` | `"consumer"`, `"fmcg"`, `"healthcare"`, `"pharma"`, `"retail"` | 2-Stage DCF, SSGR DCF, Graham, Dhandho, Peter Lynch, EV/EBITDA, EV/Sales, Reverse DCF, Monte Carlo | — |
| `HOLDING_CONGLOMERATE` | `"holding"` in sector/industry, or `investments / total_assets > 0.40` | **SOTP (Core EV + Discounted Investments)**, plus standard models | — |
| `MANUFACTURING_CYCLICAL` | Default fallback for all other non-financial companies | EV/EBITDA, 2-Stage DCF, SSGR DCF, Dhandho, DDM (when yield $\ge 1\%$), Graham, Peter Lynch | — |

### 1.2. Investment Style Classification (`VALUE` / `GROWTH` / `BLEND`)
- **`GROWTH`**: Expected growth $\ge 14\%$ OR `P/E >= 28` OR `P/B >= 4.5`, with `Dividend Yield < 1.5%`.
- **`BLEND` (GARP)**: High growth/multiples paired with `Dividend Yield >= 1.5%`, or balanced characteristics between Growth and Value.
- **`VALUE`**: `P/E <= 16` OR `P/B <= 2.0` OR `Dividend Yield >= 2.0%`.

---

## 2. Intrinsic Valuation Models (`valuation_service.py`)

### 2.1. CAPM WACC Builder (`_build_capm_wacc`)
Computes the discount rate ($r$) used by DCF, Residual Income, and ROIC spread:
- **Risk-Free Rate ($R_f$)**: `7.0%` (`INR`) / `4.2%` (`USD`).
- **Equity Risk Premium ($\text{ERP}$)**: `6.0%` (`INR`) / `4.8%` (`USD`).
- **Blume-Adjusted Beta ($\beta_{\text{adj}}$)**: Raw $\beta$ clamped to $[0.3, 2.5]$, adjusted via:
  $$\beta_{\text{adj}} = \frac{2}{3}\beta_{\text{raw}} + \frac{1}{3}$$
- **Cost of Equity ($K_e$)**:
  $$K_e = R_f + \beta_{\text{adj}} \times \text{ERP}$$
- **After-Tax Cost of Debt ($K_d$)**: Pre-tax cost $= \frac{\text{Interest}}{\text{Total Debt}}$ (clamped to $[4.0\%, 15.0\%]$, defaulting to `8.5%` if debt/interest is missing), multiplied by $(1 - \text{Effective Tax Rate})$ where Effective Tax Rate $= \min(0.35, \max(0.0, \text{Tax} / \text{PBT}))$ (default `0.25`).
- **Weighted Average Cost of Capital ($\text{WACC}$)**:
  $$\text{WACC} = K_e \cdot (1 - w_d) + K_d \cdot w_d, \quad w_d = \frac{\text{Total Debt}}{\text{Market Cap} + \text{Total Debt}}$$
  Clamped to $[7.0\%, 20.0\%]$.

### 2.2. Default Multiples & Growth Assumptions
- **Default Growth ($g$)**: Historical Revenue CAGR across available annual P&L periods, clamped to $[5.0\%, 20.0\%]$ (defaults to `10.0%`).
- **Terminal Growth ($t_g$)**: `4.5%` (`INR`) / `3.0%` (`USD`), capped below WACC ($\le r - 2.0\%$).
- **Target P/E**: Uses **Historical Median P/E** (`median(historical_price / eps)` across annual periods where $3.0 \le \text{P/E} \le 80.0$ and at least 2 valid years exist); otherwise falls back to Playbook default (`25x` Consumer/Pharma, `22x` IT/Tech, `20x` Insurance, `15x` Bank/NBFC & HoldCo, `18x` Manufacturing).

### 2.3. Core Valuation Models

| Model | Formula & Mechanics | Applicability |
| :--- | :--- | :--- |
| **2-Stage DCF (10Y FCFF)** | Projects Free Cash Flow over 10 years: Years 1–5 grow at $g$, Years 6–10 linearly fade from $g$ to $t_g$. Terminal Value $\text{TV} = \frac{\text{FCF}_{10}(1 + t_g)}{r - t_g}$. Fair Value $= \frac{\sum \text{PV}(\text{FCF}_t) + \text{PV}(\text{TV}) - \text{Net Debt}}{\text{Shares}}$. | Non-financials with $\text{FCF} > 0$. |
| **SSGR Intrinsic Value** | Runs the same 10-year 2-Stage FCFF DCF using the company's **Self-Sustainable Growth Rate** (`compute_ssgr_and_sales_cagr`, clamped to $[3\%, 25\%]$) instead of top-line Revenue CAGR. Shows what the business is worth if funded purely by internal accruals. | Non-financials with $\text{FCF} > 0$ and $\text{SSGR} > 0$. |
| **Residual Income (ROE $\omega=0.7$)** | Starts with Book Value Per Share ($\text{BVPS}$) and adds the 10-year present value of excess returns $\text{RI}_1 = \text{BVPS} \cdot (\text{ROE} - r)$, decaying by persistence factor $\omega = 0.70$ per year plus continuing terminal value $\frac{\text{RI}_1 \cdot \omega^{10}}{(r + 1 - \omega)(1 + r)^{10}}$. | `BANK_NBFC` and `INSURANCE`. |
| **Graham Number** | $\sqrt{22.5 \times \text{EPS} \times \text{BVPS}}$ | All stocks with $\text{EPS} > 0, \text{BVPS} > 0$. |
| **Graham Growth** | $\text{EPS} \times (8.5 + 2 \cdot g_{\text{cap}}) \times \frac{4.4}{Y_{\text{AAA}}}$, where $g_{\text{cap}} = \min(15.0, \max(0.0, g))$ and $Y_{\text{AAA}}$ is `7.5%` (`INR`) or `5.0%` (`USD`). | All stocks with $\text{EPS} > 0$. |
| **Dhandho Owner Earnings** | Owner Earnings $= \text{CFO} - |\text{CapEx}|$ (fallback: $\text{PAT} + 0.5 \times \text{Depreciation}$). Capitalized at $\frac{\text{OE} \cdot (1 + \min(g, 8\%))}{\max(3\%, r - t_g)} - \text{Net Debt}$ divided by shares. | Non-financials. |
| **3 P/E Principles & Investable Buy Price** | **Base PE** $= \frac{100}{\text{G-Sec Yield}}$ (`7.0%` INR / `4.2%` USD). **Conservative EPS** $= \min(\text{Latest Annual EPS}, \text{3Y Avg EPS})$. **SSGR Moat PE** $= \frac{\max(0, \text{SSGR} - \text{Sales Growth})}{10}$, **FCF Moat PE** $= \frac{\text{FCF/PAT}\%}{10}$. If gates pass ($\text{SSGR Cushion} > 0$ and $\text{EY} > \text{G-Sec}$), **Max Inv. PE** $= \text{Base PE} + \text{SSGR Moat} + \text{FCF Moat}$; otherwise `30%` discount ($\text{Base PE} \times 0.70$). **Max Buy Price (★)** $= \text{Max Inv. PE} \times \text{Conservative EPS}$. Also reports **Current Market PE** ($\frac{\text{CMP}}{\text{Cons. EPS}}$), **Earnings Yield** ($\frac{1}{\text{Mkt. PE}} \times 100$), and **EY vs G-Sec Gate** (`PASS` / `FAIL`). | All stocks with $\text{Conservative EPS} > 0$. |
| **DDM (Gordon Growth)** | $\frac{\text{DPS} \cdot (1 + g_{\text{div}})}{K_e - g_{\text{div}}}$, where $g_{\text{div}} = \min(\max(2\%, 0.5g), 6\%, \max(1\%, K_e - 2\%))$. | Dividend Yield $\ge 1.0\%$ or `BANK_NBFC` / `INSURANCE`. |
| **Peter Lynch Fair Value** | $\text{EPS} \times \text{clamp}(g + \text{Dividend Yield \%}, 8.0, 30.0)$. | All stocks with $\text{EPS} > 0$. |
| **Earnings Multiple (Target P/E)** | $\text{EPS} \times \text{Target P/E}$ (historical median or playbook multiple). | All stocks with $\text{EPS} > 0$. |
| **EV / EBITDA** | $\frac{(\text{EBITDA} \times \text{Target EV/EBITDA}) - \text{Net Debt}}{\text{Shares}}$. | Non-financials with $\text{EBITDA} > 0$. |
| **EV / Sales (Rule of 40)** | $\text{Rule of 40} = g + \text{EBITDA Margin \%}$. Target $\text{EV/Sales} = \text{clamp}(\frac{\text{Rule of 40}}{10}, 1.2, 10.0)$. Fair Value $= \frac{(\text{Revenue} \times \text{Target EV/Sales}) - \text{Net Debt}}{\text{Shares}}$. | Non-financials with $\text{Revenue} > 0$. |
| **SOTP (HoldCo Discount)** | $\frac{\text{Core EV} + \text{Investments} \times (1 - d_{\text{hold}}) - \text{Net Debt}}{\text{Shares}}$, default $d_{\text{hold}} = 40\%$. | `HOLDING_CONGLOMERATE`. |

### 2.4. Composite Fair Value, Reverse DCF, Monte Carlo & Sensitivity
- **Composite Fair Value & Verdict**: Arithmetic mean of all applicable model intrinsic values. Verdict is `UNDERVALUED` ($\ge +15\%$ upside), `OVERVALUED` ($\le -15\%$ upside), or `FAIRLY_VALUED` (between $-15\%$ and $+15\%$).
- **Reverse DCF (`_solve_reverse_dcf_cagr`)**: Uses 30-step binary search to find the market-implied 5-year **EPS CAGR** ($\text{EPS}(1+g)^5 \cdot \text{Target P/E} / (1+r)^5 = P_0$) and **FCFF CAGR** (`_dcf_fair_value(...) = P_0`) baked into the current stock price, compared against historical EPS CAGR (`CONSERVATIVE` vs. `PRICING_IN_ACCELERATION`).
- **Monte Carlo Simulation (`_run_monte_carlo`)**: Runs **2,000** vectorized 10-year 2-stage DCF simulations (`seed=42`) sampling $g \sim \text{Triangular}(\max(0, g-5), g, \min(30, g+5))$ and $r \sim \text{Normal}(r, 1.2\%)$ clamped to $[t_g + 1.5\%, 25\%]$. Outputs `P10`, `P25`, `P50` (Median), `P75`, `P90`, and `prob_undervalued_pct` (% of simulations exceeding current price).
- **2D Sensitivity Matrix**: $3 \times 3$ grid varying $\text{WACC} \in \{r - 1.5\%, r, r + 1.5\%\}$ against $\text{Terminal Growth} \in \{t_g - 0.5\%, t_g, t_g + 0.5\%\}$.

---

## 3. Quant Forensics & Efficiency Ratios (`forensics_service.py`)

### 3.1. Accounting Forensics & Quality Scores
1. **Piotroski F-Score (0–9)**: 9 binary signals across Profitability (`ROA > 0`, `CFO > 0`, `ΔROA > 0`, `CFO > PAT`), Leverage/Liquidity (`ΔLeverage <= 0`, `ΔCurrent Ratio > 0` [neutral pass if current breakdown absent], `No Dilution <= 1%`), and Operating Efficiency (`ΔGross/Operating Margin > 0`, `ΔAsset Turnover > 0`).
   - `PASS`: $\ge 7$ | `WATCH`: $4\text{–}6$ | `FAIL`: $< 4$.
2. **ROIC vs. WACC Spread**: $\text{ROIC} = \frac{\text{EBIT} \times 0.75}{\text{Equity} + \text{Debt} - \text{Cash}}$. Spread $= \text{ROIC} - \text{WACC}$. (`PASS` if $> 0$).
3. **Sloan Accruals Ratio (STA)**: $\frac{\text{PAT} - \text{CFO}}{\text{Total Assets}}$. (`PASS` if $\le 0.05$, confirming cash-backed earnings).
4. **Altman Z-Score** (Non-financials): $1.2 X_1 + 1.4 X_2 + 3.3 X_3 + 0.6 X_4 + 1.0 X_5$, where $X_1 = \frac{\text{WC}}{\text{TA}}$, $X_2 = \frac{\text{Reserves}}{\text{TA}}$, $X_3 = \frac{\text{EBIT}}{\text{TA}}$, $X_4 = \frac{\text{Market Cap}}{\text{Total Liabilities}}$, $X_5 = \frac{\text{Revenue}}{\text{TA}}$.
   - `PASS`: $\ge 3.0$ | `WATCH`: $1.8\text{–}3.0$ | `FAIL`: $< 1.8$.
5. **Beneish M-Score** (Non-financials, 5-variable): $-4.84 + 0.92\,\text{DSRI} + 0.528\,\text{GMI} + 0.892\,\text{SGI} + 4.679\,\text{TATA}$.
   - `PASS`: $< -1.78$ (low earnings manipulation risk) | `FAIL`: $\ge -1.78$.
6. **Dr. Vijay Malik Self-Sustainable Growth Rate (SSGR)**:
   Computed per year over up to the **last 7 annual periods** (using available years if $< 7$) and aggregated using the **median** to eliminate one-off capex/margin spikes:
   $$\text{SSGR} = \left(\text{NFAT} \times \text{NPM} \times (1 - \text{DPR}) - \text{Depreciation Rate}\right) \times 100$$
   where $\text{NFAT} = \frac{\text{Revenue}}{\text{Avg Net Fixed Assets}}$, $\text{NPM} = \frac{\text{PAT}}{\text{Revenue}}$, $\text{DPR} = \text{clamp}(\frac{\text{Dividend}}{\text{PAT}}, 0, 1)$, and $\text{Depreciation Rate} = \frac{\text{Depreciation}}{\text{Avg Net Fixed Assets}}$.
   - **Growth Sustainability Check**: Compared directly against matching-window **Sales CAGR**. `PASS` if $\text{SSGR} \ge \text{Sales CAGR}$ (self-funded growth); `WATCH` if Sales CAGR exceeds SSGR (growth relies on external debt or equity dilution).
7. **Incremental ROIC (ROIIC)**: $\frac{(\text{EBIT}_{\text{end}} - \text{EBIT}_{\text{start}}) \times 0.75}{\text{IC}_{\text{end}} - \text{IC}_{\text{start}}}$, where Invested Capital $\text{IC} = \text{Equity} + \text{Debt}$. (`PASS` if $\ge 12\%$).
8. **Wealth Creation Ratio**: $\frac{\Delta \text{Market Cap}}{\sum \max(0, \text{PAT} - \text{Dividend})}$. (`PASS` if $\ge 1.0\text{x}$).

### 3.2. Efficiency, Financial Ratios & Sector KPIs
- **Receivable Days**: $\frac{\text{Receivables}}{\text{Revenue}} \times 365$ (`PASS` $\le 60\text{d}$, `WATCH` $\le 120\text{d}$, `FAIL` $> 120\text{d}$).
- **Inventory Days** (excluded for Financials & `IT_TECH`): $\frac{\text{Inventory}}{\text{Revenue}} \times 365$ (`PASS` $\le 90\text{d}$, `WATCH` $\le 150\text{d}$, `FAIL` $> 150\text{d}$).
- **Working Capital Days**: $\text{Receivable Days} + \text{Inventory Days}$ (`PASS` $\le 120\text{d}$, `WATCH` $\le 200\text{d}$, `FAIL` $> 200\text{d}$).
- **FCF / PAT**: $\frac{\text{FCF}}{\text{PAT}} \times 100$ (`PASS` $\ge 70\%$, `WATCH` $\ge 30\%$, `FAIL` $< 30\%$).
- **CapEx / CFO**: $\frac{|\text{CapEx}|}{\text{CFO}} \times 100$ (`PASS` $\le 60\%$, `WATCH` $\le 100\%$, `FAIL` $> 100\%$).
- **Debt / Equity**: $\frac{\text{Total Debt}}{\text{Equity}}$ (`PASS` $\le 0.5\text{x}$, `WATCH` $\le 1.0\text{x}$, `FAIL` $> 1.0\text{x}$).
- **Interest Coverage**: $\frac{\text{EBIT}}{\text{Interest}}$ (`PASS` $\ge 4.0\text{x}$, `WATCH` $\ge 2.0\text{x}$, `FAIL` $< 2.0\text{x}$).
- **ROE %**: $\frac{\text{PAT}}{\text{Equity}} \times 100$ (`PASS` $\ge 15\%$, `WATCH` $\ge 10\%$, `FAIL` $< 10\%$).
- **Tax Rate %**: $\frac{\text{Tax}}{\text{PBT}} \times 100$ (`PASS` if $15\%\text{–}30\%$, else `WATCH`).
- **Dividend Payout %**: $\frac{\text{Dividend}}{\text{PAT}} \times 100$ (`PASS` if $\le 70\%$, else `WATCH`).
- **Peter Lynch Ratio**: $\frac{\text{Revenue CAGR \%} + \text{Dividend Yield \%}}{\text{P/E}}$ (`PASS` $\ge 1.5\text{x}$, `WATCH` $\ge 1.0\text{x}$, `FAIL` $< 1.0\text{x}$).
- **Sector KPIs**: `Gross NPA %` & `Financial Leverage` (`BANK_NBFC`), `Investments / Equity (Float)` (`INSURANCE`), `Employee Cost %` (`IT_TECH`).
- **10Y Historical Valuation Bands**: Min / Median / Max / Current `P/E` and `P/B` across up to 10 annual periods.

---

## 4. Risk, Volatility & Factor Return Models (`risk_service.py`)

Computed from 1-year trailing daily closes (up to `252` trading days; `504` days for 24M Baker-Haugen volatility) and benchmarked against **Nifty 50 (`^NSEI`)** + **India VIX (`^INDIAVIX`)** for `INR` or **S&P 500 (`^GSPC`)** + **CBOE VIX (`^VIX`)** for `USD`.

### 4.1. Volatility, Tail Risk & Risk-Adjusted Ratios
- **Annualized Volatility ($\sigma_{\text{ann}}$)**: $\text{std}(r_{\text{daily}}) \times \sqrt{252}$.
- **1D VaR (95%)**: $|\min(0, \text{Percentile}_5(r_{\text{daily}}))|$ — worst expected daily loss on 95% of trading days.
- **1D CVaR / Expected Shortfall (95%)**: Mean loss across the worst 5% tail days ($r_{\text{daily}} \le \text{Percentile}_5$).
- **1Y Max Drawdown**: $\min_t \left(\frac{P_t}{\max_{s \le t} P_s} - 1\right)$.
- **Sharpe Ratio**: $\frac{R_{\text{ann}} - R_f}{\sigma_{\text{ann}}}$ ($R_f = 6.75\%$ `INR` / $4.25\%$ `USD`).
- **Sortino Ratio**: $\frac{R_{\text{ann}} - R_f}{\sigma_{\text{downside}}}$ (penalizes only negative daily return volatility).
- **Calmar Ratio**: $\frac{R_{\text{1Y}}}{|\text{Max Drawdown}_{\text{1Y}}|}$.

### 4.2. Systematic vs. Idiosyncratic Risk Decomposition
Aligned by common trading dates against the 1Y benchmark (`^NSEI` / `^GSPC`):
- **Market Risk ($R^2$)**: $\rho(r_{\text{stock}}, r_{\text{bench}})^2 \times 100$ — % of stock variance explained by broad market moves.
- **Specific / Idiosyncratic Risk**: $\sigma_{\text{ann}} \times \sqrt{1 - R^2}$ — company-specific risk that can be diversified away.
- **Tracking Error**: $\text{std}(r_{\text{stock}} - r_{\text{bench}}) \times \sqrt{252}$.
- **Up Capture / Down Capture Ratio**: $\frac{\overline{r}_{\text{stock}}}{\overline{r}_{\text{bench}}} \times 100$ conditioned on benchmark up-days ($r_{\text{bench}} > 0$) and down-days ($r_{\text{bench}} < 0$). Ideal profile: Up Capture $> 100\%$, Down Capture $< 100\%$.
- **Tail Skewness**: Third standardized moment $\frac{1}{N}\sum \left(\frac{r_t - \bar{r}}{\sigma}\right)^3$ (negative skewness indicates fatter left-tail crash risk).

### 4.3. Multi-Factor Expected Return Models
1. **Fama-French 3-Factor (`FF3`)**:
   $$E[R] = R_f + \beta_{\text{adj}}\cdot\text{ERP} + b_{\text{SMB}}\cdot\text{SMB} + b_{\text{HML}}\cdot\text{HML}$$
   - Size loading $b_{\text{SMB}}$: Small Cap (`+0.70`), Mid Cap (`+0.30`), Large Cap (`-0.15`).
   - Value loading $b_{\text{HML}}$ from P/B: Value (`P/B <= 2.0` $\rightarrow +0.60$), Blend (`+0.10`), Growth (`P/B > 4.5` $\rightarrow -0.40$).
2. **Fama-French 5-Factor + Carhart Momentum (`FF5 + WML`)**:
   $$E[R] = R_f + \beta_{\text{adj}}\cdot\text{ERP} + b_{\text{SMB}}\cdot\text{SMB} + b_{\text{HML}}\cdot\text{HML} + b_{\text{RMW}}\cdot\text{RMW} + b_{\text{CMA}}\cdot\text{CMA} + b_{\text{WML}}\cdot\text{WML}$$
   - **Profitability (`RMW`)**: Robust (`ROE >= 15%` $\rightarrow +0.50$), Weak (`ROE < 8%` $\rightarrow -0.40$).
   - **Investment (`CMA`)**: Conservative (`Asset Growth <= 12%` $\rightarrow +0.40$), Aggressive (`Asset Growth >= 25%` $\rightarrow -0.35$).
   - **Momentum (`WML`)**: Positive (`1Y Return >= 15%` $\rightarrow +0.50$), Negative (`<= -10%` $\rightarrow -0.40$).
3. **Baker & Haugen (2012) Behavioral Low-Vol + Crowding Model**:
   Scores stocks on a `0–100` scale (baseline `50`) combining **24-month volatility** (`< 22%`: `+20`, `22–32%`: `+5`, `> 32%`: `-15`), **Institutional Crowding** (`vol_24m > 28%` and `FII+DII > 35%`: `-10`; `vol_24m < 22%` and `FII+DII < 25%`: `+5`), **Profitability (ROE)** (`>= 15%`: `+15`, `< 8%`: `-10`), **Valuation / Glamour** (`P/E <= 18`: `+10`, `P/E >= 35`: `-10`), and **1Y Stability** (`> 5%`: `+5`, `< -15%`: `-5`).
   - Signals: `LOW-VOL QUALITY` ($\ge 65$), `BALANCED` ($45\text{–}64$), `HIGH-VOL GLAMOUR` ($< 45$).
   - Expected Return tilts around the CAPM baseline by $\frac{\text{score} - 50}{50} \times 3.5\%$.

---

## 5. Ownership & Governance Signals (`shareholding_provider.py`)
- **Shareholding & Promoter Pledge**: Fetches Promoter, FII/FPI, DII, and Public % plus Promoter Pledged % via **NSE (`www.nseindia.in` JSON + SEBI XBRL XML parser)** $\rightarrow$ **BSE** $\rightarrow$ **`yfinance` fallback**, cached for 24 hours.
- **SEBI PIT Insider Trading**: Fetches trailing 365-day insider/promoter/KMP buy & sell disclosures from NSE and surfaces net activity on the Overview tab.
