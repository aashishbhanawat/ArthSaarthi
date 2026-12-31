# FR7.1.12: Inbound Email Watcher for Bank/CC Statements, Contract Notes & Transaction Alerts

**Reference:** [docs/requirements.md](requirements.md) (`FR7.1` Automated Import, `FR7.2` File Format Support)
**GitHub Issue:** `#659` | **Pull Request:** `#664` | **Target Release:** `v1.6.0`

---

## 1. Phased Breakdown (Smaller Parts)
1. **Phase 1 — Core Connections, Providers & Alert Parsing:**
   - `email_connections` & `inbound_email_events` schema + Alembic migrations (`t20a1b2c3d4e`, `u21b2c3d4e5f`).
   - Provider presets & setup guides (Gmail, Yahoo, Outlook `XOAUTH2`, iCloud, Zoho, Fastmail, Rediffmail, Proton Mail Bridge, Auto-Forwarding, Custom IMAP).
   - HTML-to-plain-text sanitization and Indian Bank/CC transaction alert parser.
2. **Phase 2 — In-Memory PDF Unlock & Statement Staging:**
   - In-memory PDF decryption (`io.BytesIO` + `pdfplumber`) with `NEEDS_PASSWORD` retry flow.
   - Automatic `ImportSession` staging for CAMS, MFCentral, KFintech, HDFC/ICICI/SBI FD & Bank Statements, Zerodha/ICICI Contract Note PDFs, NSE Trade Details & IPO Allotment PDFs, and multi-fund Zerodha Coin Allotment emails.
3. **Phase 3 — Lookback, Background Sync & Activity UI:**
   - Configurable `lookback_days` (`1–365`) with `SINCE` initial sync, oldest-first UID batching, per-message UID checkpointing, and `background=true` async sync.
   - One-click OAuth2 flow + `HashRouter` `?code=` bridge, **PDF / Settings** edit modal, and **Inbound Email Activity** category filter & pagination.

---

## 2. Backend & Frontend Responsibilities
- **Backend:**
  - Encrypt/decrypt IMAP passwords, OAuth2 client secrets/refresh tokens, and PDF unlock passwords via `encrypt_credential` / `decrypt_credential`.
  - Poll mailboxes incrementally via `imaplib.IMAP4_SSL` / `XOAUTH2`, scrub secrets from logs, parse attachments in memory, stage `ImportSession`s with `model_dump` JSON records, and schedule `inbound_email_sync` in APScheduler.
  - Scope `CRUDTransaction.create_with_portfolio` `SELL` holdings validation to `portfolio_id`.
- **Frontend:**
  - `/import/email` (`EmailConnectionsPage.tsx`) linked from `DataImportPage.tsx` (**Manage Email Import**).
  - Provider presets with setup deep-links/warnings, one-click OAuth2 connect (`HashRouter` bridge in `App.tsx`), **PDF / Settings** edit modal, inline Test/Sync status banner, and **Inbound Email Activity** table with category filter, pagination, **Review Import** links (`/import/:id/preview` and `/import/fd/:id/preview`), and **Unlock PDF** modal.

---

## 3. Test Plan (Unit, Corner Cases & Manual Testing)
- **Unit & API Cases (`test_inbound_email.py`):**
  1. HTML sanitization strips `<script>`/`<style>`/HTML tags cleanly.
  2. Indian Bank/CC alert regex extracts `bank_name`, `instrument`, `txn_type`, `amount`, `account_last4`, `merchant`, `available_balance`.
  3. Real-world classification covers HDFC/ICICI/SBI combined bank->FD statements, SBM `BANK_STATEMENT`, HDFC Regalia/Pixel Play & ICICI CC statements, NSDL CAS, Zerodha/ICICI contract note PDFs, NSE trade/IPO PDFs, and ignores `Statement of accounts for funds`.
  4. `unknown-8bit` RFC 2047 MIME headers decode without `LookupError`.
  5. Multi-fund Zerodha Coin Allotment email extracts all 4 MF allotments with NAV, units, and stamp duty.
  6. Connection CRUD encrypts secrets in DB and masks them in responses; `lookback_days` initial sync issues IMAP `SINCE`; OAuth2 authorize URL works for Gmail, Yahoo (`mail-r`), and Outlook.
  7. `test_transaction_validation.py` verifies `SELL` holdings validation.
- **Manual Testing Checklist:**
  - Connect Gmail via OAuth2 (`HashRouter` redirect back to `/import/email?code=...`).
  - Click **Test** and verify inline status banner displays mailbox message count.
  - Edit `lookback_days` / PDF passwords via **PDF / Settings** with re-scan checked, click **Sync Now**, and verify background sync populates **Inbound Email Activity**.
  - Filter by category, click **Review Import** on staged FD/MF/Contract Note sessions, and verify preview loads without auto-committing.

---

## 4. Automated Test Coverage
- **Backend:** `pytest app/tests/api/v1/test_inbound_email.py app/tests/api/v1/test_transaction_validation.py` on both PostgreSQL and Desktop SQLite+Encryption.
- **Migrations:** `alembic upgrade head && alembic downgrade -1 && alembic upgrade head` on clean PostgreSQL DB.
- **Frontend:** `npx tsc --noEmit` and `npx eslint` on `EmailConnectionsPage.tsx`, `DataImportPage.tsx`, and `App.tsx`.

---

## 5. UX & 10. Mobile-Friendly UI
- Responsive grid layouts (`grid-cols-1 md:grid-cols-3`, `flex-col sm:flex-row`) and `overflow-x-auto` activity table.
- Persistent inline status banner inside **Connected Mailboxes** for Test/Sync feedback.
- Direct provider security page links + warnings (Yahoo App Password / Outlook OAuth2 / Privacy-First Auto-Forwarding).

---

## 6. Database & SQLite/Desktop Encryption
- **`email_connections`:** `encrypted_password`, `encrypted_oauth_client_secret`, `encrypted_oauth_refresh_token`, and `encrypted_pdf_passwords` are encrypted at rest via `encrypt_credential` (Fernet/AES) using `KeyManager` in Desktop/SQLite mode and `SECRET_KEY` in Server mode.
- **`inbound_email_events`:** Unique constraint `uq_inbound_email_conn_msg_id` (`connection_id`, `message_id_header`) guarantees idempotency; raw email HTML bodies and unencrypted PDFs are never persisted in DB.

---

## 7. Documentation Updates
- [docs/FR7.1.12_inbound_email_watcher.md](FR7.1.12_inbound_email_watcher.md) (this FR)
- [docs/troubleshooting.md](troubleshooting.md) (Section 21: Gmail OAuth2 `400 Bad Request` / 7-day Testing token expiry)
- [docs/requirements.md](requirements.md) (`FR7.1.12`)
- [docs/workflow_history.md](workflow_history.md)
- [docs/project_handoff_summary.md](project_handoff_summary.md)

### OAuth2 Troubleshooting Note (Gmail `400 Bad Request`)
- If Gmail sync fails after 7 days with `Client error '400 Bad Request' for url 'https://oauth2.googleapis.com/token'`, the Google Cloud OAuth app is still in **Testing** mode (refresh tokens expire every 7 days). Re-authorize the connection in **Import → Email Import**, or set the OAuth consent screen to **In production (Publish App)** in Google Cloud Console. See [troubleshooting.md](troubleshooting.md#21-inbound-email-sync--oauth2-fails-with-400-bad-request-httpsoauth2googleapiscomtoken).

---

## 8. Data Sources Required
- User-connected **IMAP4_SSL / OAuth2 (XOAUTH2)** mailboxes (`imap.gmail.com`, `imap.mail.yahoo.com`, `outlook.office365.com`, `imap.mail.me.com`, `imap.zoho.in`, `imap.fastmail.com`, `imap.rediffmail.com`, Proton Mail Bridge, Custom IMAP).
- Google (`oauth2.googleapis.com`), Microsoft (`login.microsoftonline.com`), and Yahoo (`api.login.yahoo.com`) OAuth2 endpoints.

---

## 9. Files & APIs Created / Updated
- **Models & Migrations:** `backend/app/models/email_connection.py`, `backend/app/db/base.py`, `backend/app/models/__init__.py`, `backend/alembic/versions/t20a1b2c3d4e_add_email_connections_and_events.py`, `backend/alembic/versions/u21b2c3d4e5f_add_lookback_days_to_email_connections.py`.
- **Schemas & Services:** `backend/app/schemas/email_connection.py`, `backend/app/services/inbound_email/{__init__,providers,pdf_unlock,alert_parser,imap_poller}.py`, `backend/app/services/import_parsers/{contract_note_pdf_parser,parser_factory}.py`, `backend/app/tasks/{inbound_email_task,registry}.py`, `backend/app/crud/crud_transaction.py`.
- **API Endpoints (`/api/v1/email-connections/*`):** `GET /presets`, `GET /`, `POST /`, `PUT /{id}`, `DELETE /{id}`, `POST /{id}/test`, `POST /{id}/sync`, `GET /oauth/{provider}/authorize-url`, `POST /oauth/{provider}/callback`, `GET /events`, `POST /events/{event_id}/retry-pdf`.
- **Frontend:** `frontend/src/pages/Import/EmailConnectionsPage.tsx`, `frontend/src/pages/Import/DataImportPage.tsx`, `frontend/src/App.tsx`.

---

## 11. Android-Compatible Python Libraries
- Uses only Python standard library (`imaplib`, `email`, `io`, `re`, `html`, `json`) and existing Android-compatible dependencies already in `requirements.txt` (`pdfplumber`, `httpx`, `cryptography`, `pandas`, `pydantic`). Zero new binary/C-extension dependencies added.
