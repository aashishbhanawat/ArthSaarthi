# Future Enhancements Backlog

This document tracks features and improvements identified during v1.0.0 development that are deferred to future releases.

## v1.1.0 (Near-term)

### Desktop App Improvements
- [ ] **Splash screen during initialization** - Show splash screen with progress bar while seeding completes, then show login (instead of banner approach)
- [ ] **Windows ARM64 native builds** - Currently uses x64 via emulation; native build would be faster
- [ ] **Auto-update mechanism** - Check for updates and prompt user to download new version
- [ ] **System tray integration** - Minimize to system tray instead of taskbar

### Asset Management
- [ ] **Manual asset creation** - Allow adding custom assets not in exchange lists
- [ ] **Asset data refresh scheduling** - Schedule automatic asset sync (e.g., weekly)
- [ ] **Incremental asset updates** - Only download changed assets instead of full sync

### User Experience
- [ ] **Dark mode** - System-wide dark theme toggle
- [ ] **Customizable dashboard widgets** - Drag-and-drop dashboard layout
- [ ] **Export to PDF/Excel** - Export reports and statements
- [ ] **Keyboard shortcuts** - Power-user keyboard navigation

---

## v1.2.0 (Medium-term)

### AI-Powered Features
- [ ] **Tax-loss harvesting suggestions** - Identify losses to offset gains
- [ ] **Portfolio rebalancing recommendations** - Alert when allocation drifts
- [ ] **Personalized daily digest** - AI-generated portfolio insights email

### Advanced Analytics
- [ ] **XIRR calculations** - Time-weighted return calculations
- [ ] **Benchmark comparisons** - Compare performance against indices
- [ ] **Tax reports** - Generate capital gains reports for filing

### Multi-Device Sync & Auto-Import Exploration (Post-FR7.1.11)
- [ ] **Auto-Forward Email Contract Note & CAS Watcher** — Dedicated import mailbox / IMAP poller where users set up a 1-time Gmail/Outlook forwarding filter for broker Contract Notes & CAMS/KFintech/NSDL/CDSL CAS PDFs (requires zero Google Cloud OAuth setup and zero access to personal inbox; unlocks PDFs using encrypted PAN/DOB password and routes into `ImportSession` with deduplication).
- [ ] **Bank FD Advice & Interest Certificate Email Parsing** — Parse bank FD creation/maturity/interest emails as a low-friction complement to `FR7.2.1` (since bank netbanking portals are out-of-scope for browser extension scraping due to CAPTCHAs/timeouts).
- [ ] **Additional Free Direct Broker APIs** — Add direct API adapters for Dhan (`dhanhq`), Upstox, and Angel One SmartAPI (TOTP-assisted session refresh) alongside Zerodha Kite & ICICI Breeze (`FR7.1.10`).
- [ ] **SEBI Account Aggregator (AA) / Sahamati Integration** — Consent-based periodic pulls for Demat, MF, and Bank FDs (relevant for a hosted SaaS tier with a licensed TSP/FIU partner).
- [ ] **Cloud sync option** - Opt-in sync between devices
- [ ] **Mobile app (read-only)** - View portfolio on mobile

---

## v2.0.0 (Long-term)

### Major Features
- [ ] **Multi-currency base support** - Base currency other than INR
- [ ] **International exchanges** - US stocks, ETFs, crypto
- [ ] **Bank account linking** - Import transactions automatically
- [ ] **Budget tracking** - Track expenses alongside investments

### Enterprise Features
- [ ] **Multi-tenant SaaS deployment** - Hosted version with subscriptions
- [ ] **Team/Family portfolios** - Shared portfolio management
- [ ] **Advisor mode** - Financial advisor view for multiple clients

---

## Known Issues to Address

### Performance
- [ ] Asset seeding takes 1-2 minutes on first run (38K+ assets)
- [ ] Large portfolio (1000+ transactions) may slow down

### Compatibility
- [ ] Linux ARM64 needs GLIBC 2.35+ (Ubuntu 22.04+, Raspberry Pi OS Bookworm)
- [ ] macOS requires Gatekeeper bypass (`xattr -cr`)

### Documentation
- [ ] Add video tutorials for common workflows
- [ ] Improve in-app help with contextual tips

---

## Completed Releases

### Completed in v1.3.0
- ✅ Goal Required Contribution Rate (Ordinary Annuity Monthly SIP)
- ✅ Goal Future Value Projections, Dynamic XIRR & Track Status ("On Track" / "Off Track")
- ✅ Upstox V3 Market Data Provider (0-cost unauthenticated historical candles & trading holidays)
- ✅ Grable & Lytton 13-Question Risk Scale & Asset Allocation Breakdown
- ✅ Android Background Daily Portfolio Snapshot via WorkManager (`SnapshotWorker.kt`)
- ✅ Strict Tenant Isolation & IDOR protections on Tax Reports, Goal Links, and PPF Accounts
- ✅ Immutability on system-generated PPF interest credits and multi-user ticker isolation

### Completed in v1.2.0 & v1.1.0
- ✅ Advanced Benchmarking with Hybrid Indices & Risk-Free Rate Overlay
- ✅ Dark mode theme support & Privacy Mode
- ✅ Fixed Income lifecycle tracking (matured FDs, RDs, PPF, Bonds)
- ✅ Bank Statement PDF Import (HDFC, ICICI, SBI) & Asset Alias Mapping
- ✅ Automated update check endpoint & background snapshot engine
- ✅ Multi-platform desktop builds & native Android app wrapper

### Completed in v1.0.0
- ✅ Multi-platform desktop builds (Windows, macOS Intel/ARM, Linux x64/ARM)
- ✅ SQLite WAL mode for concurrent access
- ✅ Background asset seeding (non-blocking)
- ✅ File-based logging (~/.arthsaarthi/logs/)
- ✅ Asset loading status banner
- ✅ In-app help system with bundled user guide
- ✅ ESPP/RSU tracking with cost basis
- ✅ Tax lot selection (FIFO, LIFO, Specific)
- ✅ Dividend/DRIP tracking
- ✅ Goal planning and watchlists
- ✅ Transaction history page with CRUD
- ✅ Data import from CSV
