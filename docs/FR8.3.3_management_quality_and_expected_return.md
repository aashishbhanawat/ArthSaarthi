# FR8.3 Phase 3: Management Quality Checklist & Expected Return Model (`#650`)

## 1. Phased Breakdown
1. **Phase 3A — Management Quality & Governance Checklist (`Forensics & Quality` Tab):**
   - Tracks the 6 Screener / Annual Report governance items not yet automated in `#646`:
     1. **MD/CEO Remuneration ÷ PAT** (Threshold: `≤ 3.0%` PASS, `3.0%–5.0%` WARN, `> 5.0%` FAIL)
     2. **Board Independence %** (Threshold: `≥ 50%` Independent Directors PASS, `33%–49%` WARN, `< 33%` FAIL)
     3. **Audit Firm Quality** (`Big 4 / Reputed National` = PASS, `Mid-Tier / Regional` = WARN, `Frequent Auditor Change / Qualified Opinion` = FAIL)
     4. **Related Party Transactions (RPT) % of Sales** (Threshold: `≤ 5.0%` PASS, `5.0%–10.0%` WARN, `> 10.0%` FAIL)
     5. **Contingent Liabilities ÷ Net Worth** (Threshold: `≤ 25.0%` PASS, `25.0%–50.0%` WARN, `> 50.0%` FAIL)
     6. **Subsidiaries Count & AGM Quality** (structured count + qualitative AGM/governance rating & notes)
   - Auto-populates denominators (`PAT`, `Sales / Revenue`, `Net Worth`) from existing `AssetFinancialStatements` when available, computes pass/warn/fail badges + overall **Governance Score (0–100)**, and persists user-entered Annual Report values per `(user_id, asset_id)`.
2. **Phase 3B — Expected Return Model `[ANNUAL]` (`Valuation` Tab):**
   - Projects **N-year annualized expected return (%)** from:
     - **Starting Valuation:** Current Price $P_0$, TTM EPS $\text{EPS}_0$, Current P/E ($P_0 / \text{EPS}_0$)
     - **Drivers:** Projected EPS CAGR ($g_{\text{EPS}}$, auto-seeded from `_estimate_eps_cagr`), Dividend Yield ($y_{\text{div}}$, auto-seeded from fundamentals), Horizon ($N \in [1, 10]$ years, default `5`), Target Exit P/E ($PE_{\text{exit}}$, auto-seeded from 5Y Median/Current P/E)
   - **Formula:**
     $$\text{EPS}_N = \text{EPS}_0 \times (1 + g_{\text{EPS}})^N, \qquad P_N = \text{EPS}_N \times PE_{\text{exit}}$$
     $$\text{Price Return CAGR} = \left(\frac{P_N}{P_0}\right)^{1/N} - 1, \qquad \text{Total Expected Return (p.a.)} \approx \left[\left(\frac{P_N}{P_0}\right)^{1/N} - 1\right] + y_{\text{div}}$$
   - **Signal Badges:** `≥ 15%` = **Attractive (Green)**, `10%–14.9%` = **Reasonable (Amber)**, `< 10%` = **Unattractive (Red)**.
   - Decomposes Total Expected Return into **EPS Growth Contribution**, **Multiple Re-rating / De-rating Contribution**, and **Dividend Yield Contribution**, plus persists user assumptions per `(user_id, asset_id)`.

---

## 2. Backend & Frontend Scope

### Backend
- **Database (`AssetValuation` + Alembic):** Add two nullable JSON columns to `asset_valuations`: `management_quality_json` and `expected_return_json`.
- **Schemas (`backend/app/schemas/asset_detail.py`):**
  - `ManagementQualityChecklistInput` / `ManagementQualityItem` / `ManagementQualityChecklistResponse`
  - `ExpectedReturnInput` / `ExpectedReturnResponse` (with decomposition + signal)
- **Services (`backend/app/services/forensics_service.py`, `valuation_service.py`):**
  - `evaluate_management_quality(...)` computing ratios from stored inputs + financial statement denominators (`PAT`, `Revenue`, `Net Worth`).
  - `compute_expected_return(...)` computing N-year terminal EPS, exit price, total annualized return, and 3-driver attribution (auto-seeded from `fundamentals` & `financials` when user overrides are absent).
- **API (`backend/app/api/v1/endpoints/assets.py`):**
  - `GET /api/v1/assets/{asset_id}/management-quality`
  - `PUT /api/v1/assets/{asset_id}/management-quality`
  - `GET /api/v1/assets/{asset_id}/expected-return`
  - `PUT /api/v1/assets/{asset_id}/expected-return` (recalculates & persists assumptions)

### Frontend
- **`frontend/src/types/asset.ts` & `frontend/src/services/assetApi.ts`:** TypeScript types and API helpers for Management Quality & Expected Return.
- **`frontend/src/components/Assets/AssetForensicsTab.tsx`:** Add **Management Quality & Governance Checklist (Annual Report)** section with auto-filled denominators, status badges (`PASS`/`WARN`/`FAIL`/`MISSING`), Governance Score pill, and inline edit/save form.
- **`frontend/src/components/Assets/AssetValuationCard.tsx`:** Add **Expected Return Model `[ANNUAL]`** card/section with interactive `Horizon (Years)`, `EPS Growth (%)`, `Dividend Yield (%)`, `Target Exit P/E` inputs, return attribution breakdown bar/pills, and `Attractive / Reasonable / Unattractive` signal badge + Save Assumptions.

---

## 3. Test Plan & Corner Cases
- **Corner Cases:**
  1. **Zero or Negative PAT / EPS / Net Worth:** Guard against division by zero; show `"N/A (Negative/Zero PAT)"` or `"N/A (Zero EPS)"` and return clean `422` or `MISSING` status instead of `ZeroDivisionError`.
  2. **Missing Financial Statements:** Allow manual entry of `remuneration_pct_pat` / `contingent_liab_pct_nw` / `rpt_pct_sales` directly even if automated statements are incomplete.
  3. **Extreme Exit P/E or Horizon:** Bound `horizon_years` `[1, 15]`, `target_exit_pe` `[1, 150]`, `eps_cagr_pct` `[-50, 100]`, `dividend_yield_pct` `[0, 30]`.
  4. **Unauthenticated / Cross-User Isolation:** Ensure `401` when unauthenticated and per-`user_id` isolation on `asset_valuations`.
  5. **Mobile UI:** Responsive 1-column stack on `<640px` viewports, no horizontal table overflow.

---

## 4. Automated Tests
- **Backend (`backend/app/tests/api/v1/test_asset_phase3.py`):**
  - Test `GET`/`PUT /api/v1/assets/{id}/management-quality` (PASS/WARN/FAIL thresholds, governance score, denominator calculation from financials, negative-PAT guard, persistence).
  - Test `GET`/`PUT /api/v1/assets/{id}/expected-return` (Attractive `>= 15%`, Reasonable `>= 10%`, Unattractive `< 10%`, zero/negative EPS edge case, persistence).
  - Verified on both **PostgreSQL** and **Desktop SQLite+Encryption**, plus **Alembic `upgrade`/`downgrade`/`upgrade`**.
- **Frontend:** `npx tsc --noEmit` and `npx eslint` on modified files.

---

## 5. UX
- Integrated directly into existing **Forensics & Quality** and **Valuation** tabs on `AssetDetailPage` (no extra top-level tab clutter).
- Clean status color coding (`emerald` = Pass / Attractive, `amber` = Warn / Reasonable, `red` = Fail / Unattractive, `slate` = Pending Annual Report Input).

---

## 6. DB & Security
- **Migration:** Add `management_quality_json` (`JSON`, nullable) and `expected_return_json` (`JSON`, nullable) to `asset_valuations`.
- **Encryption:** Not required — stores only public company governance ratios and user valuation assumptions (no PII, credentials, or financial account numbers).

---

## 7. Documentation Checklist
- `docs/FR8.3.3_management_quality_and_expected_return.md` (this FR)
- `docs/requirements.md` (`FR8.3` Phase 3 status)
- `docs/workflow_history.md`
- `docs/project_handoff_summary.md`

---

## 8. Data Sources
- **Automated (Existing DB/Providers):** `AssetFinancialStatements` (`net_profit`, `revenue`, `net_worth`, `eps`), `AssetFundamentals` (`current_price`, `pe_ratio`, `dividend_yield`), `_estimate_eps_cagr`.
- **Manual / Annual Report (Persisted in DB):** MD/CEO Remuneration, Independent Directors %, Audit Firm Tier/Name, RPT Value/% of Sales, Contingent Liabilities, Subsidiary Count, AGM Quality Notes.

---

## 9. Files & APIs
- **Modified:** `backend/app/models/asset_valuation.py`, `backend/app/schemas/asset_detail.py`, `backend/app/services/forensics_service.py`, `backend/app/services/valuation_service.py`, `backend/app/api/v1/endpoints/assets.py`, `frontend/src/types/asset.ts`, `frontend/src/services/assetApi.ts`, `frontend/src/components/Assets/AssetForensicsTab.tsx`, `frontend/src/components/Assets/AssetValuationCard.tsx`.
- **Created:** Alembic migration for `asset_valuations` Phase 3 columns, `backend/app/tests/api/v1/test_asset_phase3.py`, `docs/FR8.3.3_management_quality_and_expected_return.md`.

---

## 10. Mobile-Friendly UI
- Uses Tailwind responsive grids (`grid-cols-1 sm:grid-cols-2 lg:grid-cols-3`) and full-width touch-friendly inputs/buttons.

---

## 11. Android-Compatible Python Library
- Pure Python stdlib (`math`, `decimal`, `typing`) + `pydantic` / `sqlalchemy` — zero native C-extension dependencies.
