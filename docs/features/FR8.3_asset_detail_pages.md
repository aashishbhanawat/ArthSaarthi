# Feature Plan: Asset Detail Pages (FR8.3)

**Feature ID:** FR8.3  
**GitHub Issue:** [#87](https://github.com/aashishbhanawat/ArthSaarthi/issues/87)  
**Status:** ✅ Implemented  
**Target Release:** v1.6.0 (Security, Admin & Advanced UX)  
**Title:** Asset Detail Pages with Interactive Charts, Key Metrics, User Position Context, and News

---

## 1. Objective & Scope

Provide a dedicated, deep-dive research and position page for any financial asset (`/assets/:assetId` or `/assets/:ticker`) so investors can inspect:
1. **Live Quote & Price Action:** Current price, day change (`₹` / `%`), 52-week high/low range bar, and interactive historical price chart (`1M`, `3M`, `6M`, `1Y`, `3Y`, `5Y`, `ALL`).
2. **Key Financial Metrics & Overview:** Market Cap, P/E Ratio (Trailing/Forward), Dividend Yield, Sector, Industry, Country, Exchange, ISIN, Investment Style, and company/fund description.
3. **User's Portfolio Context (if held/watched):** Total units held across portfolios, average buy price, invested amount, current value, unrealized P&L, XIRR, recent transactions for that asset, and quick Watchlist toggle.
4. **Asset-Specific News & Concall Intelligence:** Filtered feed from `market_news_articles` (NSE/BSE filings, concall transcripts/audio, broker research, RSS) with direct access to `ConcallAnalysisModal`.

---

## 2. Phased Breakdown (Smaller Parts)

| Phase | Scope | Deliverable |
| :--- | :--- | :--- |
| **Part 1: Backend Data & Caching** | Extend `YFinanceProvider` / `AMFIProvider` / `FinancialDataService` for fundamentals (`P/E`, `P/B`, `EV/EBITDA`, `52W High/Low`, `Beta`, `description`) and canonical Annual/Quarterly financial statements (`yfinance`), plus `GET /api/v1/assets/{asset_id}/detail` & `/history`. | Backend schemas, provider methods, DiskCache/Redis caching, unit tests |
| **Part 2: User Context & News** | Aggregate user-scoped holdings/XIRR/transactions for the asset and filter `market_news_articles` by ticker/ISIN. | Backend user-context integration, IDOR/privacy tests |
| **Part 3: Frontend Page & Charts** | Create `AssetDetailPage.tsx`, `AssetPriceChart.tsx`, `AssetMetricsCard.tsx`, `AssetPositionCard.tsx`, `AssetFinancialsTab.tsx` (Annual/Quarterly), `AssetNewsSection.tsx`, and `assetApi.ts`. | Responsive React page at `/assets/:assetId` |
| **Part 4: Navigation & Entry Points** | Make asset names/tickers clickable links from Holdings Table, Watchlists Table, Research Feed, and Transaction History. | Cross-app navigation & breadcrumb/back support |
| **Part 5: Screener & Trendlyne Excel Upload** | Add `asset_financial_statements` table + `POST /api/v1/assets/{asset_id}/financials/import` (`openpyxl`/`xlrd`) supporting user-downloaded Screener.in & Trendlyne `.xlsx` exports for 10Y+ valuation modeling, plus UI upload modal. | Alembic migration, Excel parsers, user-scoped storage, tests |
| **Part 6: Mobile/Android & E2E** | Verify responsive layout on mobile viewports, Capacitor Android back navigation, Privacy Mode masking, Dark Mode, and Playwright E2E suite. | E2E tests, docs updates, PR verification |

---

## 3. Detailed Technical Design (Backend & Frontend)

### 3.1. Backend Changes

#### A. Provider Extensions (`backend/app/services/providers/`)
- **`yfinance_provider.py`:**
  - Add `get_historical_ohlcv(assets, start_date, end_date)` returning `date`, `open`, `high`, `low`, `close`, `volume` (used as primary for foreign equities, primary/alternate for long `3Y`/`5Y`/`ALL` ranges, and automatic fallback whenever Upstox V3 returns `429 Too Many Requests` or empty).
  - Add `get_asset_fundamentals(ticker_symbol: str, exchange: Optional[str] = None) -> Dict[str, Any]` using `yf.Ticker(...).info` (already used in `get_enrichment_data` / `get_asset_details`).
  - Extract safely with `.get()` fallbacks: `trailingPE`, `forwardPE`, `priceToBook`, `bookValue`, `enterpriseValue`, `enterpriseToEbitda`, `dividendYield`, `fiftyTwoWeekHigh`, `fiftyTwoWeekLow`, `beta`, `returnOnEquity`, `debtToEquity`, `freeCashflow`, `sharesOutstanding`, `totalDebt`, `totalCash`, `ebitda`, `marketCap`, `volume`, `averageVolume`, `longBusinessSummary`, `sector`, `industry`, `country`, `website`, plus `analyst_price_targets` (`mean`, `high`, `low`) and `dividends`/`splits` history.
  - Add `get_financial_statements(ticker_symbol: str, exchange: Optional[str] = None) -> Dict[str, Any]` extracting `income_stmt`, `balance_sheet`, `cashflow`, `quarterly_income_stmt`, `quarterly_balance_sheet`, `quarterly_cashflow` (~4–5Y annual + ~4–5Q) normalized into a canonical schema (`revenue`, `operating_profit`, `net_profit`, `eps`, `total_assets`, `total_debt`, `equity`, `operating_cash_flow`, `capex`, `free_cash_flow`, with explicit `currency` & `unit="RAW"`).
  - Cache response in `CacheClient` (`asset_fundamentals:{ticker}`, TTL `6 hours` / `21600s`; `asset_financials:{ticker}`, TTL `24 hours` / `86400s`) to avoid slow repeated Yahoo Finance calls.
- **`amfi_provider.py`:**
  - Return Mutual Fund metadata (`fund_house`, `scheme_category`, `scheme_type`, `isin`, `nav_date`, `1Y/3Y/5Y` trailing returns computed from cached NAV history) when `asset_type == "Mutual Fund"`.
- **`nse_bhavcopy_provider.py`:**
  - Add `get_delivery_data(ticker_symbol: str, trading_days: int = 10)` using official `https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_{DDMMYYYY}.csv` (`TTL_TRD_QNTY`, `DELIV_QTY`, `DELIV_PER`, `TURNOVER_LACS`, `NO_OF_TRADES`), caching each date's parsed CSV for 24h in `CacheClient` so NSE is queried at most once per trading day.
  - For longer delivery trends (30–90+ trading days), add a lightweight scheduled/incremental daily sync (via `APScheduler`) or DB persistence (`asset_daily_metrics` for user-held/watched Indian equities) to avoid burst HTTP requests to NSE.
- **`financial_data_service.py`:**
  - Add `get_asset_fundamentals(asset: Asset) -> Dict[str, Any]` routing Mutual Funds to `amfi_provider`, Equities/ETFs to `yfinance_provider` (and graceful empty/minimal dict for non-market assets like `FD`, `RD`, `PPF`, `BOND`).
  - Add `get_historical_ohlcv(assets, start_date, end_date)` prioritizing **Upstox V3** (with `429` cooldown/fallback) -> **`yfinance`** for equities/ETFs, and **AMFI** for Mutual Funds.

#### B. New API Endpoints (`backend/app/api/v1/endpoints/assets.py`)
All endpoints require authenticated user (`deps.get_current_user`) and respect `pydantic_compat.model_validate` for Android Pydantic v1 compatibility:

1. **`GET /api/v1/assets/{asset_id}/detail`** (or split into `/profile` and `/history`):
   - **Query params:** `range: str = "1Y"` (`1M`, `3M`, `6M`, `1Y`, `3Y`, `5Y`, `ALL`).
   - **Returns (`AssetDetailResponse`):**
     - `asset`: Core `Asset` fields (`id`, `ticker_symbol`, `name`, `asset_type`, `exchange`, `currency`, `isin`, `sector`, `industry`, `country`, `market_cap`, `investment_style`, `fmv_2018`).
     - `quote`: `current_price`, `previous_close`, `day_change`, `day_change_pct`, `currency`.
     - `fundamentals`: `pe_ratio`, `forward_pe`, `dividend_yield`, `week_52_high`, `week_52_low`, `volume`, `avg_volume`, `description` (nullable for MFs/Bonds/FDs).
     - `user_position` (computed strictly for `current_user.id` across user's portfolios): `total_quantity`, `avg_buy_price`, `total_invested`, `current_value`, `unrealized_pnl`, `unrealized_pnl_pct`, `portfolios: [{portfolio_id, portfolio_name, quantity, current_value}]`, `in_watchlist: bool`.
     - `recent_news`: Top 5–10 recent `market_news_articles` matching `asset.ticker_symbol` or `asset.isin` (reusing `crud_news`).
2. **`GET /api/v1/assets/{asset_id}/history`**:
   - **Query params:** `range: Literal["1M", "3M", "6M", "1Y", "3Y", "5Y", "ALL"] = "1Y"`.
   - **Returns (`AssetPriceHistoryResponse`):** `[{ "date": "YYYY-MM-DD", "price": float }]`, sorted ascending by date.
   - **Caching:** Cache per `(asset_id, range)` for `1 hour` (`3600s`) in `CacheClient` (Redis in server, DiskCache in desktop/Android).
   - **Rate Limiting:** Apply standard `slowapi` rate guard consistent with `NFR13`.

### 3.2. Frontend Changes

#### A. Routing & API Service
- **`frontend/src/App.tsx`:** Add `<Route path="/assets/:assetId" element={<AssetDetailPage />} />` inside `<ProtectedRoute><AppLayout /></ProtectedRoute>`.
- **`frontend/src/services/assetApi.ts`:**
  - `getAssetDetail(assetId: string): Promise<AssetDetail>`
  - `getAssetPriceHistory(assetId: string, range: PriceRange): Promise<AssetHistoryPoint[]>`

#### B. New Components (`frontend/src/components/Assets/`)
- **`AssetDetailPage.tsx` (`frontend/src/pages/AssetDetailPage.tsx`):**
  - Header: Back button, Asset Name, Ticker & Exchange badges, Asset Type pill, ISIN, Live Price + Day Change badge, and **"Add to Watchlist" / "In Watchlist"** toggle button.
  - Main Grid (2-column on desktop `lg:grid-cols-3`, stacked on mobile):
    - Left/Primary (`lg:col-span-2`):
      1. `AssetPriceChart.tsx`: Interactive Recharts `AreaChart` / `LineChart` with timeframe pills (`1M`, `3M`, `6M`, `1Y`, `3Y`, `5Y`, `ALL`), period return calculation (`+X.XX%` for selected range), and touch/hover crosshair tooltip.
      2. `AssetAboutCard.tsx`: Company/fund description (collapsible "Read more" if > 4 lines), Sector, Industry, Country, Investment Style, and 2018 Grandfathering FMV (if present).
      3. `AssetNewsSection.tsx`: Filtered news/filings/concalls list for this asset, reusing `ConcallAnalysisModal` for concall items.
    - Right/Sidebar (`lg:col-span-1`):
      1. `AssetMetricsCard.tsx`: 52-Week High/Low visual range slider bar, Market Cap (formatted in Cr/B), P/E Ratio, Dividend Yield, Volume / Avg Volume (or MF Category / Fund House for Mutual Funds, Coupon / Maturity for Bonds).
      2. `AssetPositionCard.tsx`: Shown when `user_position.total_quantity > 0` — displays Total Qty, Avg Buy Price, Invested, Current Value, Unrealized P&L, portfolio breakdown links (`/portfolios/:id`), and Privacy Mode masking (`isPrivacyMode`).

#### C. Entry Points (Clickable Navigation)
- `HoldingsTable.tsx` / `SchemeHoldingRow.tsx`: Clicking asset name/ticker navigates to `/assets/${holding.asset_id}`.
- `WatchlistTable.tsx`: Clicking watchlist asset name/ticker navigates to `/assets/${item.asset_id}`.
- `ResearchIntelligenceFeed.tsx`: Clicking the linked asset ticker badge navigates to `/assets/${article.asset_id}` (when `asset_id` is available).

---

## 4. Data Sources Required

| Data Category | Primary Source | Fallback / Secondary Source | Notes |
| :--- | :--- | :--- | :--- |
| **Asset Master** | Local `assets` table | N/A | Seeded from NSDL, BSE, NSE, AMFI |
| **Live Quote** | `FinancialDataService.get_current_prices()` | Upstox V3 / Zerodha / ICICI / yfinance / AMFI | Reuses existing pluggable provider priority |
| **Historical Prices & Volume (OHLCV)** | Upstox V3 Candles (Indian Equities) / AMFI (Mutual Funds) | `yfinance` OHLCV (Primary for Foreign & `3Y`/`5Y`/`ALL`, Fallback on Upstox `429`) | Cached 1h–24h in `CacheClient` |
| **Delivery Qty & % (Indian Equities)** | NSE `sec_bhavdata_full_{DDMMYYYY}.csv` (`nsearchives.nseindia.com`) | Cached daily CSV / `asset_daily_metrics` for long trends | 24h cache per date; zero cookies/CAPTCHA |
| **Fundamentals & Overview** | `yfinance` (`yf.Ticker.info`) | Local `assets` metadata (`sector`, `market_cap`, `industry`) | Cached 6h; graceful degradation if unavailable |
| **Financial Statements (Default)** | `yfinance` (`income_stmt`, `balance_sheet`, `cashflow` + `quarterly_*`) | User-uploaded Excel (overrides/extends to 10Y+) | ~4–5Y annual + ~4–5Q, normalized to canonical schema |
| **Extended Financials (10Y+)** | User-uploaded **Screener.in** / **Trendlyne** `.xlsx` export | N/A | Parsed locally via `openpyxl`/`xlrd`; zero automated scraping |
| **News & Concalls** | Local `market_news_articles` table | N/A | Filtered by `ticker_symbol` / `isin` |
| **User Position** | Local `transactions`, `holdings`, `watchlists` | N/A | Strictly scoped to `current_user.id` |

> **Compliance & Source Guardrail:** Undocumented or Terms-of-Service-restricted third-party portals (Screener.in HTML scraping, TopStockResearch JS scraping, Moneycontrol internal `mcapi`/`priceapi` endpoints) are **explicitly excluded** from automated fetching. Extended 10Y+ Indian financials and shareholding patterns are ingested strictly via user-downloaded Excel files (Part 5).

---

## 5. Database & Security Analysis

### 5.1. Schema Changes
- **Parts 1–4 (Default `yfinance` / Upstox / AMFI):** No new database tables or Alembic migrations required. Core metadata (`sector`, `industry`, `country`, `market_cap`, `investment_style`, `fmv_2018`, `isin`, `exchange`) already exists on `models.Asset`, and dynamic fundamentals/statements are cached in `CacheClient` (Redis / DiskCache).
- **Part 5 (User-Uploaded Screener / Trendlyne Excel):** Add `asset_financial_statements` table via Alembic migration:
  - Columns: `id` (GUID PK), `asset_id` (FK `assets.id`), `user_id` (FK `users.id`), `source` (`"SCREENER_EXCEL"` | `"TRENDLYNE_EXCEL"`), `period_type` (`"ANNUAL"` | `"QUARTERLY"`), `period_end_date` (Date), `statement_type` (`"PNL"` | `"BALANCE_SHEET"` | `"CASH_FLOW"` | `"RATIOS"` | `"SHAREHOLDING"`), `data_json` (JSONB/JSON canonical metrics), `unit` (`"INR_CR"` | `"RAW"`), `created_at`, `updated_at`.
  - Unique constraint on `(asset_id, user_id, source, period_type, period_end_date, statement_type)`.

### 5.2. SQLite Encryption & Security Review
- **Are any new encrypted columns needed?** **No.**
  - Market quotes, historical prices, P/E ratios, company descriptions, and corporate financial statements are **public corporate/market data** (non-PII, non-secret). Encrypting them in SQLite would add unnecessary CPU overhead on Android/Desktop with zero security benefit.
  - **User-uploaded Excel rows** in `asset_financial_statements` are scoped by `user_id` so one user's uploaded files are never visible to other users in multi-user Server Mode.
  - **User-sensitive data** shown in `AssetPositionCard` (`quantity`, `invested_amount`, `transactions`) is derived from existing `transactions` / `portfolios` tables, which are already protected by tenant isolation (`portfolio.user_id == current_user.id`) and desktop/Android local storage protections.
- **Security Controls:**
  - Strict `current_user.id` filtering when computing `user_position` (never leak another user's holdings in multi-user Server Mode).
  - Return `404 Not Found` for invalid/non-existent `asset_id` UUIDs.
  - Respect **Privacy Mode** (`usePrivacy()`) on `AssetPositionCard` so monetary values and quantities are masked (`••••••`) when Privacy Mode is enabled.

---

## 6. UX Design & Mobile-Friendly UI

### 6.1. Desktop & Mobile Layout
- **Responsive Grid:** Single-column vertical stack on mobile (`< 768px`: Header -> Price Chart -> User Position -> Key Metrics -> About -> News); 2-column asymmetric layout on desktop (`lg:grid-cols-3`).
- **Timeframe Selector:** Horizontally scrollable pill bar (`1M`, `3M`, `6M`, `1Y`, `3Y`, `5Y`, `ALL`) with minimum `44px` touch targets on mobile.
- **Chart Interaction:** Responsive `Recharts` container (`ResponsiveContainer width="100%" height={300}` on desktop, `240` on mobile) with touch-friendly tooltip and clear positive/negative trend color (`emerald-500` / `rose-500`).
- **52-Week Range Bar:** Visual horizontal progress bar showing where `current_price` sits between `52W Low` and `52W High`.
- **Dark Mode & States:** Full Tailwind `dark:` class support; skeleton loaders for chart & metrics; graceful empty states when fundamentals or news are unavailable (e.g., thinly traded SME stocks, Mutual Funds, or Bonds/FDs).

### 6.2. Android / Capacitor Compatibility
- Back button in page header + Android hardware back button compatibility via React Router history (`navigate(-1)` with fallback to `/portfolios`).
- No hover-only interactions (e.g., use click/tap for "Read more" and tooltip inspection).

---

## 7. Android-Compatible Python Libraries

- **Zero new Python dependencies required.**
- All backend logic uses libraries already present and verified in the Android embedded Python environment:
  - `yfinance`, `requests`/`urllib`, `DiskCache`, `SQLAlchemy`, `FastAPI`, `app.utils.pydantic_compat.model_validate` (for Pydantic v1 on Android vs Pydantic v2 on Server/Desktop).
- **Avoid:** Do not introduce `lxml`-only scrapers, `playwright`, `selenium`, or C-extension-heavy libraries that fail cross-compilation on Android ARM64.

---

## 8. Test Plan (Corner Cases, Manual Testing & Automation)

### 8.1. Corner Cases to Cover
1. **Non-existent `asset_id` / malformed UUID:** Returns `404` / `422` cleanly without 500 error.
2. **Asset not held by user (`total_quantity == 0`):** `user_position` returns `null` / zeroed state; `AssetPositionCard` is hidden or shows "Not in your portfolios" without error.
3. **Multi-user isolation (Server Mode):** User A's `GET /assets/{id}/detail` must NEVER include User B's holdings/quantities in `user_position`.
4. **External provider timeout / missing fundamentals:** If `yfinance.info` fails or returns `{}` (common for delisted/SME/unlisted assets), endpoint still returns `200 OK` with core `Asset` fields and `fundamentals: null`.
5. **Mutual Funds / Bonds / FDs:**
   - Mutual Funds show AMFI NAV history and scheme category instead of P/E or Volume.
   - Bonds/FDs/PPF show graceful "Price history not applicable for fixed-income instruments" state without crashing chart rendering.
6. **Foreign currency assets (USD):** Currency symbol (`$` vs `₹`) rendered accurately on quote, 52W range, and chart axis; `user_position` shows INR consolidated value consistently with Holdings Table.
7. **Privacy Mode enabled:** `AssetPositionCard` masks quantities, invested amount, current value, and P&L.
8. **Empty price history for short range (e.g., `1M` on weekend/holiday):** Falls back cleanly without `NaN` period return.

### 8.2. Automated Test Matrix

| Layer | File | Test Cases |
| :--- | :--- | :--- |
| **Backend (API & Integration)** | `backend/app/tests/api/v1/test_asset_detail.py` | - `GET /assets/{id}/detail` for Equity (mocked quote + fundamentals + news)<br>- `GET /assets/{id}/detail` for Mutual Fund (AMFI routing)<br>- `GET /assets/{id}/detail` when `yfinance` fails (graceful fallback)<br>- `GET /assets/{id}/history` across `1M`, `1Y`, `ALL` & cache hit verification<br>- Multi-user tenant isolation on `user_position`<br>- `404` for unknown `asset_id` & `401` for unauthenticated request |
| **Frontend (Unit / RTL)** | `frontend/src/__tests__/pages/AssetDetailPage.test.tsx` | - Renders loading skeleton, then asset header, metrics, 52W range, and chart<br>- Timeframe toggle (`1M` -> `1Y`) triggers history API call<br>- Privacy Mode masks `AssetPositionCard` values<br>- Watchlist toggle calls watchlist API<br>- Graceful empty state when fundamentals/news are empty |
| **E2E (Playwright)** | `e2e/tests/asset-detail.spec.ts` | - Navigate from Holdings Table / Watchlist -> `/assets/:assetId`<br>- Verify chart, key metrics card, and timeframe switching<br>- Verify mobile viewport (`375x812`) renders without horizontal overflow |

### 8.3. Manual Testing Checklist
- [ ] Verify desktop browser (Chrome/Firefox) in both **Light** and **Dark** modes.
- [ ] Verify **Mobile** responsive layout (`375px` width) and touch interaction on chart & timeframe pills.
- [ ] Verify **Privacy Mode** toggle masks position values on `/assets/:assetId`.
- [ ] Verify **Android APK** build loads `/assets/:assetId` without Pydantic v1 errors or missing dependency crashes.

---

## 9. Files & APIs Summary

### Backend
- **Create:** `backend/app/schemas/asset_detail.py` (or extend `backend/app/schemas/asset.py`)
- **Update:** `backend/app/services/providers/yfinance_provider.py` (`get_asset_fundamentals`)
- **Update:** `backend/app/services/providers/amfi_provider.py` (MF metadata/returns helper)
- **Update:** `backend/app/services/financial_data_service.py` (`get_asset_fundamentals`)
- **Update:** `backend/app/api/v1/endpoints/assets.py` (`GET /{asset_id}/detail`, `GET /{asset_id}/history`)
- **Create:** `backend/app/tests/api/v1/test_asset_detail.py`

### Frontend
- **Create:** `frontend/src/services/assetApi.ts`
- **Create:** `frontend/src/pages/AssetDetailPage.tsx`
- **Create:** `frontend/src/components/Assets/AssetPriceChart.tsx`
- **Create:** `frontend/src/components/Assets/AssetMetricsCard.tsx`
- **Create:** `frontend/src/components/Assets/AssetPositionCard.tsx`
- **Create:** `frontend/src/components/Assets/AssetNewsSection.tsx`
- **Update:** `frontend/src/App.tsx` (add `/assets/:assetId` route)
- **Update:** `frontend/src/components/Portfolio/HoldingsTable.tsx`, `frontend/src/components/Watchlists/WatchlistTable.tsx`, `frontend/src/components/Research/ResearchIntelligenceFeed.tsx` (clickable links)
- **Create:** `frontend/src/__tests__/pages/AssetDetailPage.test.tsx`
- **Create:** `e2e/tests/asset-detail.spec.ts`

---

## 10. Documentation Update Checklist (Required Before Commit)

- [ ] `README.md`: Mention Asset Detail Pages in feature highlights (if applicable).
- [ ] `docs/code_flow_guide.md`: Document `/assets/{asset_id}/detail` & `/history` data flow and caching.
- [ ] `docs/ui_ux_design.md` / `docs/architecture.md`: Document `/assets/:assetId` route and component structure.
- [ ] `docs/requirements.md`: Update `FR8.3` status from `📝 Planned` to `✅ Implemented` once complete.
- [ ] `docs/troubleshooting.md`: Add note on Yahoo Finance `.info` rate limits / 6h cache TTL if fundamentals appear stale or unavailable.
- [ ] `docs/workflow_history.md`: Add detailed implementation & verification entry.
- [ ] `docs/project_handoff_summary.md`: Update current project status and test counts.
