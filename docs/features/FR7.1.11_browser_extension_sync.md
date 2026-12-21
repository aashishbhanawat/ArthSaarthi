# Feature Plan: Lightweight Browser Extension for Incremental Multi-Portfolio Equity & MF Sync (FR7.1.11)

**Feature ID:** FR7.1.11  
**GitHub Issue:** [#652](https://github.com/aashishbhanawat/ArthSaarthi/issues/652)  
**Status:** 📝 Planned  
**Target Release:** v1.7.0  
**Parent Requirements:** FR7.1 (Automated Data Import), FR7.1.10 (Broker Direct Import)

---

## 1. Objective & Problem Statement

Frequent traders and mutual fund investors find it cumbersome to manually download CSV/Excel/PDF statements from their broker and upload them to ArthSaarthi after every trade. Existing direct broker APIs (`FR7.1.10`) also introduce friction because Indian brokers require daily 2FA/OAuth re-authentication and often charge API subscription fees or require manual API key creation.

**Goal:** Provide a **lightweight Manifest V3 browser extension** ("ArthSaarthi Sync") that exports Equity and Mutual Fund transactions directly from the user's already-logged-in broker web session into their ArthSaarthi instance in **1 click** — with **zero broker API keys**, **zero Google Cloud setup**, **zero third-party servers**, **incremental `last_synced_date` fetching**, and **per-transaction portfolio mapping**.

---

## 2. Security & Privacy Architecture

1. **Zero Broker Credentials Stored:** The user authenticates directly with their broker in their own browser. ArthSaarthi never asks for or stores broker passwords, PINs, TOTP secrets, or broker API keys.
2. **Strict Host Permissions (`manifest.json`):** No `<all_urls>` permission. Only explicitly allowlisted broker domains (e.g., `https://kite.zerodha.com/*`, `https://console.zerodha.com/*`, `https://coin.zerodha.com/*`, `https://groww.in/*`, `https://app.mfcentral.com/*`) and the user's configured ArthSaarthi server origin are permitted.
3. **Direct Browser $\rightarrow$ User's ArthSaarthi Server:** Extracted trade payloads are sent directly over HTTPS from the extension to the user's own ArthSaarthi backend using a **scoped, revocable Sync Token** (stored in `chrome.storage.local`). No intermediate relay server exists.
4. **User-Triggered Only:** Sync executes only when the user clicks **"Sync to ArthSaarthi"** in the extension popup (no aggressive background polling or scraping).

---

## 3. Core User Flows

### 3.1. Login Detection & Redirect Flow
1. User clicks the **ArthSaarthi Sync** extension icon.
2. **ArthSaarthi Auth Check:** If no valid Sync Token is linked, the popup shows **"Connect to ArthSaarthi"** $\rightarrow$ opens `/settings/sync-token` (or `/login?next=/settings/sync-token`) in ArthSaarthi, where 1 click generates and passes a scoped Sync Token back to the extension.
3. **Broker Session Check:** If the user is not on a supported broker tab or their broker session is logged out (`401` / login DOM detected), the popup shows **"Open [Broker] Login"** and opens/focuses the broker's login tab.
4. Once both sessions are active, the popup displays the incremental sync window and a **"Fetch & Preview Trades"** button.

### 3.2. Incremental Watermark Sync (`last_synced_date`)
- **Watermark Scope:** Stored on the backend per `(user_id, broker_name)` (so it works across different browsers/devices and across multiple portfolios fed by one broker account).
- **First-Time Sync:** When `last_synced_date` is `null`, defaults to **Last 30 Days** (with quick toggles for *Current FY* or *Custom Date Range*).
- **Subsequent Syncs (e.g., after 7+ days away):**
  - Automatically computes `from_date = last_synced_date - 2 days` (2-day overlap safety buffer for T+1 settlements or late-booked contract notes) and `to_date = today`.
  - Popup clearly communicates: *"Last synced 9 days ago (Dec 5) — Fetching Dec 3 to Dec 14"*.
- **Deduplication:** ArthSaarthi's `ImportSession` deduplicator filters out any already-imported transactions from the 2-day overlap window using `(broker_trade_id / order_id)` and `(date, symbol, type, quantity, price ±0.01)`.
- **Atomic Watermark Advance:** `last_synced_date` advances to `to_date` **only when the user commits** the `ImportSession` (abandoned or cancelled previews do not advance the watermark).

### 3.3. Per-Transaction Multi-Portfolio Mapping (1 Broker $\rightarrow$ N Portfolios)
Because a user commonly holds one Zerodha/Groww account mapped to multiple ArthSaarthi portfolios (e.g., *Long Term*, *Swing*, *Kids*):
- In the `ImportSessionPreview` table, **each transaction row** renders a **`Target Portfolio`** dropdown (instead of a single global portfolio for the entire batch).
- **Smart Auto-Suggestion:** If the asset (ISIN or ticker) is already held in one of the user's portfolios, that portfolio is pre-selected by default on the row.
- **Bulk Assign Action:** Users can select multiple rows (or filter by asset/type) and click **"Assign Selected to Portfolio..."** to map large batches in 2 clicks.
- **Multi-Portfolio Commit:** `POST /api/v1/import-sessions/{session_id}/commit` validates ownership of every row's `portfolio_id` (strict tenant isolation) and inserts each transaction into its respective portfolio.

---

## 4. Asset Class & Broker Adapter Scope

| Asset Class | Supported Platforms | Notes |
| :--- | :--- | :--- |
| **Equities / ETFs** | **Phase 1:** Zerodha Kite/Console, Groww<br>**Phase 2:** Upstox, Angel One, ICICI Direct | Fetches executed equity tradebook (`buy`/`sell`, qty, price, trade date, exchange, order/trade ID, ISIN). |
| **Mutual Funds** | **Phase 1:** Zerodha Coin, Groww MF<br>**Phase 2:** **MFCentral (`app.mfcentral.com`)**, Kuvera | Fetches MF purchases, SIPs, redemptions, and switches; MFCentral covers all CAMS + KFintech folios under one login. |
| **Fixed Deposits (FDs)** | **Out of Scope for Extension** | Bank netbanking portals enforce strict timeouts, CAPTCHAs, and anti-bot frames. FDs continue to use **FD Bank Statement Import (`FR7.2.1`)** (and optional future email FD advice parsing). |

---

## 5. Backend, Extension & Frontend Implementation Plan

### 5.1. Database Changes (`backend/app/models/`, Alembic)
1. **`extension_sync_watermarks` table:**
   - `id` (UUID PK), `user_id` (FK `users.id`), `broker_name` (String, e.g. `zerodha_kite`, `zerodha_coin`, `groww`, `mfcentral`), `last_synced_date` (Date, nullable), `last_synced_at` (DateTime TZ), `updated_at` (DateTime TZ). Unique constraint on `(user_id, broker_name)`.
2. **`user_sync_tokens` table (or scoped `api_tokens`):**
   - `id` (UUID PK), `user_id` (FK `users.id`), `name` (String, e.g. `"Chrome Extension - Work Laptop"`), `token_hash` (SHA-256 hash, never plaintext), `scope` (`"import:write"`), `last_used_at`, `expires_at`, `revoked_at`.
   - SQLite & PostgreSQL compatible; no new sensitive column encryption needed since tokens are one-way hashed (like passwords/reset tokens).

### 5.2. Backend API Endpoints (`backend/app/api/v1/endpoints/`)
- `POST /api/v1/auth/sync-tokens` / `GET /api/v1/auth/sync-tokens` / `DELETE /api/v1/auth/sync-tokens/{id}`: Manage scoped extension Sync Tokens from ArthSaarthi UI.
- `GET /api/v1/import/extension/status?broker_name=...`: Returns `last_synced_date`, recommended `from_date` (`last_synced_date - 2d`), `to_date` (`today`), user's `portfolios` list, and existing `(isin/ticker -> portfolio_id)` holding hints.
- `POST /api/v1/import/extension/sync`: Accepts normalized transactions from the extension, creates an `ImportSession` (`source="extension_<broker>"`), runs duplicate detection + holding-based portfolio auto-suggestion, and returns `session_id` + preview URL (`/import?session_id=...`).
- Update `POST /api/v1/import-sessions/{id}/commit`: Accept per-row `portfolio_id` overrides, verify tenant ownership for every portfolio, commit transactions, and atomically update `extension_sync_watermarks.last_synced_date`.

### 5.3. Browser Extension (`extension/` Workspace — Manifest V3 + TypeScript)
- `manifest.json`: MV3, `storage`, `activeTab`, allowlisted broker host permissions.
- `src/adapters/`: Modular adapter interface (`detectSession()`, `fetchTrades(fromDate, toDate)`):
  - `zerodhaConsoleAdapter.ts`, `zerodhaCoinAdapter.ts`, `growwAdapter.ts`, `mfcentralAdapter.ts`.
- `src/popup/`: Lightweight UI showing ArthSaarthi connection state, broker login state, last sync date, date range override, and **"Sync & Open Review"** action.

### 5.4. Frontend UI Updates (`frontend/src/`)
- **`ImportSessionPreview.tsx`:** Add per-row **`Target Portfolio`** dropdown + **"Bulk Assign Selected to Portfolio"** toolbar.
- **`SettingsPage` / `ImportPage`:** Add **"Browser Extension & Sync Tokens"** management card (1-click *"Link Extension"*, view/revoke active device tokens, view last sync dates per broker).

---

## 6. Testing Plan

### 6.1. Backend (`pytest` on PostgreSQL & SQLite)
- Scoped Sync Token creation, hash verification, revocation, and rejection on non-import endpoints.
- Watermark lifecycle: `null` -> 30-day default -> `last_synced_date - 2d` overlap -> duplicate filtering -> watermark only advances on commit (not on preview/cancel).
- Multi-portfolio commit & tenant isolation: verify User A cannot assign a transaction row to User B's `portfolio_id` (`403`/`404`).

### 6.2. Extension & Frontend (`Jest` / `Vitest`)
- Unit tests for each broker adapter mocking broker JSON/CSV payloads into normalized ArthSaarthi trade objects.
- `ImportSessionPreview` tests for per-row portfolio selection, holding-based default suggestion, and bulk portfolio assignment.

### 6.3. E2E (`Playwright`)
- Mock extension `POST /api/v1/import/extension/sync` payload -> navigate to `/import?session_id=...` -> map 2 rows to 2 different portfolios -> commit -> verify transactions land in their respective portfolios and `last_synced_date` updates.

---

## 7. Deployment Mode Compatibility

| Mode | Browser Extension Support | How It Works / Fallback |
| :--- | :--- | :--- |
| **Server Mode (Docker / Self-Hosted)** | ✅ **Full Support** | Extension on the user's desktop/laptop browser pushes directly to `https://<server-url>/api/v1/import/extension/sync`. |
| **Desktop Mode (Local Backend)** | ✅ **Full Support** | Extension on Chrome/Edge/Brave on the same PC targets `http://127.0.0.1:<port>` (localhost) using the same Sync Token & CORS allowlist. |
| **Android Mode (Standalone APK)** | ⚠️ **Not Applicable (Chrome Android Limitation)** | Mobile Chrome/System WebView does not support Manifest V3 browser extensions. Android users continue using **Statement/CSV/PDF Upload**, **Direct Broker API (`FR7.1.10`)**, and future **Android Share-Sheet / Auto-Forward Email Import**. *(If Android connects to a self-hosted Server Mode backend, syncing from any desktop browser updates Android immediately.)* |

