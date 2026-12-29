# FR6.8: Portfolio Analysis, Risk-Return Attribution & Convex Optimization Models

**Reference:** [docs/requirements.md](requirements.md) (`FR6` Performance & Risk Analytics, `FR6.2` Advanced Risk Analytics, `FR6.5` Capital Gains & Tax)
**GitHub Issue:** `#658`
**Target Release:** `v1.6.0` (Prerequisite for `v2.0.0` AI Insights `#79–#82`, `#648`)

---

## 1. Phased Breakdown (Smaller Parts)

### Phase 1 — Portfolio Risk, Return & Structural Diagnostics
- Aggregate daily portfolio return series vs. chosen benchmark (Nifty 50 `^NSEI` / S&P 500 `^GSPC`) and Risk-Free Rate (`6.5%` India / `4.5%` US).
- Compute **Return & Efficiency**: Annualized Return, Volatility, Sharpe Ratio, Sortino Ratio, Information Ratio, Active Return, Beta, Alpha, Upside/Downside Capture.
- Compute **Path & Tail Risk**: Max Drawdown, Time-Under-Water (days), Historical & Parametric VaR (95%/99%), Conditional Value-at-Risk / Expected Shortfall (CVaR 95%/99%).
- Compute **Structural Diagnostics**: Asset Correlation Heatmap ($\rho_{ij}$), Ledoit-Wolf Shrunk Covariance, Concentration (HHI), Effective Number of Bets ($1 / \sum w_i^2$ and PCA risk-eigenvalue ENB), and Stress-Window Correlation Spike (top-decile market drawdown days vs. normal days).

### Phase 2 — Convex & Quantitative Optimization Models
All solvers implemented in **pure `numpy` + `pandas`** (box-simplex projection $w \in [w_{\min}, w_{\max}], \sum w_i = 1$):
1. **Markowitz / Mean-Variance Optimization (MPT):** Minimum Variance, Maximum Sharpe (Tangency), Target Return, and 20-point **Efficient Frontier** curve with Ledoit-Wolf shrinkage.
2. **Black-Litterman:** CAPM equilibrium prior returns ($\Pi = \delta \Sigma w_{\text{mkt}}$) blended with user conviction views ($P, Q, \Omega$) by confidence level.
3. **Risk Parity / Equal Risk Contribution (ERC):** Spinu's convex formulation $\min_{x>0} \frac{1}{2} x^T \Sigma x - \sum_i b_i \ln(x_i)$ via damped Newton-Raphson.
4. **Hierarchical Risk Parity (HRP):** Correlation-distance agglomerative clustering, quasi-diagonalization seriation, and recursive bisection inverse-variance allocation (no $\Sigma^{-1}$ required).
5. **Tail-Risk / CVaR Optimization:** Rockafellar-Uryasev convex CVaR (95%/99%) minimization via smooth projected gradient onto the box-simplex.

### Phase 3 — Monte Carlo, Scenario Shocks, Factor Attribution & Tax-Aware Rebalancing
- **Monte Carlo Simulation:** 1,000-path correlated geometric Brownian motion (Cholesky decomposition of $\Sigma$) over 1Y–5Y horizon (P10 / P50 / P90 fan chart).
- **Macro Scenario Shocks:** Prebuilt & custom shocks (e.g., Equity `-20%`, Rate Hike `+100 bps`, INR Depreciation `-8%`, Tech/Midcap Drawdown `-25%`).
- **Factor & Return Attribution:** Aggregate asset-level FF3 / FF5+WML / Baker-Haugen exposures (reusing `risk_service.py`) to separate Alpha, Benchmark Drift, and Factor Tilts.
- **Tax- & Fee-Aware Rebalancing Plan:** Compare current weights vs. chosen target weights (`MPT`, `BL`, `ERC`, `HRP`, `CVaR`) with configurable drift threshold (e.g. `2%`), transaction fee bps, and estimated STCG/LTCG tax drag (reusing `unrealized_tax_service.py` FIFO lots) to produce concrete `BUY` / `SELL` / `HOLD` trade suggestions.

---

## 2. Backend & Frontend Responsibilities

### Backend (`backend/app/`)
- **`services/portfolio_optimization_service.py`** (pure `numpy` + `pandas` math & solvers):
  - `compute_ledoit_wolf_cov(returns_df)`
  - `solve_mpt(...)`, `compute_efficient_frontier(...)`, `solve_black_litterman(...)`, `solve_risk_parity(...)`, `solve_hrp(...)`, `solve_cvar_min(...)`
  - `compute_portfolio_diagnostics(...)` (Sharpe, Sortino, IR, Capture, MaxDD, TUW, VaR/CVaR, HHI, ENB, stress correlation, correlation matrix)
  - `run_monte_carlo(...)`, `run_scenario_shocks(...)`, `generate_rebalancing_plan(...)`
- **`schemas/portfolio_optimization.py`**: Pydantic v2 request/response models for diagnostics, optimization requests (model type, constraints, BL views, CVaR alpha), frontier points, Monte Carlo percentiles, and rebalancing trade rows.
- **`api/v1/endpoints/portfolio_analytics.py`** (mounted under `/portfolios`):
  - Supports `portfolio_id` as a specific **UUID** or **`"all"`** (consolidated across all user portfolios, with optional `portfolio_ids` subset filter, merging duplicate `asset_id` holdings before diagnostics/optimization).
  - `GET /api/v1/portfolios/{portfolio_id}/analytics/diagnostics`
  - `POST /api/v1/portfolios/{portfolio_id}/analytics/optimize`
  - `POST /api/v1/portfolios/{portfolio_id}/analytics/simulate` (Monte Carlo + Scenario Shocks)
  - `POST /api/v1/portfolios/{portfolio_id}/analytics/rebalance`
- **Caching:** Cache historical price matrices (15–60 min) via existing `cache_client` (Redis / `diskcache`).

### Frontend (`frontend/src/`)
- **New Page (`pages/Portfolio/PortfolioAnalysisPage.tsx`)** + route `/portfolios/:id/analysis` in `App.tsx` and button/tab on `PortfolioDetailPage.tsx`.
- **4 Focused Tabs:**
  1. **Risk & Diagnostics:** KPI cards (Sharpe, Sortino, Info Ratio, Max Drawdown, CVaR 95%, HHI, ENB), Upside/Downside Capture, Stress Correlation comparison, and Correlation Heatmap.
  2. **Optimizer & Frontier:** Model selector (`Max Sharpe`, `Min Variance`, `Black-Litterman`, `Risk Parity (ERC)`, `HRP`, `Min CVaR`), weight bounds (`min_w`, `max_w`), interactive Black-Litterman views editor, Efficient Frontier scatter/line chart (`recharts`), and Current vs. Optimal Weights comparison bar/table.
  3. **Stress & Monte Carlo:** 1,000-path P10/P50/P90 fan chart + Macro Scenario Shock impact table.
  4. **Rebalance Plan:** Drift band slider, fee & tax-drag summary, and concrete `BUY`/`SELL` share quantities & INR amounts.

---

## 3. Test Plan (Unit, Corner Cases & Manual Testing)

### Corner Cases
1. **Single-asset or 0-equity portfolio:** Return graceful diagnostics (HHI = `1.0`, ENB = `1.0`, weights `[1.0]`, no singular matrix crash).
2. **Short/missing price history or newly listed IPO:** Drop/align assets with `<30` overlapping trading days and surface `excluded_assets` warning instead of failing `500`.
3. **Infeasible box constraints (e.g. `max_weight * N < 1.0` or `min_weight * N > 1.0`):** Return HTTP `422` with clear validation message.
4. **Collinear / duplicate assets (e.g. two Nifty 50 index funds):** Ledoit-Wolf shrinkage keeps $\Sigma$ positive definite; HRP succeeds without inverting $\Sigma$.
5. **Zero/negative expected returns:** Min-Variance, ERC, HRP, and CVaR still produce valid long-only weights summing to `1.0`.
6. **Tax-aware rebalancing:** `SELL` trades compute estimated STCG/LTCG from FIFO lots; never suggest selling more shares than held.
7. **Authorization / IDOR:** Non-owner requesting another user's `portfolio_id` gets `403`/`404`.

### Manual Testing Checklist
- Open a multi-asset portfolio (`/portfolios/:id`) → click **Analysis & Optimizer** (`/portfolios/:id/analysis`).
- Verify **Risk & Diagnostics** metrics and Correlation Heatmap render on desktop and mobile widths.
- Run each optimizer (`Max Sharpe`, `Min Variance`, `Black-Litterman` with a +5% view, `ERC`, `HRP`, `Min CVaR`) and confirm weights sum to `100%` within `[min_w, max_w]`.
- Run **Monte Carlo & Stress Shocks** and verify P10 < P50 < P90 fan chart.
- Generate **Rebalance Plan** with `2%` drift band and verify tax/fee drag estimates.

---

## 4. Automated Test Coverage
- **Backend (`backend/app/tests/services/test_portfolio_optimization.py` & `backend/app/tests/api/v1/test_portfolio_analytics.py`):**
  - Pure math tests on synthetic covariance/return matrices (MPT weights sum to 1, Min-Var $\le$ Equal-Weight variance, ERC equalizes marginal risk contributions $w_i (\Sigma w)_i / \sigma_p$, HRP handles singular/collinear matrices, CVaR reduces tail loss, BL shifts weights toward positive views).
  - API endpoint tests (401/403/404/422 + 200 on Postgres and Desktop SQLite+Encryption with mocked `yfinance` history).
- **Frontend:** `npx tsc --noEmit`, `npx eslint`, and Jest unit test for `PortfolioAnalysisPage.tsx`.
- **E2E (Playwright):** Smoke navigation to `/portfolios/:id/analysis` and tab switching.

---

## 5. UX & 10. Mobile-Friendly UI
- Responsive tab bar (scrollable on mobile), stacked KPI cards (`grid-cols-2 lg:grid-cols-4`), responsive `ResponsiveContainer` Recharts charts, and mobile card fallback for the Rebalancing Trade List.
- Clear plain-English tooltips explaining Sharpe, Sortino, CVaR, HHI, ENB, and each optimizer's use case.

---

## 6. Database & SQLite/Desktop Encryption
- **No new DB tables or PII columns required for Phase 1–3:** All analytics & optimizations are computed on-demand from existing `Portfolio`, `Transaction`, `Asset`, and cached market prices (`yfinance`).
- **Encryption:** No new sensitive columns are introduced in SQLite/Desktop mode.

---

## 7. Documentation Updates Checklist
- [docs/FR6.8_portfolio_analysis_and_optimization.md](FR6.8_portfolio_analysis_and_optimization.md) (this FR)
- [docs/requirements.md](requirements.md) (add `FR6.8` under `FR6: Performance & Risk Analytics`)
- [docs/workflow_history.md](workflow_history.md)
- [docs/project_handoff_summary.md](project_handoff_summary.md)
- [docs/code_flow_guide.md](code_flow_guide.md) & [README.md](../README.md) (highlight Portfolio Analysis & Convex Optimizer feature)

---

## 8. Data Sources Required
- **Portfolio Holdings & Lots:** Existing `Portfolio`, `Transaction`, `Asset`, and `unrealized_tax_service.py` (STCG/LTCG holding period).
- **Historical Prices & Benchmarks:** `yfinance` adjusted close series (cached in Redis/`diskcache`), benchmark `^NSEI` (INR) / `^GSPC` (USD).
- **Factor Exposures:** Existing `risk_service.py` (FF3 / FF5+WML / Baker-Haugen) when available for equity holdings.

---

## 9. Files & APIs Created / Updated
- **Backend New:**
  - `backend/app/services/portfolio_optimization_service.py`
  - `backend/app/schemas/portfolio_optimization.py`
  - `backend/app/api/v1/endpoints/portfolio_analytics.py`
  - `backend/app/tests/services/test_portfolio_optimization.py`
  - `backend/app/tests/api/v1/test_portfolio_analytics.py`
- **Backend Updated:**
  - `backend/app/api/v1/api.py` (mount `portfolio_analytics.router` under `/portfolios`)
- **Frontend New:**
  - `frontend/src/pages/Portfolio/PortfolioAnalysisPage.tsx`
- **Frontend Updated:**
  - `frontend/src/App.tsx` (route `/portfolios/:id/analysis`)
  - `frontend/src/pages/Portfolio/PortfolioDetailPage.tsx` (add **Analysis & Optimizer** link/button)

---

## 11. Android-Compatible Python Libraries
- Uses **only** `numpy==1.26.4`, `pandas==3.0.0`, `yfinance`, and Python stdlib (`math`, `typing`).
- **Explicitly avoids** `scipy`, `cvxpy`, `scikit-learn`, `riskfolio-lib`, and `PyPortfolioOpt` so Android Chaquopy APK builds and Desktop PyInstaller bundles remain lightweight and 100% compatible.

---

## 12. Formulas & Quantitative Methodology

### 12.1 Return, Risk & Efficiency Metrics (Trailing Constant-Weight Window)
Given daily simple returns $r_{t,i}$ over $T$ overlapping trading days ($T \approx 252$ for 1Y lookback, with $252$ trading days/year) and current market-value weights $w_i = \frac{V_i}{\sum_j V_j}$:
- **Portfolio Daily Return:** $r_{p,t} = \sum_i w_i r_{t,i}$
- **Annualized Return:** $R_p = \bar{r}_p \times 252$ *(Note: differs from all-time money-weighted XIRR, which includes multi-year cashflows and fixed-income holdings.)*
- **Annualized Volatility:** $\sigma_p = \text{std}(r_p, \text{ddof}=1) \times \sqrt{252}$
- **Sharpe Ratio:** $\text{Sharpe} = \frac{R_p - R_f}{\sigma_p}$ (default $R_f = 6.5\%$, or weighted FD/bond interest rate when present)
- **Sortino Ratio:** $\text{Sortino} = \frac{R_p - R_f}{\sigma_{\text{down}}}$, where $\sigma_{\text{down}} = \text{std}(\{r_{p,t} < 0\}) \times \sqrt{252}$
- **CAPM Beta & Jensen's Alpha** (vs. Benchmark `^NSEI` $r_{m,t}$):
  $$\beta = \frac{\text{Cov}(r_p, r_m)}{\text{Var}(r_m)}, \qquad \alpha = R_p - \left[R_f + \beta (R_m - R_f)\right]$$
- **Information Ratio:** $\text{IR} = \frac{\overline{r_p - r_m} \times 252}{\text{std}(r_p - r_m) \times \sqrt{252}}$
- **Upside / Downside Capture:** Ratio of mean portfolio return to mean benchmark return on up-days ($r_m > 0$) and down-days ($r_m < 0$).

### 12.2 Path & Tail Risk
- **Drawdown & Time Under Water (TUW):** $DD_t = \frac{C_t - \max_{s \le t} C_s}{\max_{s \le t} C_s}$ where $C_t = \prod_{s \le t}(1 + r_{p,s})$; TUW is the longest consecutive streak with $DD_t < 0$.
- **Historical VaR & CVaR ($\alpha \in \{95\%, 99\%\}$):**
  $$\text{VaR}_\alpha = \text{Percentile}_{1-\alpha}(r_p), \qquad \text{CVaR}_\alpha = \mathbb{E}\left[r_p \mid r_p \le \text{VaR}_\alpha\right]$$

### 12.3 Structural Diagnostics & Covariance Shrinkage
- **HHI & Effective Number of Bets:** $\text{HHI} = \sum_i w_i^2$, $\text{ENB} = \frac{1}{\text{HHI}}$.
- **PCA Effective Bets:** Shannon entropy exponential of normalized covariance eigenvalues $\exp(-\sum_k p_k \ln p_k)$ where $p_k = \frac{\lambda_k}{\sum_j \lambda_j}$.
- **Ledoit-Wolf Constant-Correlation Shrinkage:**
  $$\hat{\Sigma}_{\text{LW}} = (1 - \delta)\hat{\Sigma}_{\text{sample}} + \delta F_{\text{const-corr}}$$
  where $\delta \in [0, 1]$ is the analytical optimal shrinkage intensity minimizing Frobenius MSE.
- **Normal vs. Stress Correlation:** Mean off-diagonal correlation on all days vs. bottom 10% worst benchmark/market days.

### 12.4 Convex Optimization Models
All risky-asset optimizers enforce box-simplex constraints $\sum_i w_i = 1,\; w_{\min} \le w_i \le w_{\max}$ via alternating Euclidean projection (`project_box_simplex`):
1. **Markowitz / MPT & Efficient Frontier:**
   - **Min Variance:** $\min_w w^\top \Sigma w$
   - **Target Return:** $\min_w w^\top \Sigma w$ subject to $\mu^\top w \ge R_{\text{target}}$ (swept across 20 points from $R_{\min}$ to $R_{\max}$).
   - **Max Sharpe (Tangency Portfolio):** $\max_w \frac{\mu^\top w - R_f}{\sqrt{w^\top \Sigma w}}$.
2. **Tobin's Separation Theorem & Capital Allocation Line (CAL):**
   Fixed-income / risk-free assets (`FIXED_DEPOSIT`, `RECURRING_DEPOSIT`, `PPF`, `EPF`, `NPS`, `BOND`, `CASH`) are modeled as the **Risk-Free Sleeve** ($w_{rf}$) earning $R_f$ (weighted FD/bond rate or 6.5% default). Blending with the Tangency Portfolio ($w_{\text{tan}}$) yields the linear Capital Allocation Line:
   $$E(R_{\text{blend}}) = w_{rf} R_f + (1 - w_{rf}) R_{\text{tan}}, \qquad \sigma_{\text{blend}} = |1 - w_{rf}|\, \sigma_{\text{tan}}$$
3. **Black-Litterman:**
   - CAPM Equilibrium Prior: $\Pi = \lambda \Sigma w_{\text{cur}}$ ($\lambda = 2.5$).
   - View Posterior: $\mu_{\text{BL}} = [(\tau\Sigma)^{-1} + P^\top \Omega^{-1} P]^{-1} [(\tau\Sigma)^{-1}\Pi + P^\top \Omega^{-1} Q]$ with $\tau = 0.05$.
4. **Risk Parity / Equal Risk Contribution (ERC):**
   Equalizes percentage risk contribution $RC_i = \frac{w_i (\Sigma w)_i}{\sqrt{w^\top \Sigma w}} \approx \frac{\sigma_p}{N}$ by minimizing $\sum_i \left(RC_i - \frac{\sigma_p}{N}\right)^2$.
5. **Hierarchical Risk Parity (HRP):**
   Computes correlation distance $d_{ij} = \sqrt{\frac{1}{2}(1 - \rho_{ij})}$, performs single-linkage hierarchical clustering + quasi-diagonalization, and applies recursive bisection using inverse-variance weights.
6. **Minimum CVaR (Tail-Risk):**
   Smooth Rockafellar-Uryasev surrogate minimizing $\text{VaR}_\alpha + \frac{1}{(1-\alpha)T}\sum_{t=1}^T \max(-r_{p,t} - \text{VaR}_\alpha, 0)$.

### 12.5 Simulation & Tax-Aware Rebalancing
- **Monte Carlo (GBM):** Simulates $N$ monthly paths ($S_{t+\Delta t} = S_t \exp((\mu_p - \frac{1}{2}\sigma_p^2)\Delta t + \sigma_p \sqrt{\Delta t} Z)$) for 10th/50th/90th percentile fan charts, plus deterministic **Macro Scenario Shocks** (`Nifty -20%`, `Rate Hike +150 bps`, `Stagflation -15%`).
- **Drift-Band & FIFO Tax-Drag Rebalancing:** Trades are emitted only when $|w_{\text{target},i} - w_{\text{cur},i}| \ge \text{drift\_threshold}$. `SELL` trades estimate brokerage (`bps`) and FIFO capital gains tax using `UnrealizedTaxService` (`20%` STCG / `12.5%` LTCG defaults).

### 12.6 Post-Modern Portfolio Theory (PMPT)
Unlike MPT (which penalizes upside and downside volatility symmetrically via $\sigma_p$), PMPT (Rom & Ferguson 1993; Swisher & Kasten 2005) evaluates risk asymmetrically relative to a user-defined **Minimum Acceptable Return (MAR, $\tau$)** (default $\tau = R_f = 6.5\%$, $\tau_{\text{daily}} = \tau / 252$):
- **Downside Deviation (Target Semideviation):**
  $$\sigma_D(w, \tau) = \sqrt{\frac{1}{T} \sum_{t=1}^{T} \min(r_{p,t} - \tau_{\text{daily}},\, 0)^2} \times \sqrt{252}$$
- **PMPT Minimum Downside Deviation:** $\min_w \sigma_D^2(w, \tau)$ subject to $\sum_i w_i = 1,\; w_{\min} \le w_i \le w_{\max}$.
- **PMPT Maximum Sortino Ratio:**
  $$\max_w \frac{\mu^\top w - \tau}{\sigma_D(w, \tau)}$$
- **Omega Ratio & PMPT Maximum Omega (Shadwick & Keating 2002):**
  $$\Omega(w, \tau) = \frac{\sum_{t=1}^T \max(r_{p,t} - \tau_{\text{daily}},\, 0)}{\sum_{t=1}^T \max(\tau_{\text{daily}} - r_{p,t},\, 0)}$$
  Maximized via smoothed softplus projected-gradient ascent (`solve_max_omega`).
