# Feature Plan: Asset Detail Phase 2 — Expert Valuation & Forensics Workbench (FR8.3 Phase 2)

**Feature ID:** FR8.3-Phase-2  
**Parent Issue / PR:** [#646](https://github.com/aashishbhanawat/ArthSaarthi/issues/646)  
**Status:** ✅ Implemented  
**Target Release:** v1.6.x / v1.7.0  
**Title:** Sector-Aware Intrinsic Valuation, Monte Carlo Simulation, Quant Forensics & Saved Thesis Workbench  
**Model Formulas & Reference:** [Valuation, Forensics & Risk-Return Models Reference](../reference/valuation_and_risk_models.md)

---

## 1. Objective & UX Architecture

Transform `/assets/:assetId` from a single scrolling summary into an **institutional-grade equity research & valuation workbench** without cluttering the default view.

### 1.1. Recommended UX: Pinned Header + 4-Tab Workspace (`/assets/:assetId?tab=...`)
Instead of stacking 15+ dense tables/charts on one long vertical page (which hurts mobile usability), keep the **Asset Header** (Name, Ticker, Live Quote, Day Change, Sector Playbook badge, Watchlist button) at the top and organize the body into **4 top-level tabs**:

1. **`Overview` (Default):** Price & Volume Chart, Key Metrics (52W Range), Your Position (Privacy Mode), Company About, and Sentiment-Tagged News/Concalls.
2. **`Financials`:** Annual P&L, Quarterly P&L, TTM, Balance Sheet, Cash Flow, NSE Delivery, Dividends & Splits, **Common-Size P&L (% of Sales)**, **Cost Structure Trend**, **Efficiency Ratios**, and Screener/Trendlyne `.xlsx` Upload.
3. **`Valuation`:** Sector Playbook selector, Composite Fair Value & Verdict, **Driver-Based 2-Stage DCF**, **Tijori Reverse DCF (EPS & FCFF)**, **Graham Growth & Dhandho IV**, **Peter Lynch Fair Value**, **Residual Income ($\omega$)**, **SOTP (Holding Companies)**, **CAPM WACC Builder**, **Monte Carlo Distribution (P10–P90)**, **2D WACC × Terminal Sensitivity Heatmap**, and **Save Thesis / Target Price**.
4. **`Forensics & Quality`:** **Piotroski F-Score (0–9)**, **Altman Z-Score**, **Beneish M-Score**, **Sloan Ratio (STA)**, **ROIC vs. WACC Spread**, **Dr. Vijay Malik SSGR**, **Capital Allocation (ROIIC & Wealth Creation Ratio)**, and **10Y Historical Valuation Bands (P/E, P/B)**.

---

## 2. Phased Implementation Breakdown

| Sub-Phase | Scope | Key Deliverables |
| :--- | :--- | :--- |
| **Phase 2A: Parser & CAPM/DCF Upgrade** | Parse `PRICE:`, `No. of Equity Shares`, `Dividend Amount`, and granular cost rows in `Data Sheet`; add CAPM WACC builder, Driver-Based 2-Stage DCF, Reverse DCF (EPS & FCFF), Graham Growth, Peter Lynch, and 2D Sensitivity Matrix. | `financial_excel_parser.py` updates, `valuation_service.py` v2, unit tests |
| **Phase 2B: Sector Playbooks & Monte Carlo** | Auto-detect Sector Playbook (`BANK_NBFC`, `INSURANCE`, `IT_TECH`, `MANUFACTURING_CYCLICAL`, `CONSUMER_PHARMA`, `HOLDING_CONGLOMERATE`); add `numpy` Monte Carlo valuation (2,000 runs) + Residual Income ($\omega$) + SOTP. | Sector playbook router, Monte Carlo `numpy` engine, tests |
| **Phase 2C: Quant Forensics & Capital Allocation** | Implement `forensics_service.py` (Piotroski F-Score, Altman Z-Score, Beneish M-Score, Sloan STA, SSGR, ROIIC, Wealth Creation Ratio, Common-Size & Efficiency Ratios). | `forensics_service.py`, `GET /assets/{id}/forensics`, tests |
| **Phase 2D: Persistence & Tabbed Frontend** | Add `asset_valuations` table (save user Bear/Base/Bull assumptions, SOTP segments, Target Buy Price, Thesis notes) + 4-tab UI on `AssetDetailPage.tsx`. | Alembic migration, `POST/GET /assets/{id}/thesis`, React tab components, E2E |

---

## 3. Sector-Aware Playbook Logic

| Playbook | Trigger (`sector` / `industry` / Balance Sheet) | Primary Valuation Models | Disabled / Hidden | Key Forensics & KPIs |
| :--- | :--- | :--- | :--- | :--- |
| `BANK_NBFC` | `Bank`, `NBFC`, `Credit`, `Financial Services` (with `deposits`) | Residual Income ($\omega$), Justified P/B, Fair P/E | FCFF DCF, EV/EBITDA, Altman Z, Beneish M | ROE, Financing Margin %, `Gross NPA %`, `Net NPA %`, Leverage |
| `INSURANCE` | `Insurance` | Residual Income / Justified P/B, Fair P/E, DDM | FCFF DCF, EV/EBITDA, Altman Z | ROE, Operating Margin %, `Investments / Equity`, Payout % |
| `IT_TECH` | `Technology`, `Software`, `IT Services` | 2-Stage FCFF DCF, Reverse DCF (EPS), Peter Lynch, Monte Carlo | Inventory Days | EBIT Margin %, Employee Cost %, `FCF / PAT`, **ROIC vs. WACC**, Receivable Days |
| `MANUFACTURING_CYCLICAL` | `Energy`, `Materials`, `Industrials`, `Utilities`, `Auto` | EV/EBITDA, 2-Stage FCFF DCF, Dhandho Owner Earnings, DDM | — | Piotroski F, Altman Z, **ROIIC**, **SSGR**, Raw Material/Power %, CapEx/CFO |
| `CONSUMER_PHARMA` | `Consumer`, `FMCG`, `Healthcare`, `Pharma` | 2-Stage FCFF DCF, Peter Lynch, Graham Growth, Reverse DCF | — | Margin stability, Cash Conversion Cycle, Beneish M, Piotroski F |
| `HOLDING_CONGLOMERATE` | `Holding`, `Diversified`, or `Investments > 40%` of Total Assets | **Sum-of-the-Parts (SOTP)** + P/B | Standalone FCFF DCF alone | Investments-to-Market-Cap, Holding Discount %, Wealth Creation Ratio |

---

## 4. Detailed Mathematical & Data Specifications

### 4.1. Screener `Data Sheet` Parser Additions (`financial_excel_parser.py`)
- Parse additional rows already present in Screener `Data Sheet`:
  - **Annual P&L Cost Breakdown:** `Raw Material Cost`, `Change in Inventory`, `Power and Fuel`, `Other Mfr. Exp`, `Employee Cost`, `Selling and admin`, `Other Expenses`, `Dividend Amount`.
  - **Balance Sheet / Share & Price Rows:** `No. of Equity Shares`, `Adjusted Equity Shares in Cr`, `PRICE:` (annual historical stock price for 10Y P/E, P/B, and Market Cap $\Delta$ in Wealth Creation Ratio).

### 4.2. CAPM WACC & Driver-Based 2-Stage DCF
- **Cost of Equity ($K_e$):** $R_f + \beta_{\text{Blume}} \times \text{ERP}$, where $\beta_{\text{Blume}} = \frac{2}{3}\beta_{\text{raw}} + \frac{1}{3}$, $R_f$ comes from `interest_rates` (10Y G-Sec) or `^TNX`, and $\text{ERP}$ is configurable (`6.0%` India / `4.5%` US).
- **Cost of Debt ($K_d$):** $\frac{\text{Interest}}{\text{Total Debt}} \times (1 - \text{Tax Rate})$.
- **2-Stage Projection (Years 1–10):**
  - Stage 1 (Y1–Y5): User/CAGR Revenue Growth & Target EBIT Margin.
  - Stage 2 (Y6–Y10): Linear fade of growth toward $g_{\text{term}}$ and margin toward terminal margin.
  - Reinvestment each year: $\frac{\Delta \text{Revenue}}{\text{Sales-to-Capital Ratio}}$.
  - Terminal Reinvestment Rate: $\frac{g_{\text{term}}}{\text{Terminal ROIC}}$.

### 4.3. Monte Carlo Valuation (`numpy`, Android-Compatible)
- Run `N = 2000` vectorized simulations in `numpy` (zero new dependencies):
  - Sample `growth ~ Triangular(bear_g, base_g, bull_g)`, `ebit_margin ~ Normal(base_m, std_m)`, `wacc ~ Normal(base_wacc, 1.0%)`.
  - Return `p10`, `p25`, `p50` (Median), `p75`, `p90`, `prob_undervalued_pct` (`% of runs > current_price`), and 10-bin histogram counts for frontend rendering.

### 4.4. Quant Forensics & Capital Allocation (`forensics_service.py`)
- **Piotroski F-Score (0–9):** 9 binary signals across Profitability (4), Leverage/Liquidity (3), and Operating Efficiency (2).
- **Altman Z-Score:** $1.2 X_1 + 1.4 X_2 + 3.3 X_3 + 0.6 X_4 + 1.0 X_5$ (Working Capital/TA, Reserves/TA, EBIT/TA, Market Cap/TL, Sales/TA).
- **Sloan Ratio (STA):** $(\text{PAT} - \text{CFO}) / \text{Total Assets}$ (`PASS` if $\le 0.05$).
- **Beneish M-Score:** DSRI, GMI, AQI, SGI, DEPI, SGAI, LVGI, TATA.
- **Dr. Vijay Malik SSGR:** $\text{Net Fixed Asset Turnover} \times \text{NPM} \times (1 - \text{DPR}) - \text{Depreciation Rate}$.
- **Capital Allocation:** 10Y $\text{ROIIC} = \frac{\Delta \text{EBIT}_{\text{after-tax}}}{\Delta \text{Invested Capital}}$ and **Wealth Creation Ratio** $= \frac{\Delta \text{Market Cap}}{\text{10Y Retained Profits}}$.

---

## 5. Database & Security Design

- **New Table (`asset_valuations`, Phase 2D):**
  - `id` (GUID PK), `asset_id` (FK `assets.id`), `user_id` (FK `users.id`), `playbook_override` (String nullable), `scenarios_json` (JSON: Bear/Base/Bull assumptions & weights), `sotp_json` (JSON nullable: holding segments & discount %), `target_buy_price` (Numeric nullable), `margin_of_safety_pct` (Float nullable), `thesis_notes` (Text nullable), `created_at`, `updated_at`.
  - Unique constraint on `(asset_id, user_id)`.
- **SQLite Encryption Check:** `thesis_notes` and user-saved target prices are personal research notes, isolated strictly by `user_id == current_user.id` in Server Mode and protected by device/local storage in Desktop/Android modes. No new SQLite column encryption is required.

---

## 6. Test Plan & Android Compatibility

- **Android Compatibility:** 100% pure Python + `numpy` (already bundled); zero TensorFlow/PyTorch/SciPy-only requirements.
- **Backend Tests (`test_valuation_phase2.py`, `test_forensics.py`):**
  - Verify CAPM WACC, 2-Stage DCF, Reverse DCF, Monte Carlo determinism (seeded RNG in tests), Piotroski F-Score, Altman Z-Score, Beneish M-Score, Sloan STA, ROIIC, Wealth Creation Ratio, Sector Playbook routing (`HDFCBANK` vs `TCS` vs `RELIANCE` vs `BBTC`), and `asset_valuations` tenant isolation.
- **Frontend Tests:**
  - Verify 4-tab switching (`Overview`, `Financials`, `Valuation`, `Forensics & Quality`), URL `?tab=` persistence, Monte Carlo percentile display, Sensitivity Heatmap rendering, and Thesis save/load.
- **E2E (Playwright):**
  - Navigate to `/assets/:id?tab=valuation`, run stress-test/Monte Carlo, switch to `Forensics & Quality`, verify mobile viewport (`375x812`).
