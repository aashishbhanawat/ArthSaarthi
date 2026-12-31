# Project Handoff & Status Summary

**Last Updated:** 2026-12-31

## 1. Current Project Status

*   **Overall Status:** Release v1.6.0 Feature Development — Completed **Asset Detail Pages (`FR8.3` / [#87](https://github.com/aashishbhanawat/ArthSaarthi/issues/87), merged via [#643](https://github.com/aashishbhanawat/ArthSaarthi/pull/643))**, **Phase 1 Intrinsic Valuation Models ([#644](https://github.com/aashishbhanawat/ArthSaarthi/issues/644), merged via [#645](https://github.com/aashishbhanawat/ArthSaarthi/pull/645))**, **Phase 2 Expert Valuation & Forensics Workbench ([#646](https://github.com/aashishbhanawat/ArthSaarthi/issues/646), merged via [#651](https://github.com/aashishbhanawat/ArthSaarthi/pull/651))**, **Browser Extension Sync (`FR7.1.11` / [#652](https://github.com/aashishbhanawat/ArthSaarthi/issues/652), merged via [#654](https://github.com/aashishbhanawat/ArthSaarthi/pull/654))**, **Built-in Desktop Broker Sync ([#655](https://github.com/aashishbhanawat/ArthSaarthi/issues/655))**, **Auth & Email Flows ([#634](https://github.com/aashishbhanawat/ArthSaarthi/issues/634), [#635](https://github.com/aashishbhanawat/ArthSaarthi/issues/635), [#636](https://github.com/aashishbhanawat/ArthSaarthi/issues/636))**, **Admin Audit Log Viewer UI (`FR2.4` / [#637](https://github.com/aashishbhanawat/ArthSaarthi/issues/637), merged via [#661](https://github.com/aashishbhanawat/ArthSaarthi/pull/661))**, **Inbound Email Watcher (`FR7.1.12` / [#659](https://github.com/aashishbhanawat/ArthSaarthi/issues/659))**, **Portfolio Analysis, Risk-Return, PMPT & Convex Optimization (`FR6.8` / [#658](https://github.com/aashishbhanawat/ArthSaarthi/issues/658), merged via [#666](https://github.com/aashishbhanawat/ArthSaarthi/pull/666))**, and **FR8.3 Phase 3: Management Quality Checklist & Expected Return Model ([#650](https://github.com/aashishbhanawat/ArthSaarthi/issues/650))** on branch `feat/650-mgmt-quality-expected-return`.

**Latest Achievement:** Fixed DCF missing-capex handling (`CAPEX_UNAVAILABLE` + `capex_override`) and `yfinance` `financialCurrency` FX conversion (`asset_financials:v4`) on branch `fix/qa-v160-dcf-capex-yfinance-units`, alongside UI/Portfolio Analysis QA fixes ([#674](https://github.com/aashishbhanawat/ArthSaarthi/pull/674)). Previously merged **#631** (`/api/v1/dashboard/history` latency) via [#672](https://github.com/aashishbhanawat/ArthSaarthi/pull/672), **#629** (Live QA P2 fixes) via [#671](https://github.com/aashishbhanawat/ArthSaarthi/pull/671), **#63 (`FR6.1`: TWR & MWR)** via [#669](https://github.com/aashishbhanawat/ArthSaarthi/pull/669), and **#64 (`FR6.2`)** via [#668](https://github.com/aashishbhanawat/ArthSaarthi/pull/668).

## 2. Test Suite Status

*   **Backend Unit/Integration Tests (Postgres/Redis):** ✅ **Passing (All Concall & News tests verified, 11/11 passing)**
*   **Backend Integration Tests (Android/SQLite):** ✅ **Passing (All Concall & News tests verified)**
*   **Frontend Unit Tests (Vitest/Jest):** ✅ **222/222 Passing (58 Suites)**
*   **Frontend TypeScript Compilation:** ✅ **Zero Errors**
*   **Linters (Code Quality):** ✅ **Passing (0 Errors - Ruff & ESLint clean)**
*   **E2E Tests (Playwright):** ✅ **Locators updated and verified**

## Recent Stabilization & Refinement Efforts

*   **Security Hardening — Broker Logs, Diagnostic Script, & System Endpoints (Issues #601, #602, #603) (Updated 2026-11-25):**
    - **PII Log Removal (`broker_api_parser.py`, #601):** Removed full-item `logger.debug` dumps of raw Zerodha/ICICI holdings and trade payloads, keeping only key-name diagnostics.
    - **Production Guard (`inspect_icici_raw.py`, #602):** Added an `ENVIRONMENT=production` exit guard and developer-only warning header.
    - **Endpoint Auth (`system.py`, #603):** Protected `GET /api/v1/system/logs` and `POST /api/v1/system/snapshots/run-daily` with admin JWT authentication in server/desktop modes while preserving Android WorkManager local access (`DEPLOYMENT_MODE == "android"`).
    - **Verification:** Added `test_system_security.py`; 9/9 tests passing across security and broker parser suites.

*   **Yahoo Finance RSS, Broker Research Search, & PDF Transcript Priority (Issue #618 / PR #619) (Updated 2026-11-25):**
    - **Yahoo Finance RSS & Broker Research Search (`news_service.py`):** Added `fetch_yahoo_finance_rss()` (`.NS` batched feeds) and `fetch_broker_research_for_symbol()` targeting broker reports and target prices under `BROKER_REPORT`.
    - **Official PDF Priority (`news_service.py`, `news.py`):** Added `_link_pdf_transcript_to_audio_concalls()` and `_find_matching_pdf_transcript()` to auto-discover official exchange PDF transcripts, link them to audio concalls, invalidate stale `WHISPER_AUDIO` caches, and overwrite with PDF text.
    - **ASR & Theme Polish (`whisper_engine.py`, `concall_analyzer.py`):** Added `batch`/`3D batch` -> `PAT`, `24,800 and one crew` -> `24,801 crores`, `price realization of Google` -> `price realization of crude oil`, and pruned `#Going Pay`/`#Pay Rent`.
    - **Verification:** 34/34 backend tests passing.

*   **SQLAlchemy QueuePool Exhaustion & Concall Polling Deduplication Fix (Issue #618 / PR #619) (Updated 2026-11-25):**
    - **In-Flight Deduplication & `check_only` Polling (`news.py`, `market_news.py`, `newsApi.ts`, `ConcallAnalysisModal.tsx`):** Prevented 10s background polling from launching duplicate Faster-Whisper transcriptions using `_in_flight_concalls` + `check_only: true` (returns HTTP `409` while in progress).
    - **DB Connection Release & Pool Tuning (`news.py`, `session.py`):** Released Postgres DB connections before long-running Whisper/FinBERT execution and configured `pool_pre_ping=True`, `pool_size=15`, `max_overflow=30`, `pool_recycle=1800`.
    - **Log Hygiene (`whisper_engine.py`):** Silenced verbose `faster_whisper` DEBUG logs (`level=INFO`).
    - **Verification:** 34/34 backend tests passing; 4/4 frontend tests passing.

*   **Docker Build Dependency Conflict Resolution (`click` vs `huggingface-hub`) (Issue #618 / PR #619) (Updated 2026-11-25):**
    - **Dependency Resolution (`requirements.txt`):** Re-compiled requirements with `pip-compile` to resolve `ResolutionImpossible` conflict between `click==8.3.1` (from `typer`/`uvicorn`) and `huggingface-hub 2.4.0` (which requires `click >= 8.4.2`). Locked `click==8.5.1` and all transitive dependencies cleanly.
    - **Verification:** `docker compose build backend` succeeded with zero errors (`pms_backend:latest` image built); `docker compose up -d` healthy.

*   **Ground-Truth Concall Benchmark Harness & Phonetic Calibration (Issue #618 / PR #619) (Updated 2026-11-24):**
    - **Benchmark Harness (`benchmark_concall_pairs.py`):** Established an automated evaluation harness pairing 12 companies (Oil India, RVNL, Garden Reach Shipbuilders, Genus Power, John Cockerill, India Glycols, Kalpataru, Polycab, Inox Wind, ACE, Jupiter Wagons, Deepak Fertilisers) across official BSE/NSE statutory transcripts (11–23 pages) and Trendlyne audio.
    - **Acoustic Calibrations (`whisper_engine.py`):** Calibrated post-ASR regex normalizations for comma-separated numbers (`24,801 crew` -> `24,801 crores`), per-unit phrases (`"25.2 per hour"` -> `"25.2 crore"`), quarter phonetics (`crew to/two FY...` -> `Q2 FY...`), verb phonetics (`crew by X%` -> `grew by X%`), PAT mishearings (`part was X` -> `PAT was X`, `cash back of X` -> `cash PAT of X`), and consolidated PAT confusions (`"conesoly rated fact"` / `"consolidated fact"` -> `"consolidated PAT"`).
    - **Benchmark Results (All 12 Pairs Evaluated):** Achieved **83.3% Tone Gap Alert Concordance** (10/12 agreed on alert triggering) between ground-truth and Whisper transcripts, with Management Tone divergence constrained to **0.074** and Analyst Q&A divergence to **0.073**, an average **53.0% vocabulary Jaccard similarity**, and **42.0% financial metric recall** (up to 76.9% on John Cockerill).
    - **Verification:** 34/34 backend tests passing; 4/4 frontend tests passing.

*   **Proxy Timeout Background Polling & Oil India Phonetic Corrections (Issue #618 / PR #619) (Updated 2026-11-24):**
    - **Timeout UX & Background Polling (`ConcallAnalysisModal.tsx`):** Handled 504 proxy read timeouts with an informative amber progress banner, manual refresh button, and 10-second automatic polling until the backend finishes and saves the analysis.
    - **Phonetic & Acronym Corrections (`whisper_engine.py`):** Added mappings for `"crew"` -> `"crores"`, `"fact"` -> `"PAT"`, `"half yearly back"` -> `"half yearly PAT"`, and `"an hour loop"` -> `"NRL"`.
    - **Operator Filler Filtering (`concall_analyzer.py`):** Filtered operator hand-offs from risk flags and pruned oil/gas ASR theme artifacts.
    - **Verification:** 31/31 backend tests passing; 4/4 frontend tests passing.

*   **Resilient Audio Stream Downloading with Retry & DNS Fallback (Issue #618 / PR #619) (Updated 2026-11-24):**
    - **Audio Download Retries (`whisper_engine.py`):** Wrapped remote audio downloading in a 3-attempt exponential backoff retry loop with user-friendly error formatting to handle transient network drops.
    - **Container DNS Configuration (`docker-compose.yml`):** Added public DNS fallbacks (`8.8.8.8`, `1.1.1.1`) to `backend` service.
    - **Verification:** 31/31 backend tests passing.

*   **Whisper Financial Prompt Biasing & Post-ASR Phonetic Normalization (Issue #618 / PR #619) (Updated 2026-11-24):**
    - **Decoder Biasing (`whisper_engine.py`):** Added `FINANCIAL_WHISPER_PROMPT` containing Indian accounting & corporate terminology to prime Whisper's decoder beam search, preventing phonetic hallucinations at source.
    - **Post-ASR Normalization (`whisper_engine.py`):** Implemented `normalize_whisper_transcript` to correct Indian accent misrecognitions (`"corona"` -> `"crores"`, `"stop line"` -> `"top line"`, `"mental margin"` -> `"maintain margin"`, `"9.6 store"` -> `"9.6 crores"`) and collapse stuttered disfluencies.
    - **Risk Flag Sentiment Guard (`concall_analyzer.py`):** Prevented bullish guidance (`tone_score > 0.15`) from being categorized as cautionary remarks.
    - **Theme Tag Sanitization (`concall_analyzer.py`):** Excluded ASR spoken artifact bigrams (`#Per Row`, `#Higher Percent`) from discussion themes.
    - **Verification:** 31/31 backend tests passing; 3/3 frontend tests passing.

*   **Faster-Whisper On-Device Concall Audio Transcription (Issue #618 / PR #619) (Updated 2026-11-24):**
    - **faster-whisper Engine Integration (`whisper_engine.py`):** Replaced stubbed ONNX decoder with `faster-whisper` (CTranslate2 INT8 quantized on CPU). Leveraged bundled PyAV for native MP3/M4A audio decoding, completely eliminating the need for system `ffmpeg`.
    - **Model Management (`model_manager.py`):** Registered `faster_whisper` in model catalog, supported directory-based weights, and integrated `download_model` helper.
    - **Audio-Only Modal Workflow (`ConcallAnalysisModal.tsx`):** Enabled "Transcribe & Analyze Audio" button for audio-only podcasts, surfacing live transcription progress (`~1-2 min`) and on-device privacy guarantees.
    - **Verification:** 31/31 backend tests passing (`test_concall_analyzer.py`, `test_news.py`, `test_ml.py`); frontend Jest tests passing (100%); ESLint and Python clean.

*   **Audio-Only Button Guard & ffmpeg Dependency Visibility (Issue #618 / PR #619) (Updated 2026-11-24):**
    - **Disabled Analyze Button for Audio-Only (`ConcallAnalysisModal.tsx`):** Safely disabled the "Analyze with Edge Engine" button on audio-only concalls to prevent client error 400s, guiding users to "Listen Audio" or "Paste Custom Transcript".
    - **System Dependency Surfacing (`model_manager.py`, `ml.py`, `AIModelManagementCard.tsx`, `AIIntelligenceTab.tsx`):** Added `system_dependency` and `system_dependency_satisfied` to model management, displaying real-time detection of external binaries like `ffmpeg`.
    - **Verification:** 31/31 backend tests passing; 8/8 frontend Jest tests passing.

*   **Backend Logging Visibility & Uvicorn Stream Fix (Issue #618 / PR #619) (Updated 2026-11-24):**
    - **Alembic Logger Guard (`alembic/env.py`, `init_db.py`):** Prevented programmatic Alembic migrations from resetting the root logger level to `WARN` or disabling existing loggers (`disable_existing_loggers=False`, `configure_logger=False`).
    - **Live Access & Application Log Streaming (`main.py`, `entrypoint.sh`, `docker-compose.yml`):** Set `PYTHONUNBUFFERED=1`, configured `propagate=True` on `uvicorn.access` / `uvicorn.error`, and enabled `--access-log`.
    - **Detailed Concall Diagnostics (`news.py`):** Added explicit info and warning logging during concall analysis attempts and client rejections.
    - **Verification:** 50/50 backend pytest tests passing; live logs confirmed in running dev container.

*   **Whisper Mock Transcription Elimination, Audio-Only Guard & DB Purge (Issue #618 / PR #619) (Updated 2026-11-24):**
    - **Hardcoded Mock Elimination (`whisper_engine.py`):** Removed stubbed mock earnings sentences. Configured `is_available` to require `shutil.which("ffmpeg")` and full speech-to-text runtime before reporting true availability.
    - **Audio-Only 400 Guard (`news.py`):** When only an audio podcast link is present and no STT runtime is configured, returns HTTP 400 detailing that only audio is available and prompting the user to paste the transcript or read the statutory PDF filing.
    - **Retroactive DB Purge (`crud_news.py`):** `purge_noise_and_disambiguate()` automatically strips any mock `WHISPER_AUDIO` analyses from `metadata_json`.
    - **Modal UX Upgrade (`ConcallAnalysisModal.tsx`):** Clearly prompts the user when only an audio podcast is attached, offering direct "Listen Audio" and "Paste Transcript" actions.
    - **Verification:** 50/50 backend pytest tests passing; 6/6 frontend Jest tests passing.

*   **Result Title Variations & Date-Based Quarter Inference (Issue #618 / PR #619) (Updated 2026-11-24):**
    - **Result Auto-Classification:** Expanded result patterns to capture `"FINANCE RESULT"`, `"FOR THE QUARTER AND HALF YEAR ENDED"`, and `STATEMENT OF UNAUDITED/AUDITED RESULTS`.
    - **Date-Based Quarter Inference (`extract_quarter_from_text`):** Automatically maps statutory filing dates (e.g. `ENDED 30.09.2026` for Citurgia Biochemicals) to Indian fiscal quarters (`Q2 FY27`).
    - **Retroactive DB Upgrade (`crud_news.py`):** Automatically upgrades existing results disclosures in the database to `category = "RESULT"` with quarter and filing PDF links.
    - **Verification:** 29/29 backend pytest tests passing.

*   **News Tracker Noise Purge, Ticker Disambiguation (HGS, GICRE, VEDL) & Cross-Exchange Deduplication (Issue #618 / PR #619) (Updated 2026-11-24):**
    - **SEO / Tracker Page Noise Filter (`relevance_filter.py`):** Added `TRACKER_AND_SEO_PATTERNS` to drop automated quote pages from HDFC Sky, Upstox, Yahoo Finance, and Simply Wall St (`Share Price Today`, `stock price, news, quote and history`, `stock major holders`, `Stock Price & Chart`, etc.).
    - **Ticker Disambiguation & Industry Name Blacklist (`news_service.py`, `relevance_filter.py`):** Added `GENERIC_NAME_BLACKLIST` to prevent generic phrases ("General Insurance", "Life Insurance", "Oil and Gas") from corrupting company mappings. Disambiguated `GICRE` (preventing false ICICI Lombard matches), `HGS` (preventing SME `HGS (India)` matches), and `VEDL` (preventing `Vedanta Oil and Gas` matches).
    - **Cross-Exchange Deduplication (`crud_news.py`, `news_service.py`):** Harmonized BSE and NSE subject normalization, dropping duplicate statutory disclosures across exchanges (e.g. Bank of Baroda EGM notice).
    - **Targeted Search Query Refinement (`news_service.py`):** Upgraded targeted symbol queries from generic `"share price india"` to exact company name and business milestone searches.
    - **Verification:** 28/28 backend pytest tests passing; 6/6 frontend Jest tests passing.

*   **Exchange Deduplication, PDF Filing Link, Dividend Guard & Price Action Sentiment (Issue #618 / PR #619) (Updated 2026-11-24):**
    - **Exchange Announcement Deduplication (`news_service.py`, `crud_news.py`):** Added `is_xbrl_stub`, `extract_core_exchange_subject`, and `are_exchange_subjects_similar`. Redundant NSE/BSE `Para A-XBRL` machine stubs are dropped when a substantive transcript or formal announcement exists, and incoming substantive filings automatically supersede existing XBRL stubs.
    - **Read Filing PDF Link (`ResearchIntelligenceFeed.tsx`, `ConcallAnalysisModal.tsx`):** Added a direct "Read Filing PDF" link on feed cards and in the concall modal header whenever `metadata_json.transcript_url` or a direct PDF link is available.
    - **Dividend Guard on Editorial News (`news_service.py`):** Added an editorial yield filter to prevent screening/editorial articles (e.g. Livemint "5 energy stocks with attractive dividend yield") from being tagged as `action_type = "DIVIDEND"`. Guaranteed that automated portfolio corporate actions (`stock_engine.py`) run strictly from official exchange endpoints and are never affected by news tags.
    - **Price Movement Sentiment Engine (`sentiment_engine.py`):** Added deterministic price movement catalysts (`share price fall`, `shares plunge/slump/tank/crash`) so price drops evaluate as `NEGATIVE` rather than `NEUTRAL`.
    - **Verification:** 27/27 backend tests passing (`test_news_service.py` & `test_ml.py`); 6/6 frontend Jest tests passing.

*   **Announcement Classification for Results, Dividends & Major Changes (Issue #618 / PR #619) (Updated 2026-11-24):**
    - **Results & Quarter Auto-Classification:** Mapped exchange disclosures matching `financial results`, `quarterly results`, `investor presentation` to `category = "RESULT"`, extracting `quarter`.
    - **Corporate Action & Dividend Extraction (`news_service.py`):** Added `extract_corporate_metadata` extracting dividend per share, ex-date, record date, stock splits, bonuses, and buybacks.
    - **Governance & Change Tags:** Tagged leadership changes (`MANAGEMENT_CHANGE`), order wins (`ORDER_WIN`), and credit ratings (`CREDIT_RATING`).
    - **UI Badges (`ResearchIntelligenceFeed.tsx`):** Rendered rich badges for dividends (`💰 Dividend: ₹X.XX`), stock splits (`✂️`), leadership changes (`👔`), and order wins (`🚀`).
    - **Verification:** 15/15 tests passing in `test_news_service.py`; 4/4 passing in `ResearchIntelligenceFeed.test.tsx`.

*   **BSE Filing Page 1 Subject Peeking for Generic Descriptions (Issue #618 / PR #619) (Updated 2026-11-24):**
    - **Opaque Description Detection:** Resolved issue where companies upload concall transcripts to BSE with placeholder descriptions (`<description>Please find enclosed.</description>` like `IGL Spirits Ltd`).
    - **Page 1 PDF Peeking (`news_service.py`):** Added `peek_pdf_subject` using `pdfplumber` to inspect Page 1 of PDF filings for user-tracked stocks, extracting the SEBI `Sub:` line (e.g. `Transcript of Q2 & H1 FY27 Earnings`), enriching the title/summary, and auto-upgrading `category = "CONCALL"`.
    - **Verification:** Tested on live IGL Spirits BSE PDF; 14/14 tests in `test_news_service.py` passing.

*   **Concall Tone Flow Calibration, Density Guard & BSE PDF Integration (Issue #618 / PR #619) (Updated 2026-11-24):**
    - **Tone Flow Calibration:** Separated Management remarks into opening remarks (`mgmt_prepared_sentences`) and Q&A answers (`mgmt_qa_sentences`). Calibrated tone divergence threshold to `0.10` so shifts (e.g. Opening: +0.20 vs Q&A: +0.06 $\implies$ +0.14 gap) trigger the Tone Gap Alert amber banner in both backend and frontend modal.
    - **Information Density Guard (`concall_analyzer.py`):** Added `is_high_signal_sentence` requiring $\ge 11$ words and concrete operational/financial metric anchors, pruning filler sentences from Cautionary Remarks and Top Takeaways.
    - **Discussion Themes Filter:** Added `THEME_STOP_PHRASES` to exclude boilerplate numerical phrases (`#Double Digit`, `#Full Year`, `#Next Year`).
    - **BSE PDF Auto-Extraction (`news.py`):** Integrated automatic PDF download and text parsing via `pdfplumber` when `transcript_url` is present in BSE corporate announcements.
    - **Verification:** 17/17 backend pytest tests passing; frontend Jest tests passing (100%); verified against 18-page Exide Industries PDF.

*   **Automatic Concall Speaker Discovery & Boundary Repair (Issue #618 / PR #619) (Updated 2026-11-24):**
    - **Speaker Discovery Engine (`concall_analyzer.py`):** Parses header blocks (`MANAGEMENT:`), moderator analyst introductions (`from the line of <Name>`), and turn frequency heuristics to classify speakers into Management vs Analyst streams without manual hardcoding or LLMs.
    - **Pure Management Extraction:** Feeds `mgmt_sentences` strictly into Cautionary Remarks (`red_flags`), Top Takeaways, and Guidance metrics, completely preventing analyst inquiries (e.g. Pramod Amthe) from polluting risk flags.
    - **Line-Wrap Sentence Normalization:** Repaired PDF page boundary punctuation drops (`([a-z0-9])\n+([A-Z])` -> `\1. \2`), eliminating run-on merged takeaway sentences.
    - **Verification:** 23/23 backend tests passed; verified against 18-page Exide Industries BSE filing transcript.

*   **Watchlist Crash Guard, Takeaway Deduplication & Concall Hedging Calibrations (Issue #618 / PR #619) (Updated 2026-11-24):**
    - **Watchlist Null Safety:** Hardened `backend/app/api/v1/endpoints/watchlists.py` with eager loading and graceful exception handling for live price fetching; safeguarded `frontend/src/components/Watchlists/WatchlistTable.tsx` against undefined or empty item arrays.
    - **Strict Interrogative Exclusion:** Filtered analyst inquiries lacking question marks (`could you tell us...`, `help us understand...`) to keep Key Takeaways focused exclusively on management facts.
    - **Takeaway Deduplication:** Implemented TF-IDF cosine similarity ($\ge 0.55$) and metric overlap filtering in `concall_analyzer.py` to prevent duplicate insights (e.g. repeated 80% utilization targets).
    - **Hedging Rate Calibration:** Expanded Loughran-McDonald uncertainty vocabulary in `sentiment_engine.py` and computed density over substantive spoken sentences; updated UI badge to `Uncertainty / Hedging: X.XX / 100 words`.
    - **Verification:** 23/23 backend tests passed; 8/8 frontend component tests passed; linters clean.

*   **FinBERT-Tone Upgrade & Quantitative Concall Analytics (Issue #618 / PR #619) (Updated 2026-11-24):**
    - **FinBERT-Tone Migration (`app/ml/model_manager.py`):** Switched edge transformer weights to Hugging Face Optimum release of `yiyanghkust/finbert-tone` INT8 ONNX, trained on 10,000+ concall and regulatory filing sentences.
    - **Multi-Tier Sentiment Engine (`app/ml/sentiment_engine.py`):** Added continuous tone scoring ($P(\text{Pos}) - P(\text{Neg}) \in [-1, 1]$), Loughran-McDonald uncertainty index, and one-time auto-detecting label mapping (`_detect_label_mapping`) to transparently support both FinBERT-Tone and legacy ProsusAI models without sentiment inversion.
    - **Quantitative Concall Intelligence (`app/ml/concall_analyzer.py`):** Implemented Prepared vs Q&A Tone Divergence alerting (`tone_gap = prepared_tone - qa_tone > +0.25`), Loughran-McDonald hedging word frequency density (`hedge_rate_per_100w`), 4-Aspect Sentiment Scorecard (Demand & Revenue, Margins & Costs, Guidance & Outlook, CapEx & Debt), and verbatim extractive Red Flags without generative hallucination.
    - **UI & Schemas (`ConcallAnalysisModal.tsx`, `market_news.py`):** Integrated divergence alert banners, uncertainty badges, 4-pillar scorecard cards, and cautionary remarks in the frontend modal.
    - **Verification:** 34/34 backend pytest tests passing; 58/58 frontend Jest test suites passing; linters and TypeScript clean.

*   **Concall Transcript & Whisper Audio Analysis (Issue #618 / FR8.2.2) (Updated 2026-11-24):**
    - **Non-LLM Extractive Intelligence (`app/ml/concall_analyzer.py`):** Automatically segments call transcripts into Management Remarks and Analyst Q&A. Evaluates sentence-by-sentence polarity via local FinBERT INT8 ONNX (with lexicon fallback), mines forward capex/margin/growth/debt targets, and ranks verbatim sentences using TF-IDF sentence centrality (zero hallucination).
    - **Concrete Statement Scoring & Noise Elimination:** Automatically strips executive/analyst speaker turn prefixes (`Avik Roy:`), eliminates conversational filler (`"So let me take the first one"`), strictly excludes analyst questions from takeaways, and heavily boosts statements containing concrete financial/operational metrics (percentages, capex amounts, margins, capacities). Cleans PDF header/footer artifacts to extract domain themes (`Gigawatt Hour`, `Lithium Cell`, `Capacity Utilization`).
    - **Exchange Disclosures Exemption (`app/services/news_service.py`):** Treats BSE/NSE statutory corporate filings as official disclosures by exempting them from general non-business noise filters and cross-source duplicate checks. Auto-detects earnings concall transcripts and audio recording attachments (`category = 'CONCALL'`).
    - **Whisper Edge Model Integration (`app/ml/whisper_engine.py`, `model_manager.py`):** Registered `whisper_tiny_en` (39 MB) in the Edge ML catalog for speech-to-text transcription of concall audio podcasts (`.m4a` / `.mp3`) when text transcripts are absent.
    - **API Endpoint:** Added `POST /api/v1/news/{article_id}/analyze-concall` with database caching in `metadata_json["concall_analysis"]`.
    - **Interactive Frontend UI:** Added `ConcallAnalysisModal.tsx` and an "Analyze Concall" action on concall cards in `ResearchIntelligenceFeed.tsx`.
    - **Verification:** 23/23 backend tests passing across PostgreSQL, Desktop SQLite, and standard SQLite. 58/58 frontend test suites passing (222 tests). Ruff and ESLint clean with 0 errors.

*   **Concall & Result Deduplication Fix and Feed Optimization (Issue #616 / FR8.2.1) (Updated 2026-11-23):**
    - **Boilerplate Deduplication Guard:** Restricted `HeadlineDeduplicator.is_duplicate()` strictly to `category == 'NEWS'`, preventing structured corporate items (`CONCALL`, `RESULT`, `BROKER_REPORT`) sharing templated titles like `"{Company} Results Earnings Call for Q2FY27"` from being discarded.
    - **Exchange Feed Capping:** Configured `max_items: 100` on BSE Announcements feed, dropping sync duration from $>70$ seconds to $<4$ seconds to prevent frontend HTTP timeout aborts.
    - **Retroactive 30-Day Tagging:** Added `CRUDMarketNews.retroactively_tag_symbols()` in `sync_all_feeds()` to match and tag existing untagged articles within 30 days against newly active holdings/watchlists.
    - **Verification:** Unit tests in `test_news_service.py` passing (14/14). Ruff check clean (0 errors). Frontend tests passing.

*   **Shared Edge ML Model Administration (Issue #614 / FR10.7) (Updated 2026-11-23):**
    - **Backend Authorization:** Added `get_ml_manager_user` dependency in `app/api/v1/endpoints/ml.py` preventing standard users from downloading or deleting shared models on server deployments (`403 Forbidden`).
    - **Admin System Maintenance UI:** Created `frontend/src/components/Admin/AIModelManagementCard.tsx` in System Maintenance for downloading, deleting, and monitoring disk usage of the FinBERT ONNX model.
    - **User Profile Streamlining:** Updated `AIIntelligenceTab.tsx` to remove destructive actions, show a read-only engine status badge, offer an admin shortcut to System Maintenance, and retain personal LLM parameters.
    - **Verification:** Unit tests added in `test_ml.py`, `AIModelManagementCard.test.tsx`, and `AIIntelligenceTab.test.tsx`. Ruff, TypeScript, and ESLint clean.

*   **E2E Navigation & Accordion Fixes (Issue #86 / PR #613) (Updated 2026-11-23):**
    - **Sidebar Accordion Support:** Enhanced Playwright E2E tests to conditionally open collapsible groups (`Markets & Research`, `Tax & Income`, `Administration`) on `/dashboard` prior to clicking sublinks (`Watchlists`, `Income & Tax Hub`, `User Management`, `Interest Rates`).
    - **Files Updated:** `e2e/tests/watchlists.spec.ts`, `e2e/tests/tax-readiness-workflow.spec.ts`, `e2e/tests/admin-interest-rates.spec.ts`, `e2e/tests/admin-user-management.spec.ts`, and `e2e/tests/user-guide-screenshots.spec.ts`.
    - **Verification:** Verified clean execution under Docker Playwright test harness.

*   **CI/CD Pipeline & CodeQL Review Fixes (PR #613 / Issue #86) (Updated 2026-11-22):**
    - **Backend Linting:** Resolved Ruff import sorting (`I001`) in `app/api/v1/endpoints/ml.py`. Entire backend verified clean under `ruff check .`.
    - **CodeQL Security Fix:** Remediated CodeQL alert CWE-312 (Clear text storage of sensitive information) in `AIIntelligenceTab.tsx` by eliminating unencrypted `localStorage` writes for `apiKey`.
    - **Verification:** Full backend lint clean (0 errors), frontend TypeScript `tsc --noEmit` (0 errors), ESLint (0 errors).

*   **Research Feed Dark Mode Contrast Fix (Issue #86) (Updated 2026-11-22):**
    - **Contrast & Styling:** Replaced non-existent Tailwind class `dark:bg-gray-750/50` in `ResearchIntelligenceFeed.tsx` with `dark:bg-gray-900/60` and `dark:border-gray-700/80`.
    - **Typography & Badges:** Fixed white-on-light-gray text bug; updated headlines to `dark:text-white`, summaries to `dark:text-gray-300`, and added high-contrast borders to sentiment/ticker pills.
    - **Verification:** TypeScript clean, ESLint clean, and Jest component tests 4/4 passed.

*   **Research Feed Expansion with NSE, BSE & Livemint (Issue #86) (Updated 2026-11-22):**
    - **Livemint Integration:** Added `Livemint Markets` and `Livemint Companies` RSS feeds for high-density market news, broker targets, and quarterly corporate coverage.
    - **NSE Exchange Disclosures:** Added `NSE Announcements` (`Online_announcements.xml`), `NSE Corporate Actions` (`Corporate_action.xml`), and `NSE Results` (`Financial_Results.xml`) from official `nsearchives.nseindia.com`.
    - **BSE Exchange Disclosures:** Added `BSE Announcements` (`announcements.aspx`), `BSE Corporate Actions` (`CorpActionFeed.aspx`), and `BSE Results` (`FinancialResultsFeed.aspx`) from official `bseindia.com`.
    - **Date Parsing & Scrip Mapping:** Extended `parse_rfc2822_date` to handle `%d-%b-%Y %H:%M:%S` (IST) exchange timestamps. Added `get_symbol_keyword_mappings()` to match portfolio assets via canonical tickers, company names, and scrip codes.
    - **Verification:** 19/19 backend tests passing on Postgres and SQLite. Live sync validated with 997 fetched articles. Ruff clean.

*   **Research Feed Noise Filtering & Ticker Disambiguation (Issue #86) (Updated 2026-11-22):**
    - **Relevance Filter (`backend/app/ml/relevance_filter.py`):** Added regular-expression based noise filtering for exam/recruitment spam (`EXAM_PATTERNS`) and non-business news (`GENERAL_NOISE_PATTERNS`). Added positive corporate and financial density checking (`is_financial_relevant()`).
    - **Ticker Disambiguation:** Added `TICKER_COLLISIONS` rules ensuring ambiguous tickers like `SCI` reject Supreme Court / High Court / Science news and require shipping/equity markers, protecting `SCI`, `IT`, `IDEA`, `CARE`, `FACT`, `OIL`, `REC`, and `LT`.
    - **Service & Ingestion Pipeline:** Wired `relevance_filter` into `MarketNewsService.match_symbols()` and `sync_all_feeds()`.
    - **Retroactive Database Cleanup:** Added `CRUDMarketNews.purge_noise_and_disambiguate()` and ran live database cleanup, purging 317 noise articles and untagging 8 false ticker assignments.
    - **Verification:** Comprehensive unit and integration tests added to `test_ml.py` and `test_news.py`. All tests passing on Postgres and SQLite. Ruff clean. TypeScript compilation clean.

*   **Portfolio Research & Intelligence Feed (Issue #86 / FR8.2) (Updated 2026-11-19):**
    - **Research Ingestion Engine:** Created `backend/app/services/news_service.py` aggregating Google News Finance RSS (targeted equity queries), Yahoo Finance RSS, Economic Times Markets, Moneycontrol Broker Reports (broker names, target prices, Buy/Hold/Sell calls), Trendlyne Concalls podcast RSS (audio URLs, quarterly periods), and Moneycontrol quarterly results.
    - **Database & Schemas:** Alembic migration `m13f5g6h7i8j` creating `market_news_articles` table with SHA256 deterministic IDs, JSON symbols and metadata, category indexing, and 30-day retention pruning.
    - **Scheduler Task:** Registered `fetch_market_news` job in `app/tasks/registry.py` (CronTrigger every 4 hours in server mode, IntervalTrigger every 4 hours in desktop/android mode).
    - **REST APIs:** Added `/api/v1/news/feed`, `/api/v1/news/summary`, and `/api/v1/news/refresh` endpoints.
    - **Frontend Dashboard Widget:** Built `ResearchIntelligenceFeed.tsx` component in `frontend/src/components/Dashboard/` with 3-pillar tabs, ticker filter chips, broker recommendation/target price badges, concall audio links, and manual sync action, integrated into `DashboardPage.tsx`.
    - **Verification:** 7/7 new backend unit/API tests passing on Postgres and SQLite, 4/4 new frontend tests passing, 55/55 frontend suites passing (215 tests), and 0 linter errors.

*   **Automated Stock Corporate Actions & Dividends (Issue #607 / FR4.6.4) (Updated 2026-11-17):**
    - **Exchange Providers & Regex Parsers:** Implemented `app/services/corporate_actions/exchange_provider.py` querying NSE (with session cookie warming), BSE, and yfinance fallback. Built regex-based extraction in `parser.py` parsing dividend per share, stock split ratios, and bonus share ratios.
    - **Stock Execution Engine:** Created `app/services/corporate_actions/stock_engine.py` evaluating active holding quantities on ex-date, generating cash dividend transactions, adjusting lot costs for stock splits, and injecting zero-cost lots for bonus shares, with complete idempotency and duplicate safeguards (30-day lookback limit to protect imported tradebooks, zero-cost BUY bonus detection, and skipping synthetic yfinance splits for Indian equities).
    - **Scheduler Task:** Registered `stock_corporate_actions` job in `app/tasks/registry.py` (CronTrigger daily at 00:30 in server mode, IntervalTrigger every 12 hours in desktop/android mode).
    - **Admin Endpoint & Frontend Modal:** Added `POST /api/v1/corporate-actions/admin/process-stocks` and updated `CorporateActionNotificationModal.tsx` to display non-technical receipts for equity dividends, splits, and bonus issues.
    - **Verification:** Unit and API tests in `test_stock_engine.py` and `test_corporate_actions.py` (9/9 passing across Postgres and SQLite), all 54 frontend test suites (211/211 passing), and 0 linter errors.

*   **Automated Bond Corporate Actions (Issue #562 / FR4.6.3) (Updated 2026-11-12):**
    - **Bond Calculation Engine:** Deterministic date arithmetic and coupon math in `app/services/corporate_actions/bond_engine.py` for all payment frequencies (`ANNUALLY`, `SEMI_ANNUALLY`, `QUARTERLY`, `MONTHLY`, `ON_MATURITY`). Handled month-end dates, leap years, and active holding balances.
    - **Maturity Redemptions:** Automatic redemption at maturity creating `SELL` transactions at face value and closing holding lots.
    - **Database Schema:** Alembic migration `l12e4f5g6h7i` creating `corporate_action_events` table and adding indexed `is_automated` boolean to `transactions`.
    - **Scheduler Worker:** Created `app/tasks/corporate_actions_task.py` registered as `bond_corporate_actions` job in `app/tasks/registry.py`.
    - **REST APIs:** Added `/api/v1/corporate-actions` endpoints (`/events`, `/events/{id}/dismiss`, `/events/dismiss-all`, `/admin/process-bonds`).
    - **Frontend Notification UI:** Created `CorporateActionNotificationModal.tsx` and integrated notification bell with unread badge in `NavBar.tsx` and `MobileHeader.tsx`. Added `[Automated]` badge to `TransactionCard.tsx` and `TransactionHistoryTable.tsx`.
    - **Verification:** Unit and API tests in `test_bond_engine.py` and `test_corporate_actions.py` (7/7 passing across Postgres and SQLite), all 54 frontend test suites (211/211 passing), and 0 linter errors.

*   **Architectural Background Job Scheduler using APScheduler (Issue #561 / FR17 / NFR14) (Updated 2026-11-02):**
    - **APScheduler Core:** Added pure-Python `apscheduler>=3.10.4,<4.0.0` and `tzlocal` without native C extensions for Chaquopy/Android and desktop compatibility. Implemented `AsyncIOScheduler` singleton in `app/core/scheduler.py` with FastAPI lifespan hooks (`startup`/`shutdown`), `coalesce=True`, `max_instances=1`, and in-memory execution guards to prevent overlapping task runs.
    - **Execution Audit Logging:** Implemented event listeners capturing `EVENT_JOB_EXECUTED`, `EVENT_JOB_ERROR`, and `EVENT_JOB_MISSED` into `scheduled_job_logs` table via Alembic migration `k11d3e4f5g6h` and `CRUDScheduledJobLog`.
    - **Task Registry & Daily Snapshots:** Created `app/tasks/registry.py` and `app/tasks/snapshot_task.py`, migrating the legacy hardcoded snapshot loop into `daily_portfolio_snapshot` background job.
    - **Admin REST API:** Built `/api/v1/admin/scheduler` endpoints (`/summary`, `/jobs`, `/jobs/{id}/run`, `/jobs/{id}/pause`, `/jobs/{id}/resume`, `/logs`, and `/logs` deletion) guarded by `get_current_admin_user`.
    - **Frontend Dashboard:** Built `SchedulerDashboard.tsx` component in `frontend/src/components/Admin/` embedded in `SystemMaintenancePage.tsx` with KPI summary cards, desktop data table, responsive mobile cards (`< 768px`), live "Run Now" triggers, pause/resume toggles, and execution log inspection drawer/modal.
    - **Automated Tests:** Authored backend unit tests in `test_scheduler.py` and API tests in `test_scheduler.py` (12/12 passing across Postgres and SQLite) and frontend tests in `SchedulerDashboard.test.tsx` (4/4 passing).

*   **Dependabot Security Vulnerability Remediation (Issue #604) (Updated 2026-10-31):**
    - **Backend Dependencies:** Bumped `pyasn1>=0.6.5` (mitigating 4 ASN.1 infinite loop GHSAs), `dnspython==2.9.0` (mitigating excessive CPU consumption GHSA-45c3-73f7-pv4m), and `certifi==2026.10.18` (root CA certificate sync).
    - **Frontend Dependencies:** Resolved critical `@capacitor/android` vulnerability (GHSA-rvm3-566m-v7fv upgraded to 7.6.10), high-severity `undici` vulnerabilities (5 CVEs upgraded to 6.29.1), `vite` (upgraded to 8.3.5), `source-map-js` (upgraded to 1.2.2), `postcss-selector-parser` (upgraded to 6.1.5), and `fast-uri` (upgraded to 3.1.9).
    - **Verification:** Ran backend SQLite test suite (417 passed), frontend Jest test suite (52 suites, 203 passed), and both Ruff and ESLint linters with zero errors.

*   **Fix CI Playwright E2E Tests for Broker Import and Data Mapping (Issue #569) (Updated 2026-10-30):**
    - **Broker Direct Import E2E Spec:** Updated `broker-direct-import.spec.ts` locators for active UI labels (`Direct Broker API Sync (ICICI Breeze)`, `ICICI Direct Breeze API`, `Not Configured`, Profile/Settings button). Added interaction test verifying redirect to `/profile`.
    - **Import Preview Row Symbol Preservation:** In `import_sessions.py`, preserved parsed CSV symbols (`row_data["ticker_symbol"]`) for file-based imports during user alias mapping, scoping canonical symbol substitution strictly to direct broker sync sources.

*   **Fix CI SQLite Desktop Tests & CodeQL Alert #22 (Issue #569) (Updated 2026-10-30):**
    - **Desktop Test Encryption Fixture:** Added `pytestmark = pytest.mark.usefixtures("pre_unlocked_key_manager")` in `test_broker_sync_endpoints.py` to support encrypted SQLite fields.
    - **CodeQL Remediation:** Eliminated credential slicing/printing in `inspect_icici_raw.py` and masked customer details response.

*   **Fix Profile & Settings Navigation Route in Broker Direct Sync (Issue #569) (Updated 2026-10-30):**
    - **Navigation Link:** Updated `BrokerApiSyncCard.tsx` button click from `navigate('/settings')` to `navigate('/profile')`.
    - **Route Redirect:** Added `<Route path="/settings" element={<Navigate to="/profile" replace />} />` in `App.tsx`.
    - **Unit Test:** Updated `BrokerApiSyncCard.test.tsx` verifying navigation to `/profile`.

*   **Clean Ticker Display Formatting for Broker Import Preview (Issue #569) (Updated 2026-10-30):**
    - **Parser Simplification:** In `broker_api_parser.py`, eliminated artificial `.NS` / `.BO` concatenation for Zerodha and ICICI payloads, storing clean symbols directly.
    - **Preview Formatting:** In `import_sessions.py`, ensured preview sets `parsed_transaction.ticker_symbol = asset.ticker_symbol` without appending `.NS` / `.BO`, and strips any legacy suffixes before display.
    - **Verification:** Updated `test_broker_api_parser.py` and `test_import_sessions.py` to assert base tickers. Verified all 417 backend tests and 203 frontend tests pass.

*   **Broker Direct Import Auto Ticker & Alias Resolution Enhancement (Issue #569) (Updated 2026-10-29):**
    - **Unified Resolution Engine:** Built `resolve_asset_for_import_transaction()` in `backend/app/api/v1/endpoints/import_sessions.py` supporting ISIN, candidate symbol stripping (`.NS`/`.BO`), broker-compatible alias sources (`ICICI Direct Tradebook`, `ICICI Direct`, `icici_breeze_api`, etc.), global alias lookup, and asset name matching.
    - **Preview & Commit Consistency:** Standardized both preview and commit endpoints on the new resolution engine, updating display tickers to canonical symbols (`BBTC.NS`, `TMPV.NS`, `GICRE.NS`, `J&KBANK.NS`) so that 0 transactions require manual mapping.
    - **Automated Tests:** Added `test_get_import_session_preview_icici_broker_alias_auto_match` in `test_import_sessions.py`. 417 backend tests and 203 frontend tests passing cleanly.

*   **ICICI Breeze Raw Diagnostic & Trade Book Historical Import Fix (Issue #569) (Updated 2026-10-29):**
    - **Diagnostic Utility:** Authored `backend/scripts/inspect_icici_raw.py` to test raw Breeze API endpoints (`/customerdetails`, `/portfolioholdings`, `/dematholdings`, `/order`, `/trades`) using stored DB credentials or CLI tokens.
    - **Holdings Snapshot Date vs Trade Book:** Confirmed that `/portfolioholdings` is a holdings snapshot API returning current positions without purchase dates. Confirmed that `/trades` is the canonical Breeze Trade Book endpoint supporting up to 2 years of historical trades with exact transaction dates, actions, quantities, costs, and fee breakdowns.
    - **Provider & Parser Integration:** Updated `IciciBreezeProvider.fetch_trades` to query `/trades` first, avoiding the 10-day limitation on `/order`. Updated `parse_icici_api_payload` in `broker_api_parser.py` to calculate per-unit price from `average_cost / quantity`, parse `trade_date`, and compute `brokerage_amount + total_taxes` fees.
    - **Automated Tests:** Authored unit test `test_parse_icici_api_trades_endpoint`. Verified clean pass on 416 backend tests and 203 frontend tests.

*   **Direct Portfolio & Trade Statement Import via Broker APIs (Issue #569 / FR7.1.10) (Updated 2026-10-07):**
    - **Broker Fetch Infrastructure & Parser:** Extended `ZerodhaKiteProvider` and `IciciBreezeProvider` with pure Python REST methods (`fetch_holdings()` and `fetch_trades()`). Created `broker_api_parser.py` with `as_of_date` resolution and item date extraction. Added `@root_validator` to `ParsedTransaction` schema in `import_session.py`. Updated `/customerdetails` authentication to use HTTP `GET`, passed `SessionToken` header, and extracted exchanged session tokens.
    - **Backend Direct Sync & Broker Endpoints:** Built `POST /api/v1/import-sessions/broker/sync` endpoint in `import_sessions.py` to fetch holdings or trade statements using active encrypted broker tokens and stage an `ImportSession` in `PARSED` status. Updated `authenticate_icici_breeze()` in `broker.py` to persist the exchanged session token in `broker_credentials`. Added `from_date` / `to_date` trade parameters, empty result validation (HTTP 400), and network exception handling (HTTP 503).
    - **Frontend UI Component (`BrokerApiSyncCard.tsx`):** Created `BrokerApiSyncCard` component in `frontend/src/components/import/` with broker provider toggle pills, live OAuth connection status badges, target portfolio selector, Holdings as-of datepicker, Trades date range pickers (Zerodha & ICICI), and import mode controls. Integrated into `DataImportPage.tsx`.
    - **Automated Tests & Quality:** Added backend pytest parser and endpoint tests in `test_broker_api_parser.py`, `test_broker_sync_endpoints.py`, and `test_broker_providers.py`, frontend Jest unit test `BrokerApiSyncCard.test.tsx`, and Playwright E2E test `broker-direct-import.spec.ts`. Verified 100% test pass rate across backend pytest (12/12) and frontend Jest (2/2).

*   **Broker Callback & Provider Security Remediation (Issue #558 / PR #568) (Updated 2026-09-27):**
    - **Reflected XSS Sanitization (`backend/app/api/v1/endpoints/broker.py`):** Added `_sanitize_token_for_html` utility enforcing `html.escape(cleaned, quote=True)` and regex `[^a-zA-Z0-9_\-]` to prevent XSS payloads in HTML landing pages for `/icici/callback` and `/zerodha/callback`.
    - **CodeQL Cryptographic False Positive Resolution (`zerodha_provider.py`, `icici_breeze_provider.py`):** Isolated broker API protocol SHA-256 checksum and header signature calculations into generic helpers (`_compute_broker_signature`, `_compute_breeze_header_signature`) so static security scanners accurately recognize protocol checksum generation.
    - **Testing & Quality Assurance:** Clean pass on backend ruff linter and full unit test suite `app/tests/api/v1/test_broker.py app/tests/services/test_broker_providers.py` (7/7 passing).

*   **ICICI Breeze Broker API Integration (Issue #558 / NFR12) (Updated 2026-09-14):**
    - **Database Model & Encryption Security Layer:** Created `BrokerCredential` model (`backend/app/models/broker_credential.py`) and Alembic migration `j10c2d3e4f5g_add_broker_credentials_table.py`. Implemented Fernet AES-256 GCM symmetric encryption helpers (`encrypt_credential`, `decrypt_credential`) in `backend/app/core/security.py` driven by application `SECRET_KEY`.
    - **ICICI Breeze Data Provider (`IciciBreezeProvider`):** Built standard pure-Python HTTP provider (`backend/app/services/providers/icici_breeze_provider.py`) extending `FinancialDataProvider`. Implemented OAuth login URL generator (`get_login_url`), session token verification (`authenticate_session`), stock quotes (`get_current_prices`), and daily historical charts (`get_historical_prices`).
    - **FastAPI Endpoint Router:** Created `/api/v1/broker/credentials`, `/api/v1/broker/icici/login-url`, and `/api/v1/broker/icici/authenticate` endpoints in `backend/app/api/v1/endpoints/broker.py`.
    - **Financial Data Service Integration:** Updated `FinancialDataService` (`backend/app/services/financial_data_service.py`) to dynamically route stock price requests to the user's active ICICI Breeze provider before falling back to Upstox/yfinance/NSE.
    - **Frontend UI Component (`BrokerSettings.tsx`):** Created `frontend/src/components/settings/BrokerSettings.tsx` with API key configuration form, daily OAuth login launcher, session token validation form, and status badge pill. Integrated into `ProfilePage.tsx`.
    - **Automated Tests:** Authored unit test suite `backend/app/tests/api/v1/test_broker.py` and `backend/app/tests/services/test_broker_providers.py` (4/4 passed).

*   **API Rate Limiting, Caching, and Request Batching (Issue #559 / NFR13) (Updated 2026-09-13):**

    - **Two-Tiered Rate Limiter (`ProviderRateLimiter`):** Built sliding-window rate limiter in `backend/app/services/rate_limiter.py` supporting both shared global provider rate limits (e.g. Zerodha 10/s total) and individual per-user quotas (e.g. User A 3/s). Raises `RateLimitExceededException` to trigger data service fallbacks cleanly.
    - **Request Batching Engine (`BatchQuoteFetcher`):** Implemented request aggregator in `backend/app/services/request_batcher.py` partitioning large asset request lists into optimal sub-batches (default 50 items/batch).
    - **Dynamic Market-Aware TTLs & Cache Performance Tracking:** Extended `backend/app/cache/utils.py` with `get_market_aware_ttl` dynamically calculating cache TTL based on trading session hours (15m market session, 12h off-market, 24h MF NAVs, 6h FX rates) and tracking hit/miss ratios.
    - **Admin Cache Diagnostics API & UI:** Added `/api/v1/admin/cache/stats` and `/api/v1/admin/cache/clear` REST endpoints in `cache_diagnostics.py` and built `CacheDiagnostics.tsx` component in `frontend/src/components/Admin/`.
    - **Automated Tests:** Authored unit test suite `backend/app/tests/services/test_rate_limiting_caching.py` (8/8 tests passing).


*   **Salary Component Breakdown & Section 10(13A) HRA Exemption (Issue #532 / FR16.5) (Updated 2026-09-01):**
    - **Statutory Section 10(13A) Calculation Engine:** Created `SalaryExemptionService` in `backend/app/services/salary_exemption_service.py` enforcing statutory HRA exemption formula: $\text{HRA Exemption} = \max(0, \min(\text{Actual HRA Received}, \text{Rent Paid} - 10\% \times (\text{Basic} + \text{DA}), (50\% \text{ if Metro else } 40\%) \times (\text{Basic} + \text{DA})))$ with 100% math parity against `local/TaxCalc_2027.xlsx` cell D101.
    - **Backend Model Extension & Security Encryption:** Extended `IncomeEntry` model in `backend/app/models/income.py` with AES-256 `EncryptedString` columns for Basic, HRA, DA, Special/Flexible Allowance, Other Allowances, Other Benefits, Rent Paid, Metro City toggle, and calculated HRA Exemption.
    - **Alembic Migration:** Created and executed Alembic migration `i90b1c2d3e4f_add_salary_breakdown_columns.py`.
    - **Pydantic Schemas & CRUD:** Extended Pydantic schemas in `backend/app/schemas/income.py` and integrated auto-calculation into `CRUDIncomeEntry` (`create_with_owner`, `update_with_owner`, `get_summary_by_fy`).
    - **REST API & Frontend Drawer UI:** Mapped salary breakdown fields in `/api/v1/income/entries` REST endpoints. Extended TypeScript types in `frontend/src/types/income.ts`, built collapsible "Salary Breakdown & Section 10(13A) HRA Exemption" drawer with live calculation preview box in `IncomeEntryModal.tsx`, and rendered `Sec 10(13A) HRA Exempt` visual badges on desktop table rows and mobile card grid in `IncomePage.tsx`.
    - **Automated Tests:** Authored math parity unit tests in `backend/app/tests/services/test_salary_exemption.py` and API test case in `backend/app/tests/api/v1/test_income.py`. Passed 7/7 backend pytest test cases and 51/51 frontend Jest test suites (201/201 tests).

*   **Structured Tax Summary Report & Profile Dashboard (Issue #519 / FR16.4 & FR16.4.1) (Updated 2026-08-29):**
    - **Versioned Tax Rules Registry:** Created statutory rules engine in `backend/app/core/tax_rules_registry.py` configured for FY 2021-22 to FY 2026-27 (Standard Deductions, Section 87A rebate limits, slab brackets, 4% Cess, and `MANDATORY_TAX_DISCLAIMER`).
    - **Dual Regime Calculation Engine:** Built `TaxRegimeService` computing Old Regime vs New Regime (Section 115BAC) tax liabilities, identifying lower tax recommendation, and calculating tax savings.
    - **API Endpoints & Exporters:** Built `/api/v1/tax/summary` JSON API, `/api/v1/tax/summary/export/csv` (embedded disclaimer in rows 1-4), and `/api/v1/tax/summary/export/pdf` (ReportLab canvas PDF with legal disclaimer).
    - **Frontend Dashboard:** Built `RegimeComparisonCard.tsx`, `TaxSummaryDashboard.tsx` with FY selector dropdown, export buttons, and prominent amber legal notice banner (FR16.4.1). Added `/tax-summary` route and navbar link.
    - **Automated Tests:** Authored `backend/app/tests/api/v1/test_tax_summary.py` (4/4 passing) and `frontend/src/__tests__/pages/TaxSummaryDashboard.test.tsx` (1/1 passing).


*   **Tax-Deductible Expense & Investment Logging under Chapter VI-A (Issue #518 / FR16.3) (Updated 2026-08-27):**
    - **Backend Model & Security Encryption:** Created `TaxDeduction` model in `backend/app/models/tax_deduction.py` using `EncryptedString` for privacy protection on local desktop/mobile SQLite databases.
    - **Alembic Migration:** Created database migration script `h89a0b1c2d3e_add_tax_deductions_table.py`.
    - **Pydantic Schemas & CRUD Capping:** Created `TaxDeduction` schemas and CRUD with statutory ceiling limit calculation (`80C` ₹1,50,000, `80D` ₹25,000, `80CCD_1B` ₹50,000, `80TTA` ₹10,000, `80TTB` ₹50,000, `80G`/`80E`/`OTHER` uncapped), tenant isolation, and FY summary aggregation.
    - **REST API Endpoints:** Exposed `/api/v1/tax/deductions` and `/api/v1/tax/deductions/summary` endpoints in `backend/app/api/v1/endpoints/tax_deductions.py`.
    - **Frontend Components & Navigation:** Built `DeductionEntryModal.tsx` with mobile keypad support (`inputMode="decimal"`), `DeductionsPage.tsx` with summary cards (Claimed vs Eligible Deduction), statutory limit progress meters, dual-layout entry ledger (desktop table / mobile card grid), and Privacy Mode (`usePrivacy`) integration. Added `/deductions` route and navbar/menu links.
    - **Automated Tests:** Authored `backend/app/tests/api/v1/test_tax_deductions.py` (2/2 passing) and `frontend/src/__tests__/pages/DeductionsPage.test.tsx` (2/2 passing). All linters passing 100%.


*   **Income Source & Entry Data Management (Issue #517 / FR16.1 & FR16.2) (Updated 2026-08-26):**
    - **Backend Models & Encryption:** Created `IncomeSource` and `IncomeEntry` models in `backend/app/models/income.py` using `EncryptedString` for privacy protection on desktop/mobile SQLite databases.
    - **Alembic Migration:** Created database migration script `g78f9a0b1c2d_add_income_sources_and_income_entries_tables.py`.
    - **Pydantic Schemas & CRUD:** Created `IncomeSource` and `IncomeEntry` schemas with Pydantic validator `tds_amount <= gross_amount`, and CRUD operations enforcing `user_id` tenant isolation (IDOR protection).
    - **REST API Endpoints:** Exposed `/api/v1/income/sources`, `/api/v1/income/entries`, and `/api/v1/income/summary` endpoints in `backend/app/api/v1/endpoints/income.py`.
    - **Frontend Components & Navigation:** Built `IncomeSourceModal.tsx`, `IncomeEntryModal.tsx` with auto-calculated net amount (`gross - tds`), `IncomePage.tsx` with top summary cards (Gross, TDS, Net), source list, dual-layout entry ledger table/cards, and Privacy Mode (`usePrivacy`) integration. Added `/income` route and navbar link.
    - **Automated Tests:** Authored `backend/app/tests/api/v1/test_income.py` (4/4 passing) and `frontend/src/__tests__/pages/IncomePage.test.tsx` (3/3 passing). All linters passing 100%.

*   **Capital Loss Set-Off, Loss Harvesting Refinement & Section 112A Pooling (Issue #526 / FR6.5 Phase 3) (Updated 2026-08-26):**
    - **Section 112A Exemption Threshold:** Accounting for Section 112A annual ₹1,25,000 exemption threshold across set-off and tax-loss harvesting recommendation engines. Realized LTCG below ₹1.25L correctly yields ₹0.00 current tax liability and advises carrying forward losses for up to 8 years.
    - **Section 111A Equity STCG Rate Alignment:** Aligned `TaxSetOffService` to fetch the actual effective STCG rate from `CapitalGainsService` (e.g. 20% for Equity 111A vs 30% slab rate), ensuring accurate calculation of tax savings when setting off STCL against Equity STCG.
    - **Frontend Formatting & Modal Enhancements:** Fixed string addition artifact (`₹0.00.0`), resolved `NaN% Used` progress bar in `UnrealizedGainsModal.tsx` by parsing decimal strings, and updated open lot table to render **`Pooled (112A)`** with tooltip for 112A equity LTCG profit lots instead of `₹0.00`.
    - **Automated Tests:** Expanded unit test suite with 4 new corner cases. All 37/37 backend unit tests passing 100%.


*   **Foreign & Indian Stock Tax Classification & Linter Hardening (Updated 2026-08-20):**

    - **Foreign Stock Tax Rules (`UnrealizedTaxService`):** Enforced 24-month (730-day) holding period for non-INR assets (CSCO, USD currency). Classifies holding period ≤ 730 days as `STCG`, assigns `Slab (30.0%)` tax rate, and excludes from Section 112A exemption pooling.
    - **Indian Stock Keyword Misclassification (`CapitalGainsService`):** Updated `_classify_asset_category` to return `EQUITY_LISTED` directly for Indian stocks (`atype in ["STOCK", "STOCKS", "EQUITY"]`) without matching generic keywords (`OVERSEAS`, `GLOBAL`, `WORLD`) in company names. Corrected classification for LAHOTI OVERSEAS LTD (`LAHOTIOV`).
    - **FR6.5 Phase 3 Planning:** Authored [`docs/features/FR6.5.8_capital_loss_setoff_and_harvesting.md`](file:///media/data/AppData/CodeServer/pms4/ArthSaarthi/docs/features/FR6.5.8_capital_loss_setoff_and_harvesting.md) and [`docs/issues/46_implement_tax_loss_harvesting_and_loss_ledger.md`](file:///media/data/AppData/CodeServer/pms4/ArthSaarthi/docs/issues/46_implement_tax_loss_harvesting_and_loss_ledger.md).
    - **Linter & Test Verification:** Fixed 19 python `ruff` lints and 2 typescript `eslint` lints. All 33 backend pytest test cases and 47/47 frontend Jest test suites (193/193 tests) passing cleanly.

*   **Upstox Metadata Seeder Unique ISIN & Session Rollback Fix (Updated 2026-08-18):**
    - Added `candidate_isin not in self.existing_isins` validation in `process_upstox_metadata()` in `backend/app/services/asset_seeder.py` to prevent assigning duplicate ISINs to existing asset records during server startup.
    - Added explicit `self.db.rollback()` in `process_upstox_metadata()` and `enrich_assets()` exception handlers to prevent SQLAlchemy `PendingRollbackError` container restart crash loops in Server / PostgreSQL mode.

*   **Unrealized Capital Gains & Section 112A Exemption Pooling (Issue #516 / FR6.5 Phase 2) (Updated 2026-08-18):**
    - **Backend Engine & Schemas (`UnrealizedTaxService`):** Created `backend/app/services/unrealized_tax_service.py` and `UnrealizedTaxLot`/`UnrealizedGainsSummary` schemas. Computes lot-level unsold quantities using `TransactionLink` references, fetches live market prices via `FinancialDataService.get_current_prices`, classifies STCG/LTCG holding period thresholds (12m for equity, 24m for debt/unlisted), applies Section 55(2)(ac) grandfathering rules, and pools Section 112A LTCG exemptions (₹1,25,000 threshold/FY).
    - **REST API Endpoint:** Exposed `GET /api/v1/capital-gains/unrealized` in `backend/app/api/v1/endpoints/capital_gains.py`.
    - **Frontend Components:** Added `useUnrealizedCapitalGains` query hook to `useCapitalGains.ts`. Created `UnrealizedGainsCard.tsx` and `UnrealizedGainsModal.tsx` on `CapitalGainsPage.tsx` with Section 112A exemption progress bar (Realized Used vs Unrealized Usable vs Remaining Headroom) and Privacy Mode support (`usePrivacy`).
    - **Automated Tests:** Authored `backend/app/tests/api/v1/test_unrealized_tax.py` (3/3 passing) and `frontend/src/components/CapitalGains/UnrealizedGainsModal.test.tsx` (193/193 tests passing across 47 suites).

*   **Release v1.4.0 Architecture & Issue Seeding (Updated 2026-08-17):**
    - Published official GitHub issues [#516](https://github.com/aashishbhanawat/ArthSaarthi/issues/516) (Unrealized Capital Gains & Exemption Pooling), [#517](https://github.com/aashishbhanawat/ArthSaarthi/issues/517) (Income & TDS Management), [#518](https://github.com/aashishbhanawat/ArthSaarthi/issues/518) (Tax Deductions Chapter VI-A), and [#519](https://github.com/aashishbhanawat/ArthSaarthi/issues/519) (Structured Tax Summary Report & Old vs New Regime Comparison).
    - Created detailed 11-point architectural specifications [`docs/v1.4.0_detailed_plan.md`](file:///media/data/AppData/CodeServer/pms4/ArthSaarthi/docs/v1.4.0_detailed_plan.md) and [`docs/v1.4.0.md`](file:///media/data/AppData/CodeServer/pms4/ArthSaarthi/docs/v1.4.0.md).
    - Created updated FR feature specifications [`docs/features/FR6.5.7_unrealized_capital_gains.md`](file:///media/data/AppData/CodeServer/pms4/ArthSaarthi/docs/features/FR6.5.7_unrealized_capital_gains.md), [`docs/features/FR16.1_income_data_management.md`](file:///media/data/AppData/CodeServer/pms4/ArthSaarthi/docs/features/FR16.1_income_data_management.md), [`docs/features/FR16.3_tax_deductible_expenses.md`](file:///media/data/AppData/CodeServer/pms4/ArthSaarthi/docs/features/FR16.3_tax_deductible_expenses.md), and [`docs/features/FR16.4_structured_tax_summary.md`](file:///media/data/AppData/CodeServer/pms4/ArthSaarthi/docs/features/FR16.4_structured_tax_summary.md).

*   **SECRET_KEY Persistence & PyInstaller Alembic Path Fix (Updated 2026-08-16):**
    - Implemented `_get_or_create_secret_key()` in `backend/app/core/config.py` to persist `SECRET_KEY` to `secret.key` in the app data directory (`_get_app_dir()`). Eliminates `jose.exceptions.JWTError: Signature verification failed` and HTTP 401 unauthenticated redirects across application restarts on desktop/mobile environments.
    - Updated `run_db_migrations()` in `backend/app/db/init_db.py` to set absolute `script_location` on `Alembic Config` object, preventing `Path doesn't exist: alembic` warning in PyInstaller standalone app bundles on macOS.

*   **YFinance Batch Enrichment Rate-Limiting & Lag Fix (Updated 2026-08-15):**
    - Added negative caching (`enrichment_failed:{ticker}`) in `YFinanceProvider.get_enrichment_data` (cached for 15 minutes) and early loop termination on HTTP 429 / `Too Many Requests` in `get_enrichment_data_batch`.
    - Added default fallback assignment (`asset.sector = "Other"`, `asset.investment_style = "Blend"`) in `backend/app/crud/crud_holding.py` when stock enrichment is unavailable or rate-limited. Prevents holdings calculation from hanging for 200+ seconds and triggering HTTP client / ASGI socket disconnects.

*   **Holding `Decimal('NaN')` ValidationError, Upstox SSL Fallback, Android DB Migration & Foreground Service Fixes (Updated 2026-08-15):**
    - Added `_to_finite_decimal` and `_to_finite_float` helpers in `backend/app/crud/crud_holding.py` to sanitize all holding calculation fields before instantiating `schemas.Holding` and `schemas.PortfolioSummary`.
    - Added `_urlopen_safe` helper in `backend/app/services/upstox_metadata_service.py` and `backend/app/services/providers/upstox_provider.py` with automatic `ssl._create_unverified_context()` fallback to prevent `[SSL: CERTIFICATE_VERIFY_FAILED]` crashes on macOS / standalone PyInstaller builds.
    - Added `run_db_migrations()` and `_ensure_sqlite_columns_exist()` in `backend/app/db/init_db.py` and hooked them into FastAPI `startup_event` in `backend/app/main.py`. Automatically runs Alembic migrations and performs SQLite column auto-sync (`ALTER TABLE ADD COLUMN`) on app startup to upgrade local databases on Android and Desktop without missing column errors (e.g. `goals.expected_return`).
    - Promoted `BackendService` in `frontend/android/app/src/main/java/com/arthsaarthi/app/BackendService.kt` to an Android Foreground Service (`startForeground(1001, notification)`) with `android:foregroundServiceType="specialUse"` in `AndroidManifest.xml` and auto-revival checks in `PythonBackendPlugin.kt` to eliminate Android `ActivityManager` app idle service terminations.

*   **Release v1.3.0 Preparation (Updated 2026-08-13):**
    - Synchronized version numbers across `backend/app/main.py`, `backend/app/api/v1/endpoints/system.py`, `frontend/package.json`, `frontend/src/pages/MorePage.tsx`, and `frontend/android/app/build.gradle.kts`.

*   **FD Transaction Types ResponseValidationError Fix (Issue #510) (Updated 2026-08-11):**
    - Added `FD_DEPOSIT` and `FD_MATURITY` to `TransactionType` enum in `backend/app/schemas/enums.py`.
    - Removed restrictive `enum=["BUY", "SELL"]` query parameter constraint on `read_transactions` in `backend/app/api/v1/endpoints/transactions.py`.
    - Added `test_read_transactions_with_synthetic_fd_types` to `backend/app/tests/api/v1/test_transactions.py` (passing cleanly).

*   **PPF Interest Rate Update (Issue #508) (Updated 2026-08-10):**
    - Updated historical PPF interest rate seed data end date in `backend/app/db/seed_data/ppf_interest_rates.py` to `2026-09-30` (Q3-2026) at `7.1%`.
    - Updated `test_seed_interest_rates_correctness` in `backend/app/tests/api/v1/test_admin_interest_rates.py` to verify seed data validity and coverage through Q3-2026.

*   **Manual Testing Bug Fixes (Issue #504) (Updated 2026-08-06):**
    - **Import Session Error Detail (Bug 1):** Fixed error handling in `commit_import_session` and `commit_fd_import_session` in `backend/app/api/v1/endpoints/import_sessions.py` by adding `except HTTPException: raise` before the outer `except Exception as e:` block. Now returns HTTP 400 with exact error details (e.g. insufficient holdings to sell) instead of swallowing it into a 500 Internal Server Error.
    - **Risk Profile Auto-Redirect Removal (Bug 2):** Removed auto-redirection to `/risk-profile` on 404 error from `frontend/src/pages/DashboardPage.tsx`. Users without a risk profile can browse the dashboard normally without being forced into the risk wizard.
    - **Login Page System Logs Link Removal (Bug 3):** Removed the broken "View System Logs (Diagnostics)" link from `frontend/src/pages/AuthPage.tsx` which attempted unauthenticated access to `/admin/logs` (resulting in a redirect back to `/login`).
    - **Server Mode Seeding Splash Bypass (Bug 4):** Updated `get_seeding_status` in `backend/app/api/v1/endpoints/system.py` to return `status: COMPLETE` when `DEPLOYMENT_MODE == "server"`. Updated `frontend/src/pages/AuthPage.tsx` to set `seedingComplete` to `true` when not running natively on mobile, and updated `MobileSeedingSplash.tsx` to call `onComplete()` on fetch error.

*   **Upstox Provider Integration & Market Holidays (Issue #498) (Updated 2026-07-31):**
    - **Upstox Metadata Service (`UpstoxMetadataService`):** Downloaded and cached `NSE.json.gz` from Upstox CDN to build 0-cost $O(1)$ lookup maps for ISIN $\leftrightarrow$ Symbol $\leftrightarrow$ `instrument_key`. Integrated `GET /v2/market/holidays` for weekend and trading holiday detection (`is_market_closed`).
    - **Asset Seeding & Cross-Verification (`AssetSeeder`):** Integrated `process_upstox_metadata()` in `app/services/asset_seeder.py` to seed active stocks/ETFs directly from `NSE.json.gz` during server boot / manual admin sync, while cross-verifying and backfilling missing ISINs and exchange tags on existing assets.
    - **Upstox Provider (`UpstoxProvider`):** Implemented `FinancialDataProvider` using public V3 historical candles (`GET /v3/historical-candle/...`) without requiring access keys or authorization headers. Enforces 50 req/sec throttling and Redis caching (`CACHE_TTL_CURRENT_PRICE = 900`, `CACHE_TTL_HISTORICAL_PRICE = 86400`).
    - **Financial Data Service (`FinancialDataService`):** Configured Upstox as the primary stock & ETF provider, with `yfinance` as fallback for foreign/unmapped assets.
    - **Test Suite:** Added 6 unit tests in `test_upstox_provider.py` (100% passing).

*   **Pydantic V1 Fallback Config Stabilization (Issue #495) (Updated 2026-07-30):**
    - **Pydantic V1/V2 Compatibility:** Discovered that `from pydantic import ConfigDict` does not throw `ImportError` on Pydantic V1 (since it is defined internally as a `TypedDict`), bypassing fallback blocks. Resolved by performing a strict `VERSION.startswith("2.")` check across all schemas, and corrected all fallback configuration keys from `from_orm = True` to `orm_mode = True` (`asset.py`, `import_session.py`, `portfolio.py`, `risk.py`, `transaction.py`, `user.py`, `watchlist.py`, etc.). This ensures successful conversion of SQLAlchemy objects to Pydantic schemas under Pydantic V1.

*   **Android Onboarding & Account Creation Fixes (Issue #494) (Updated 2026-07-29):**
    - **Response Validation (Pydantic V1):** Updated `EncryptedString` database type decorator in `backend/app/db/custom_types.py` to dynamically decode `bytes` object to `utf-8` string when `DEPLOYMENT_MODE != "desktop"`. This resolves `ResponseValidationError` when SQLite reads `email` or `full_name` fields as `bytes` on Android.
    - **Token Response Validation:** Added `"android"` to the `deployment_mode` Literal in `backend/app/schemas/token.py` to prevent `ResponseValidationError` during login when running in Android mode.
    - **Database Diagnostics:** Enhanced exception logging in `get_db` (`backend/app/db/session.py`) by passing `exc_info=True` and log validation error details for `ResponseValidationError`.
    - **Admin Setup Endpoint:** Wrapped user creation and database commit in `setup_admin_user` (`backend/app/api/v1/endpoints/auth.py`) inside a `try...except` block, ensuring traceback capture and reporting descriptive 500 error messages back to the client.
    - **Backfill Script Integration:** Updated `backfill_links` in `backend/app/scripts/backfill_transaction_links.py` to support optional session parameter. Corrected background thread in `initialization_service.py` to prevent threading arguments mismatch (`TypeError`).
    - **Onboarding Splash Screen:** Restored the `MobileSeedingSplash` component and diagnostic logs link in `frontend/src/pages/AuthPage.tsx` to handle asset seeding elegantly on first mobile launch.

*   **Android App Startup Crashes Stabilization (Issue #493) (Updated 2026-07-28):**
    - **Backend schemas:** Patched `backend/app/schemas/__init__.py` to pass the `Asset` class parameter dynamically during the `Transaction.update_forward_refs()` call in Pydantic v1 environments. This resolves the `NameError: name 'Asset' is not defined` crash.
    - **Backend Cache Factory:** Wrapped the eager `redis` module import in `backend/app/cache/factory.py` inside a `try...except ImportError` block. Since the Android app runs with `CACHE_TYPE = "disk"` and doesn't install the `redis` package, this prevents a `ModuleNotFoundError: No module named 'redis'` crash on Android startup.
    - **Backend Benchmark Service:** Wrapped the eager `pyxirr` module import in `backend/app/services/benchmark_service.py` inside a `try...except ImportError` block with a numpy-based Newton-Raphson fallback function for XIRR. Since Chaquopy doesn't support the compiled `pyxirr` package, this prevents `ModuleNotFoundError: No module named 'pyxirr'` on Android startup.
    - **Backend Backfill Script:** Added `run_backfill = backfill_links` alias in `backend/app/scripts/backfill_transaction_links.py`. Since `initialization_service.py` attempts to import `run_backfill` from this script, this resolves `ImportError: cannot import name 'run_backfill'` on Android startup.
    - **Verification:** Verified 351 tests pass successfully under the SQLite/DiskCache local test suite.


*   **Android Background Daily Portfolio Snapshot (Issue #492) (Updated 2026-07-26):**
    - **Backend API:** Created `POST /api/v1/system/snapshots/run-daily` to trigger daily snapshots via local loopback.
    - **Android/WorkManager:** Developed `SnapshotWorker.kt` utilizing `CoroutineWorker` to boot the `BackendService`, verify health, and invoke the daily snapshot API. Exposed this capability via `PythonBackendPlugin` to React.
    - **Frontend Settings:** Added a native settings card `AndroidSettingsCard` in the Profile page allowing users to toggle background sync, persisting the state securely.


*   **Project Goal Future Value and Track Status (Issue #478 / FR13.4) (Updated 2026-07-25):**
    - **Backend Analytics Engine:** Rewrote `get_goal_with_analytics` in `crud_goal.py` to compile cash flows across all linked portfolios and standalone assets. Computes the combined dynamic XIRR of linked assets and compounds the current amount to the goal's target date. If calculated XIRR is invalid or out-of-bounds (i.e. $\le 0\%$ or $> 100\%$), falls back to the goal's expected return or a default rate ($10\%$). Determines goal track status (`"On Track"` or `"Off Track"`) and generates monthly, quarterly, or yearly projection data points.
    - **Frontend UI & Visualization:** Added an interactive Chart.js growth projection Line chart plotting the Projected Path and the Target Path (growth with required SIP contributions) to `GoalDetailView.tsx`. Upgraded the summary cards layout to a responsive 4-column grid on desktop, showing calculated return rate, linked assets XIRR, projected future value, and a styled track status badge. Masked values under Privacy Mode using `usePrivacySensitiveCurrency`.
    - **Test Suite:** Wrote 2 comprehensive backend test cases validating unified cash flow compilation, projection math, fallback bounds checks, and status flags in `test_goals.py` (all passing). Created `GoalDetailView.test.tsx` to verify summary cards, status badge classes, and projection chart coordinates in the frontend (all passing).

*   **Calculate Goal Required Contribution Rate (SIP) (Issue #477 / FR13.3) (Updated 2026-07-21):**
    - **Backend & Database Migration:** Added `expected_return` column (`Numeric(5, 2)`) to `Goal` model and schema via migration `c7e8f9a0b1c2`. Updated `get_goal_with_analytics` in `crud_goal.py` to calculate ordinary annuity monthly SIP values taking into account target date remaining duration ($N$), present value asset appreciation ($PV_{\text{future}}$), 0% interest rate fallback, and past target dates ($N \le 0$).
    - **Frontend UI & Privacy Support:** Added Expected Annual Return (%) input to `GoalFormModal.tsx` and added Expected Return & Required Monthly SIP cards to `GoalDetailView.tsx`. Masked values under Privacy Mode using `usePrivacySensitiveCurrency`.
    - **Test Suite:** Added 4 backend test cases covering standard compounding, PV growth exceeding goal target, 0% rate, and past target dates in `test_goals.py`. All 15 tests passed cleanly.

*   **Risk Profile PR #481 Review Fixes, E2E Stabilization & Asset Cleanup (Issue #76 / PR #481) (Updated 2026-07-16):**
    - **Database Migration:** Switched from `sa.text('now()')` to `sa.func.now()` to ensure cross-database compatibility with SQLite.
    - **Frontend State Load:** Wrapped `localStorage` parsing for `answers` in a `try-catch` block, and added bounds and type validation for `currentStep` in `RiskQuestionnaireWizard.tsx`.
    - **Backend Schema Constraints:** Implemented question-specific option mappings in `validate_answers` inside `backend/app/schemas/risk.py` to prevent validation of invalid options for questions with fewer choices.
    - **UI Correction:** Adjusted maximum score display denominator in `RiskProfileResults.tsx` to `/ 47`.
    - **Asset Cleanup:** Removed all extraneous files accidentally committed under `frontend/android/app/src/main/assets/public/*`.
    - **E2E Stabilization:** Added `skip_risk_redirect` sessionStorage/localStorage bypass to `DashboardPage.tsx` and explicitly exempted admin users. Configured Playwright globally in `playwright.config.ts` to pre-populate this flag to avoid test failures caused by onboarding redirects. Updated unit tests in `DashboardPage.test.tsx` to correctly mock `useAuth`.
    - **Verification:** Added backend integration test validating invalid question choices, and successfully ran full Postgres, SQLite, Jest, and Playwright E2E test suites (100% pass rate).

*   **Risk Profile 13-Question Grable & Lytton Upgrade (Issue #76) (Updated 2026-07-15):**
    - **Backend:** Updated validation schemas to require 13 answers (`q1` to `q13`), refactored scoring logic in `crud_risk.py` with standard G&L points and benchmarks (Conservative, Moderate, Growth, Aggressive), and updated all integration unit tests.
    - **Frontend:** Upgraded wizard questionnaire in `RiskQuestionnaireWizard.tsx` to display all 13 questions with localized INR (`₹`) currency, adjusted progress calculation to start at 0% complete, implemented `localStorage` progress caching to prevent losing state upon component unmounting, and added auto-redirect to `/risk-profile` on first login boarding in `DashboardPage.tsx`.
    - **Responsiveness:** Corrected vertical overflow layout clipping of the sidebar navigation menu in `NavBar.tsx` and updated mobile header title mapping.
    - **Verification:** All Jest and backend integration tests passed successfully with zero linter errors.

*   **Benchmark Service Test Coverage (Issue #371) (Updated 2026-07-14):**
    - **Backend Fix:** Added comprehensive unit tests in `backend/tests/unit/backend/test_benchmark_service.py` verifying outflow/withdrawal reduction ratios, clamping negative invested amounts to zero under highly profitable sales, synthetic transactions generated for FDs and RDs (including interval mapping checks), and correct handling/ignoring of all other transaction types (`RSU_VEST`, `CONTRIBUTION`, `COUPON`, `DIVIDEND`, `BONUS`, `SPLIT`, etc.).
    - **Verification:** Achieved 100% statement and branch coverage of the outflow block in `_simulate_daily`. Verified all tests pass successfully in the test container with clean ruff check linting.

*   **Sell Modal Portfolio Scoping (Issue #442) (Updated 2026-06-11):**
    - **Backend Fix:** Updated `crud.transaction.get_available_lots` to accept and filter by `portfolio_id`. Modified the `/available-lots/{asset_id}` GET endpoint to accept `portfolio_id` as a query parameter and added authorization checks to verify portfolio ownership. Passed `portfolio_id` to `get_available_lots` during auto-FIFO linking in `create_with_portfolio`.
    - **PR Review Optimization:** Optimized the portfolio ownership check by querying only the `user_id` column instead of fetching the entire model instance. Removed the redundant database-level `.order_by(...)` clause in `get_available_lots` since transactions are sorted in Python.
    - **Frontend Fix:** Modified the `getAvailableLots` API service function to pass `portfolio_id`. Updated `TransactionFormModal` to supply the active `portfolioId` and added it as a dependency in the useEffect fetch block.
    - **Regression Test Coverage:** Created `test_get_available_lots_multi_portfolio` verifying correct filtering of available lots by portfolio, IDOR security permissions (403), and non-existent portfolio handling (404). Fixed PEP8 line length warnings (E501) across code files and tests.

*   **Transaction Restore Robustness (PR #457 Review / Issue #441 Follow-up) (Updated 2026-06-09):**
    - **Backend Fix:** Refined helper functions `_serialize_date` and `_parse_date` in `backend/app/services/backup_service.py` to support date/datetime objects and ISO strings. Serialized all transaction dates to strings during key generation for sorting to prevent `TypeError` when comparing date and datetime objects. Normalized transaction types to uppercase (e.g., converting `"sell"` to `"SELL"` and `"Buy"` to `"BUY"`) to prevent enum validation issues during restore.
    - **Regression Test Coverage:** Added `test_backup_restore_robust_sorting` to `test_backup_restore.py` to verify sorting and ingestion of mixed-format backup data.

*   **Transaction Sorting during Restore (Issue #441) (Updated 2026-06-07):**
    - **Backend Fix:** Updated `restore_backup` in `backend/app/services/backup_service.py` to sort transactions before processing. Sorting is chronological by `transaction_date`, and for identical dates, acquisitions (e.g., `BUY`, `CONTRIBUTION`) are processed before disposals (`SELL`). This ensures that the database has sufficient holdings recorded before a `SELL` transaction is processed.
    - **Integration Test Coverage:** Added `test_backup_restore_shuffled_transactions` to `test_backup_restore.py`, verifying that restore completes successfully even when the backup transactions are shuffled out of order.

*   **PPF Interest Transaction Security (Issue #440) (Updated 2026-06-07):**
    - **Backend Protection:** Implemented checks in `PUT /api/v1/transactions/{transaction_id}` and `DELETE /api/v1/transactions/{transaction_id}` endpoints to reject updates or deletions of `INTEREST_CREDIT` transactions belonging to a `PPF` asset, returning a `400 Bad Request` HTTP error. Added defensive checks to ensure `transaction.asset` is not `None` before checking `asset_type`.
    - **Frontend Immutability:** Disabled the "Edit" and "Delete" buttons in the desktop `TransactionHistoryTable` and portfolio `TransactionList` views with explanatory tooltip titles. Hid the edit/delete options entirely in the mobile card-based `TransactionCard` view.
    - **DRY Refactoring:** Extracted the transaction helper functions (`isEditable`, `isDeletable`, `getDisabledTitle`) into a shared utility file (`frontend/src/utils/transaction.ts`) to avoid duplicate logic across frontend components.
    - **Verification:** Added `test_ppf_interest_credit_immutability` to the integration test suite, verifying both update and delete operations are rejected. Passed all backend and frontend unit tests cleanly.

*   **Asset Seeding & Classification Bug (2026-06-04):**
    - **Asset Misclassification Fix:** Resolved Git Issue #438 where regular stocks containing month-like substrings in their names (e.g., "Indraprastha Gas" containing "APR", "Amara Raja" containing "MAR") were incorrectly classified as `BOND`.
    - **In-Memory NSEScripMaster Mapping:** Implemented an in-memory `ISIN -> Series` lookup map populated from `NSEScripMaster.txt` first. This ensures BSE and NSE assets are classified based on the authoritative NSE Series column (e.g., `EQ`, `BE`, `SM`, `ST` mapped to `STOCK`), irrespective of the source exchange.
    - **Refined Heuristics:** Replaced aggressive substring matching with a precise word-boundary regex (`(\b|\d)(JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)(\b|\d)`) to isolate month names.
    - **Self-Healing Database Correction:** Embedded an auto-correction step inside the asset seeder startup that scans for and automatically corrects previously misclassified `BOND` assets to `STOCK`, deleting the orphaned child `Bond` records. Also created a standalone python script `fix_misclassified_bonds.py` to fix existing data on-demand.
    - **Verification:** Authored 6 regression tests verifying classification, cross-exchange mapping, and automatic database correction. Verified all 326 tests pass cleanly.

*   **Mobile UX Optimization & Backend Stabilization (2026-05-02):**
    - **Capital Gains Mobile Refactor:** Transitioned the `CapitalGainsPage.tsx` from horizontally scrolling tables to a responsive, card-based dual-layout. Implemented custom cards for Advance Tax, Realized Gains, Schedule 112A, Foreign Gains, and Dividends.
    - **Breakpoint Standardization:** Synchronized responsive breakpoints to `lg` (1024px) across the application to ensure consistent UI on tablets and large-screen mobile devices.
    - **Backend Bond Fix:** Resolved a critical `AttributeError` (missing `Bond` export in `app.schemas`) that was crashing the `search-stocks` and `watchlists` endpoints.
    - **Import Logic Hardening:** Enhanced transaction commit logic to provide more descriptive error messages (e.g., specific ticker names for "insufficient holdings" errors).
    - **CSS Standardization:** Purged non-standard utility classes and ensured alignment with the project's design system (standardized green/success tokens).
*   **Import Pipeline & NaN Robustness (2026-05-02):**
    - **Crash Resolution:** Fixed a critical `AttributeError` ('float' object has no attribute 'upper') occurring during the import preview phase when optional fields like ISIN were missing.
    - **Sanitization:** Implemented consistent NaN-to-None sanitization in the import endpoints to ensure Pydantic validation handles missing spreadsheet data correctly.
    - **CRUD Hardening:** Added defensive type-checking to `CRUDAsset` to prevent crashes when non-string values are passed to ticker or ISIN lookup methods.
    - **E2E Stability:** Resolved brittle test failures in `inactivity-timeout.spec.ts` by implementing flexible regex-based assertions for dynamic UI elements.
    - **Verification:** Successfully verified the fix with a passing E2E test suite covering the entire import, mapping, and commitment pipeline.
*   **Android Restoration & Pydantic v1/v2 Compatibility (2026-05-01):**
    - **Pydantic Compatibility:** Restored `pydantic_compat.py` and updated all backend schemas to support both Pydantic v1 (Android) and v2 (Server/Docker).
    - **Storage Migration:** Migrated import session storage from Parquet to JSON to resolve binary dependency crashes in the embedded Android environment.
    - **Security & Stability:** Restored Login Rate Limiting (PR #376) and verified IDOR protections (PR #423) remain intact. Fixed database authentication conflicts in the test environment.
    - **Mobile UI:** Restored and merged `MobileHeader`, `MobileNav`, and mobile-optimized layouts with the latest Admin dashboard updates.
    - **Verification:** Achieved 100% backend test pass (309/309) across both Postgres/Redis and SQLite/DiskCache (Android mode) environments, specifically verifying the rate-limiting engine on both.

*   **Android Build Consolidation & Test Alignment (2026-04-18):**
    - **Workflow Consolidation:** Integrated Android release and debug builds into `release.yml` and `test-builds.yml`; removed redundant `android-build.yml`.
    - **Test Alignment:** Updated `conftest.py` and test utilities to support `android` mode (SQLite/DiskCache) with consistent auth bypass logic.
    - **Verification:** Created `test_android_mode.py` and verified 300+ backend tests pass in `android` mode.
    - **Documentation:** Formalized FR14.4 and NFR14 for Android stability and native enablement. Documented battery/permission needs in `android_enablement_notes.md`.
    - **Environment:** Disabled verbose yfinance/httpx debug logging across backend and Android python entry points.
*   **Asset Seeding Consolidation & Regression Fixes (2026-04-16):**
    - **Seeding Refactor:** Created `financial_utils.py` to centralize date/URL/download logic previously duplicated in `cli.py`, `initialization_service.py`, and `admin_assets.py`.
    - **Capital Gains Security Fix:** Enforced strict `user_id` filtering in `CapitalGainsService` and secured API endpoints in `capital_gains.py` to prevent data leakage between users (Issue #408).
    - **FIFO Linking & Restoration:** Fixed `backup_service.py` to sort transactions chronologically during restoration and added automated background backfill in `initialization_service.py` to ensure data parity with the baseline.
    - **Sharpe Ratio Documentation:** Verified and documented the expected delta in Sharpe Ratio calculation due to data windowing changes.
    - **UI Parity:** Restored the premium Transaction History design on the Android branch and fixed duplicate React keys on the Capital Gains page.
    - **Diversification Fix:** Resolved "STOCK" vs "Stock" duplication and missing debt asset accounting in pie charts.
    - **Repository Cleanup:** Purged 10+ redundant temporary files and build artifacts.
    - **Lint Compliance:** Fixed 29 backend/frontend lint issues across multiple modules.
*   **Bond Metadata Sync, DateInput Fix & Android Dependency Stabilization (2026-04-15):**
    - **Bond Metadata:** Resolved a major issue where maturity dates were not updating during transaction edits. Added `updateBondByAssetId` and explicit sync in `TransactionFormModal.tsx`.
    - **DateInput Stabilization:** Fixed the "double-submit" validation lag and calendar synchronization issues.
    - **Android Dependency Fix:** Downgraded Capacitor and Vite to stable v6 releases to resolve persistent package conflicts. Aligned `appId` and incremented `versionCode` to 3 for successful upgrades.
*   **Android UI Polish, Percentage Scaling & Lint Resolution (2026-04-14):**
    - **Percentage Correction:** Fixed the "double-conversion" bug in `HoldingCard.tsx` where percentages were shown as 0.38% instead of 38%. Standardized centralized formatting across all Debt/Bond modals.
    - **Safe Area Support:** Enforced `pt-safe` padding in all drill-down modals and the mobile header for Android status bar compliance.
    - **Mapping UX:** Modularized the "Needs Mapping" logic into `MappingResolutionModal.tsx`, improving ergonomics on small screens.
    - **Lint Cleanup:** Resolved 6 frontend lint errors related to type safety (`any`) and direct DOM access in `DateInput.tsx`, `LogsPage.tsx`, and `MorePage.tsx`.
*   **App-Wide Mobile Card Parity & Import Stability (2026-04-13):**
    - **Mobile Card Parity:** Transitioned all remaining table-based layouts (Transactions, Dashboard, Watchlists, Aliases, FMV, Users, Interest Rates) into a premium card-based mobile interface with footer actions for better touch ergonomics.
    - **Import Session Robustness:** Fixed a critical `AttributeError` crash caused by `NaN` values in spreadsheet imports. Added defensive type-checking and sanitization to `crud_asset.py` and `import_sessions.py`.
    - **Flexible Date Input:** Created a reusable `DateInput.tsx` component supporting both manual typing and native date picking. Integrated it into `TransactionFormModal`, `AddAwardModal`, `InterestRateFormModal`, and `GoalFormModal`.
    - **Investment Style Analytics:** Resolved "Unknown" classification for equities; updated `AssetSeeder` and `crud_holding.py` to handle metadata enrichment correctly.
*   **Android v1.2.0-exp Initial Stabilization (2026-04-12):** 
    - Resolved `ValidationError` in `backup_service.py` by coercing date strings to `datetime`.
    - Implemented `pt-safe` layout spacing for Android status bar compliance.
    - Added internal User Guide navigation and GitHub community links.
*   **FD Lifecycle & Import Robustness (2026-03-31):** Stabilized the FD/RD lifecycle by redacting matured assets from Holdings while preserving their interest in the Portfolio Summary. Implemented synthetic transaction injection for the History tab with conditional Edit/Delete support. Fixed import session commit logic to re-raise `HTTPException` for clearer validation messaging.
*   **Comprehensive QA & User Guide (2026-03-27):** Exhaustive verification of the v1.2.0 release candidate. Validated Reliance (1:1 Bonus) and HDFC Bank (1:2 Reverse Split) sell transactions. Confirmed Section 112A Grandfathering using Actual Cost vs FMV Jan 2018 logic. Generated exhaustive platform documentation with localized media assets.
*   **Live Testing v1.2.0 Fixes (2026-03-23):** Completely stabilized the benchmarking engine to handle edge cases like absent Yahoo indices (Debt benchmark fallback) and extreme stock gains (via Lot-Based FIFO tracking). Fixed historical mathematical distortions in PPF, and matured FD/RD analytical models. Fixed `AssetSearchResult` to expose Bond metadata to the frontend.

*   **Advanced Benchmarking (FR6.3):** Implemented hybrid benchmarks (35/65, 50/50 equity/debt blends), risk-free rate overlay, and category-level (equity vs debt) XIRR comparison. Fixed XIRR calculation for category subsets to use actual current market value.
*   **Portfolio Delete Error Handling:** Catching FK constraint violations when deleting a portfolio linked to goals — returns a 409 Conflict with a user-friendly message instead of a 500. Frontend now displays this error via alert.
*   **Non-Market Asset Historical Chart:** Fixed multiple bugs where FDs, RDs, PPF, and Bonds showed `0` value on historical dates:
    *   Added `BOND` to `supported_types` for historical price fetching.
    *   Fixed PPF `process_ppf_holding` to support historical simulation without DB side-effects.
    *   Fixed early-return bug where FD/RD-only portfolios returned empty history.
    *   Fixed `Holding` schema crash for FDs/RDs missing an `account_number`.
*   **UI "No Data" Fix:** Category comparison no longer hides the entire component when a category has no transactions — keeps navigation elements visible.
*   **Desktop App Migration Fix:** Added `fmv_2018` to the manual schema migration script in `run_cli.py` to prevent startup crashes when upgrading the desktop app version.
*   **v1.2.0 Final Stabilization (2026-03-24):** Completed the comprehensive release preparation. Removed all legacy 'Buy Me A Chai' branding, synchronized all versioning to v1.2.0 across frontend and docs, and purged development-only statement files (PDFs, XLS) from the repository root. Standardized documentation by consolidating redundant handoff and roadmap files.

## 3. Implemented Functionality

### Core Features
-   **User Authentication:** Full setup, login, and session management.
-   **Administration:** Basic user management (CRUD).
-   **Portfolio Management:** Multi-portfolio support (CRUD).
-   **Transaction Management:** Full CRUD for transactions.

### Asset Class Support
-   **Equities:** Stocks, ETFs.
-   **Mutual Funds:** Indian MFs via AMFI.
-   **Fixed Income:**
    -   Fixed Deposits (FDs) - Cumulative & Payout.
    -   Recurring Deposits (RDs).
    -   Public Provident Fund (PPF).
    -   Bonds (Corporate, Government, SGBs, T-Bills) with manual coupon tracking.

### Key Features
-   **UML documentation:** Added `docs/uml_design.md` with System Architecture, ERD, and backend Class diagrams.
-   **Dashboard:** High-level summary, historical chart, asset allocation, and top movers.
-   **Daily Portfolio Snapshots:** Background cache of daily valuations to optimize history chart loading, including Desktop-mode scheduler support.
-   **Historical Chart Accuracy:** Fallback engine in `_get_portfolio_history` calculates values for non-market assets (FDs, RDs, PPF) on dates without snapshots, and treats Bonds as market-traded assets with historical prices.
-   **Consolidated Holdings View:** Grouped by asset class with sorting and drill-down for transaction history.
-   **Advanced Analytics:** Portfolio and Asset-level XIRR calculation.
-   **Advanced Benchmarking (FR6.3):**
    -   **Single Index:** Compare portfolio against Nifty 50 or Sensex.
    -   **Hybrid Benchmarks:** CRISIL Hybrid 35/65 and Balanced 50/50 blends.
    -   **Risk-Free Rate Overlay:** Dashed green line on chart showing compound risk-free growth.
    -   **Category Comparison:** Equity vs Nifty 50, Debt vs bond yield — with accurate XIRR using actual market values.
-   **Automated Data Import:** Support for Zerodha, ICICI Direct (Tradebook & Portfolio), MFCentral CAS, CAMS, KFintech, Zerodha Coin, and generic CSV files. Also includes **Fixed Deposit (FD) PDF imports** (HDFC, ICICI, SBI) with password protection support. Supports **asset alias mapping** with admin management (view, edit, delete) of all aliases. **Auto-creation of assets for ISIN tickers** ensures seamless onboarding of new funds.
-   **Watchlists:** Create and manage custom watchlists.
-   **Goal Planning:** Define financial goals and link assets to track progress.
-   **Mutual Fund Dividends:** Track both cash and reinvested dividends for mutual funds.
-   **Stock Dividend Reinvestment (DRIP):** Support for automatic reinvestment of stock dividends.
-   **Foreign Income Tracking:** Correctly handle dividends and coupons for foreign assets using historical FX rates.
-   **Foreign Stock & Currency Support:** Track assets in foreign currencies (e.g., USD). Portfolio values, analytics, and performance metrics are automatically converted and consolidated into your base currency (INR) using real-time and historical FX rates.
-   **Security & User Management:**
    -   Audit Logging Engine for key events.
    -   User Profile Management (name/password change).
    -   Inactivity Timeout to automatically log out users.
    -   Desktop-mode encryption support.
-   **UX Enhancements:**
    -   Privacy Mode to obscure sensitive values.
    -   Context-sensitive help links.
    -   Dark theme with user preference persistence.
-   **Exhaustive User Guide:** Comprehensive `USER_GUIDE.md` in `temp_qa_run/` featuring 50+ localized screenshots, transaction logs, and feature walk-through scripts.
-   **Capital Gains & Dividend Reporting:**
    -   Comprehensive Capital Gains reports for Schedule 112A (Grandfathered Equity) and Schedule FA (Foreign Assets).
    -   **Data Isolation:** Enforced strict user-level filtering to ensure users can only ever access their own Capital Gains data (Issue #408).
    -   **Dividend Report (FR 6.5):** Dedicated tracking for dividends, including Rule 115 compliant TTBR FX conversion for foreign assets (ESPP/RSU).
    -   Support for Tax Lot Accounting (Specific Identification) vs FIFO.
    -   Accurate taxation rules for Bond ETFs, International ETFs, and SGBs.
    -   **Authenticated Exports:** Universal `downloadCsv` utility to ensure CSV downloads via `window.open` alternative carry Auth tokens.

## 4. Architectural Improvements

-   **Pluggable Financial Data Service (NFR12):** The `FinancialDataService` has been refactored into a provider-based architecture (Strategy Pattern), making it easy to add new data sources. It currently supports AMFI (Mutual Funds), NSE Bhavcopy (Indian Equities/Bonds), and yfinance (fallback/international).
-   **Pluggable Caching Layer (NFR9):** The application supports both Redis and a file-based `DiskCache` for improved performance and deployment flexibility.
-   **Analytics Caching (NFR9.2):** Expensive analytics and holdings calculations are cached to improve UI responsiveness and reduce server load.
-   **Cache Invalidation:** `invalidate_caches_for_portfolio` deletes all range-specific dashboard history keys, portfolio analytics, holdings, and stale `DailyPortfolioSnapshot` DB records. Optimized with **bulk deletion (#420)** for significantly faster invalidation in large-scale operations like backup restores.

## 5. Known Issues & Active Bugs

-   **Historical Chart for Non-Market Assets:** Despite recent fixes, there may still be edge cases where FD/PPF/Bond values aren't fully accurate on historical chart dates. This is under investigation and will be addressed in a follow-up task.

## 6. Next Steps & Priorities

Based on the `product_backlog.md`, the next features to consider are:

1.  **Historical Chart Non-Market Asset Bug (follow-up):** Continue investigating and resolving any remaining edge cases for FD/PPF/Bond historical values.
2.  **Automated Data Import - Phase 3 (FR7):** Implement a parser for Consolidated Account Statements (MF CAS) to simplify Mutual Fund onboarding.
3.  **Forgotten Password Flow (FR1.6):** Implement a secure password reset mechanism.
## 7. E2E Test Stability Fix (2026-03-06)

-   **Issue #312:** Fixed `ppf-modal-verification.spec.ts` flaky failures (60% fail rate) caused by race conditions after PR #278 added analytics components to portfolio detail page.
-   **Key lesson:** Avoid `waitForLoadState('networkidle')` on pages with continuous API activity. Use targeted element assertions instead.
-   **Test-results debugging:** Added `test-results` volume mount to `docker-compose.e2e.yml` so `error-context.md` files persist on the host for analysis.

## 8. Dependabot Issue Fix (2026-03-08)

-   **Issue #324:** Fixed 16 security vulnerabilities opened by dependable last week (`tar`, `minimatch`, `rollup`, and `diskcache`).
-   **Frontend:** Updated packages via `npm update tar minimatch rollup` to resolve the vulnerable transitive dependencies.
-   **Backend:** Removed version constraints on `diskcache` and `ecdsa` as they raised `ResolutionImpossible` errors via `pip-compile` due to nonexistent PyPI distributions matching the GitHub Security Advisory versions exactly. Maintained backend testing parity for the fixed pip constraints.

## 9. v1.2.0 Documentation Overhaul

-   **Summary:** Completely audited and rewrote the `docs/` directory to prepare for the ArthSaarthi v1.2.0 release and onboarding of new developers.
-   **Key Updates:** 
    - `docs/database_schema.md` (formerly `mvp_database_schema.md`) was rewritten to reflect the exact v1.2.0 active PostgreSQL schema, including all new tables (Bonds, Tax Lots, Watchlists).
    - `docs/ui_ux_design.md` was updated with ASCII wireframes for the new Consolidated Holdings Table and the multi-step Data Import Wizard.
    - `docs/code_flow_guide.md` was updated with comprehensive Mermaid Sequence Diagrams for standardizing all documented request lifecycle traces (Add Transaction, Import Pipeline, Analytics, Audit Logging, Privacy Mode, Analytics Caching, Capital Gains, Watchlists, Goal Planning, and Daily Snapshots).
    - `README.md`, `CONTRIBUTING.md`, and `developer_guide.md` were overhauled to strongly emphasize the mandatory AI developer rules (from `GEMINI.md`) and detail the new Desktop build pipeline.

    - **Status:** ✅ **Stabilized**. Android builds are now resilient to Yahoo rate-limiting via dynamic header rotation and global inter-request throttling.
    - **Next Task:** Final verification of the experimental Android APK in a production environment.

## 10. Security Fix - Missing Authorization on Tax Reports (2026-04-29)

-   **Issue #423:** Fixed a critical IDOR vulnerability on the Capital Gains and Dividends report endpoints.
-   **Vulnerability:** The endpoints lacked the `get_current_user` dependency, allowing unauthenticated access and cross-tenant data exposure.
-   **Fix:** Added the necessary authentication dependency and ensured that the underlying data queries strictly filter by `user_id` to enforce tenant isolation.
-   **Service Hardening:** Identified and fixed a secondary data leak in `CapitalGainsService._calculate_demerger_ratios` where buy transactions were missing user-scoping.

## 11. Sell Modal Tax Lot Split Adjustment (2026-06-15)

-   **Issue #443:** Fixed tax lots in the Sell modal showing the original purchase quantity instead of the split-adjusted quantity.
-   **Fix:** Refactored `get_available_lots` in `crud_transaction.py` to replay `SPLIT` transactions chronologically on existing tax lots, adjusting both quantities and prices. Included a flooring mechanism for INR assets to prevent fractional share allocations.
-   **PR Review & CI/CD Optimizations:**
    - Pre-fetched asset currency outside the transaction processing loop to optimize database access and avoid N+1 queries.
    - Added a defensive check (`tx.quantity > 0`) to prevent division by zero in the split ratio calculations.
    - Applied `@pytest.mark.usefixtures("pre_unlocked_key_manager")` decorators to the first two split tests to resolve KeyManager failures in SQLite encrypted (Desktop) test environments.
-   **Verification:** Implemented unit/integration tests covering base split quantity/price adjustments, subsequent FIFO matching, INR flooring, and reverse stock splits (ratio < 1) for both INR and USD assets. Verified that all 332 backend and 188 frontend tests pass under all SQLite (encrypted and plain) and PostgreSQL environments, along with linting checks.

## 12. PPF Account Collision Prevention (Issue #444) (Updated 2026-06-20)

-   **Issue #444:** Prevent globally unique ticker symbol violations when creating PPF accounts for different users with the same account number.
-   **Fix:**
    -   **Backend Ticker & Optimization:** Updated `create_ppf_and_first_contribution` in `crud_asset.py` to generate user-specific PPF ticker symbols (`PPF-{user_id_short}-{account_number}`). Optimized database queries by fetching only the `user_id` scalar instead of loading the entire `Portfolio` model instance.
    -   **Strict Backup & Restore Isolation:** Modified `restore_backup` in `backup_service.py` to remove legacy fallbacks to the generic `old_ticker` during asset resolution and transaction lookup, enforcing strict user-specific ticker matching to ensure complete user data isolation and prevent potential data leaks.
-   **Verification:** 
    -   Implemented multi-user collision and backup/restore tests in `backend/app/tests/api/v1/test_ppf_multi_user.py`.
    -   Updated the legacy backup/restore tests in `backend/app/tests/api/v1/test_backup_restore.py` to align assertions with the new user-specific PPF ticker formatting.
    -   Verified that all 335 backend tests pass successfully in both SQLite and Postgres/Redis environments, and the code compiles without linting errors.

## 13. Revert PPF Interest Rate for Q2-2026 (Issue #445) (Updated 2026-06-21)

-   **Issue #445:** Revert the end date for the last PPF interest rate entry back to 2026-06-30 (Q2-2026) and add validation tests.
-   **Fix:**
    -   **Reverted PPF Interest Rate End Date:** Reverted the end date in `backend/app/db/seed_data/ppf_interest_rates.py` back to `2026-06-30` (representing Q2-2026) instead of `2026-03-31`.
    -   **Added Seed Data Verification Tests:** Implemented a verification test (`test_seed_interest_rates_correctness` in `test_admin_interest_rates.py`) to programmatically ensure interest rate seed data has no gaps, overlaps, contains only non-negative rates, is sorted chronologically, covers up to at least Q2-2026, and successfully seeds database tables.
-   **Verification:** Verified that the new tests and the entire backend test suite pass without issues in both SQLite and Postgres environments, and passes strict ruff lints.

## 14. Risk Profile Questionnaire (Issue #76 / FR12.1) (Updated 2026-07-14)

-   **Issue #76 (FR12.1):** Implement the Risk Profile Questionnaire.
-   **Fix:**
    -   **Database Schema:** Created the `user_risk_profiles` table, storing answers as column-level encrypted JSON via `EncryptedString` in desktop SQLite database.
    -   **Backend CRUD & API:** Added schemas, endpoints (`GET /api/v1/risk/` and `POST /api/v1/risk/`), and CRUD operations to calculate the risk score and classify the user (Conservative, Moderate, Growth, Aggressive).
    -   **Frontend UI:** Implemented a multi-step questionnaire wizard with progress tracking, options cards, and back/next navigation, plus a results page visualizing the score and target allocation.
    -   **Verification:** Authored backend integration tests (`test_risk.py`) verifying CRUD, validation, endpoints, and updates. Verified frontend compiles and builds successfully.

## 15. Android Pydantic V1 Compatibility Fixes (Updated 2026-07-30)

-   **Issue:** Android build crashes/malfunctions on Chaquopy (which runs Pydantic v1.10.13) due to Pydantic v2 incompatibilities in model configuration and forward references.
-   **Fixes:**
    -   **Strict Pydantic Version Check:** Discovered that importing `ConfigDict` did not throw an `ImportError` under Pydantic V1 (it was present internally in `pydantic.config`), bypassing try-except checks. Standardized all schemas to check `from pydantic.version import VERSION` to resolve import namespaces dynamically.
    -   **Eager Forward References:** Appended `update_forward_refs()` calls to the bottom of `goal.py` and `capital_gains.py` to compile ForwardRefs eagerly under Pydantic V1.
    -   **Config Fallback Block Standardization:** Added standard Pydantic V1 (`class Config: orm_mode = True`) and V2 (`model_config = ConfigDict(from_attributes=True)`) compatibility blocks to all database schemas: `AssetAlias`, `AuditLog`, `Bond`, `FixedDeposit`, `RecurringDeposit`, `HistoricalInterestRate`, and `Holding` (including helper models `PortfolioSummary` and `PortfolioHoldingsAndSummary`).
    -   **Date Validator Fallback:** Added a pre-validator to `ParsedTransaction.transaction_date` in `import_session.py` to parse plain date strings on V1.
    -   **AuditLog & CapitalGains Exports:** Added `AuditLog`, `AuditLogCreate`, and `CapitalGainsSummary` imports and exports to `backend/app/schemas/__init__.py`.
    -   **Lint and Eslint Fixes:** Fixed long logging lines in `session.py` and `benchmark_service.py`, moved imports to the top of schema files, and resolved a React Hook dependency warning in `AndroidSettingsCard.tsx`.
-   **Verification Script:** Authored `test_schemas.py` in the project root to compile and run from_orm/dict mock instantiation tests for all 16 database schemas. Verified 100% success rate (`Passed: 16, Failed: 0`) under a simulated Pydantic v1.10.13 environment.
-   **E2E Test Suite Resolution:** Resolved E2E test failures caused by `MobileSeedingSplash` hanging indefinitely during test execution when asset seeding is disabled (`ENVIRONMENT=test`). Updated `/api/v1/system/seeding-status` in `system.py` to bypass splash screen during testing mode. Full Playwright E2E suite executed via Docker Compose with 100% pass rate (`34 passed, 0 failed`).

## 16. Broker Direct API Import & ICICI Breeze Integration (Issue #569) (Updated 2026-10-26)

-   **Issue #569:** Direct Broker API Import enhancements: Zerodha Kite Connect API does not provide historical trade data or portfolio purchase dates (restricted to current-day order fills), whereas ICICI Direct Breeze API supports both multi-exchange demat portfolio holdings and historical trade book / order history.
-   **Fix:**
    -   **Zerodha API Import Deprecation:** Removed Zerodha Kite from direct API sync UI and disabled it on the backend sync endpoint (`/import-sessions/broker/sync`), redirecting users to import past transactions via Zerodha Console Tradebook CSV (which remains fully supported in ArthSaarthi).
    -   **ICICI Breeze Session Authentication:** Fixed `authenticate_session()` in `icici_breeze_provider.py` to transmit credentials inside the HTTP `GET` JSON request body (resolving `Request Object is Null` error caused by URL query parameters).
    -   **ICICI Breeze Holdings Multi-Exchange Support:** Updated `IciciBreezeProvider.fetch_holdings` to send required `exchange_code` payload in compact JSON body with dynamic SHA256 checksum, querying both NSE and BSE to aggregate all demat holdings.
    -   **ICICI Breeze Order List Integration:** Updated `fetch_trades` to query the `/order` (order list) endpoint across NSE and BSE with fallback to `/orderlist` and `/trades`.
    -   **Enhanced Order Parser:** Updated `parse_icici_api_payload` to parse order list fields (`order_datetime`, `status`, `average_price`), filter strictly for executed orders, and support multi-format timestamp parsing.
    -   **Streamlined UI:** Redesigned `BrokerApiSyncCard.tsx` exclusively for ICICI Breeze direct sync.
-   **Verification:** Backend unit and integration tests (415 passed, 3 skipped) and frontend Jest test suites (52 suites, 203 passed) all pass cleanly.



