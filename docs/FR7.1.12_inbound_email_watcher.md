# FR7.1.12: Inbound Email Watcher for Bank/CC Statements & Transaction Alerts

**Reference:** [docs/requirements.md](requirements.md) (`FR7.1` Automated Import, `FR7.2` File Format Support)
**GitHub Issue:** `#659`
**Target Release:** `v1.6.0`

---

## 1. Objective
Enable ArthSaarthi users to automatically ingest financial emails—specifically **Bank Statements**, **Credit Card Statements**, **Bank/Credit Card Transaction Alerts**, **FD Statements**, and **CAS / Broker Contract Notes**—either by connecting an existing email account via **IMAP4_SSL / OAuth2 (XOAUTH2)** or by using a **privacy-first auto-forwarding mailbox** where only financial emails are forwarded.

---

## 2. Supported Email Providers & Authentication
1. **Gmail (`imap.gmail.com:993`)**: App Password (requires 2-Step Verification) or user-configured Google OAuth2 (`XOAUTH2`).
2. **Yahoo Mail (`imap.mail.yahoo.com:993`)**: App Password (with warning that Yahoo may restrict App Password availability on some accounts).
3. **Outlook / Hotmail / Microsoft 365 (`outlook.office365.com:993`)**: Microsoft OAuth2 (`XOAUTH2`) via user-configured Azure/Entra App Registration (basic IMAP password auth is deprecated for personal Outlook/Hotmail).
4. **iCloud Mail (`imap.mail.me.com:993`)**: App-Specific Password.
5. **Zoho Mail (`imap.zoho.in:993` / `imap.zoho.com:993`)**: App-Specific Password.
6. **Fastmail (`imap.fastmail.com:993`)**, **Rediffmail (`imap.rediffmail.com:993`)**, **Proton Mail Bridge (`127.0.0.1:1143`)**, and **Custom IMAP**.
7. **Privacy-First Auto-Forwarding Mailbox**: Dedicated secondary/alias IMAP mailbox where users forward only bank/broker/CC emails, avoiding personal inbox access.

---

## 3. Functional Requirements
1. **Encrypted Credential Storage (`FR7.1.12.1`)**:
   - Store IMAP passwords, OAuth2 client secrets/refresh tokens, and PDF decryption passwords (PAN/DOB/custom) encrypted at rest using `encrypt_credential` (`KeyManager` / Fernet).
   - Never return decrypted secrets in API responses or log them in application/error logs.
2. **Incremental Idempotent Polling (`FR7.1.12.2`)**:
   - Track IMAP `UID` watermark (`last_seen_uid`) per connection and deduplicate by `(connection_id, message_id_header)` so emails are never processed twice.
   - Run via APScheduler background task (`inbound_email_sync`) and support manual **Sync Now** and **Test Connection** actions.
3. **In-Memory PDF Unlock & Statement Routing (`FR7.1.12.3`)**:
   - Decrypt password-protected PDF attachments strictly in memory (`io.BytesIO`) using `pdfplumber` / `pypdfium2` against the user's encrypted password list; never write unencrypted PDFs to disk.
   - Route recognized statements (CAMS, KFintech, MFCentral, HDFC/ICICI/SBI FD, Zerodha/ICICI tradebooks) into `ImportSession` for user preview & commit.
   - Flag locked PDFs whose password does not match as `NEEDS_PASSWORD` so the user can supply a password and retry.
4. **Transaction Alert & Statement Parsing (`FR7.1.12.4`)**:
   - Parse Indian Bank and Credit Card transaction alert emails (HDFC, ICICI, SBI, Axis, Kotak, Amex, etc.) to extract `txn_type` (`DEBIT`/`CREDIT`), `amount`, `currency`, `account_last4`/`card_last4`, `merchant`, `txn_date`, and `available_balance`.
   - Strip all HTML/scripts from email bodies (plain-text parsing only; never render raw email HTML in the frontend).
5. **User Interface (`FR7.1.12.5`)**:
   - Provide a dedicated **Email Sync / Auto-Import** management view linked from Data Import, with provider presets, deep-links to App Password / OAuth2 setup pages, encrypted PDF password management, connection testing, manual sync, and an **Inbound Email Activity** table showing parsed alerts and staged `ImportSession` links.

---

## 4. Security & Privacy Guardrails
- All credentials encrypted at rest (`KeyManager` / Fernet).
- Logs scrub passwords, OAuth tokens, PDF passwords, and raw email bodies.
- No raw HTML email rendering in frontend (XSS prevention).
- In-memory PDF decryption only (`io.BytesIO`).
