# ArthSaarthi 1.5.0 User Handbook

Server web interface reviewed 29 November 2026

Use the linked contents below, or search this file with Cmd+F on macOS
or Ctrl+F on Windows and Linux. Search for a page name or exact control
label, such as **Duplicate**, **FD Maturity**, **XIRR**, or **Restore from Backup**.
The examples use invented holdings and amounts. Live quotes and edited
transactions may produce different results. This guide describes how the
app calculates and presents estimates. Reconcile figures with your source
statements and filings before relying on them for reporting.

## Contents

- [Getting started, navigation, themes, and activity receipts](#getting-started)
- [Dashboard, privacy, history, allocation, and movers](#dashboard)
- [Portfolios, holdings, valuation, and advanced analytics](#portfolios)
- [Transaction History, entry, lots, and corporate actions](#transactions)
- [Asset types, deposit maturity, and PPF](#asset-types)
- [RSU and ESPP](#employee-plans)
- [Import Transactions, statements, duplicates, and ICICI Breeze](#import)
- [Goals and projections](#goals)
- [Research & News and Analyze Concall](#market-research)
- [Watchlists](#watchlists)
- [Income & Tax Hub](#tax-readiness)
- [Capital Gains and Tax Reports](#capital-gains)
- [Profile & Settings, risk survey, and backup](#profile)
- [Administration](#admin)
- [Help, troubleshooting, and release highlights](#getting-help)
- [Glossary](#glossary)

<a id="getting-started"></a>

## 01. Getting Started

Sign in with your account email and password. If you need a Server Mode
account, contact your administrator. If the app opens **Risk Profile**,
complete the Risk Tolerance Profile and select **Submit**, then open
**Dashboard**. See [Profile & Settings](#profile) for questionnaire help.

### Record and verify your first transaction

Use this fictional purchase to practice recording a trade in a demo
portfolio.

1. Open **Portfolios → Create New Portfolio**. In **Portfolio Name**,
   enter **Demo Investing**, then select **Create**. Open the portfolio
   if the app leaves you on the portfolio list.
2. Select **Add Transaction**. Set **Asset Type** to **Stock**. In
   **Asset**, search for `INFY` and select **Infosys** with ticker
   **INFY**. Set **Transaction Type** to **Buy**.
3. Set **Quantity** to **10**, **Price per Unit** to **₹1,000**,
   **Date** to **5 November 2025**, and **Fees (optional)** to **0**.
   Enter `1000` in the price field, then select **Save Transaction**.
4. Open **Transactions** and choose **Demo Investing** in the
   **Portfolio** filter. Look for one **Buy** row dated **5 November
   2025**, with ticker **INFY**, quantity **10**, price **₹1,000**,
   and **Total Value (INR)** of **₹10,000**. If the row is missing,
   check the portfolio and clear any asset, type, or date filters.
5. Reopen **Demo Investing** and check that **Holdings** shows 10 INFY
   shares. Open [Dashboard](#dashboard) for the combined view across
   portfolios. The current value can differ from the ₹10,000 purchase
   total because it uses the available market price.

![Light mode Add Transaction form showing the Stock and Buy fields used in the worked example](user_guide/assets/18-add-transaction.jpg)

### Try a statement import

1. Create a separate empty portfolio, such as **Demo Import**, and
   download the [Generic CSV sample](user_guide/assets/Handbook_Demo_Generic_Import.csv).
2. Open **Import**. Under **Select Portfolio**, choose **Demo Import**.
   Set **Statement Type** to **Generic CSV**.
3. Select **Upload a file**, choose the CSV, then select
   **Upload and Preview**. An empty portfolio should show
   **New Transactions (3)**.
4. Review the ticker, date, quantity, and price on each row. Read
   [Reviewing potential duplicates](#import-duplicates) before selecting
   **Commit 3 Transactions**. Then open **Transactions**, select the
   same portfolio, and verify the three saved rows.

For actual Zerodha or ICICI Direct trades, download the tradebook
from your own broker account and choose the matching **Statement Type**.
See [Import Transactions](#import) for the supported exports.

### Before you start

The steps above follow the Server Mode web interface. Choose the setup
that matches your installation.

| Setup | What to expect |
| --- | --- |
| Server Mode | Sign in to your hosted instance. A fresh installation may show a first-user administrator setup screen. |
| Desktop Mode | Use the local single-user app. Server user-management controls may be hidden. |
| Android | Follow the same workflows where available. Menu placement and feature availability can differ from the server web interface. |

### Find your way around

- Open **Markets & Research** for [Research & News](#market-research)
  and [Watchlists](#watchlists).
- Open **Tax & Income** for [Income & Tax Hub](#tax-readiness) and
  [Capital Gains](#capital-gains). [Administration](#admin) appears
  for authorized accounts.
- Choose **Light**, **Auto** (system theme), or **Dark** in the app
  header. Select **Help for this section** where shown to open the
  matching [help topic](#getting-help).
- Open **Automated Activity Receipts** to check whether the app already
  recorded an event before entering it yourself.
- Use **Profile & Settings → Data & System → Download Backup** to
  [export a copy of your data](#backup-restore). Select **Logout**
  when you finish on a shared device.

<a id="dashboard"></a>

## 02. Dashboard

![Light mode demo Dashboard with summary cards, the 30-day Portfolio History chart and Portfolio Value legend, and the full Asset Allocation pie with TCS and INFY legend entries](user_guide/assets/01-dashboard.jpg)

1. Open Dashboard to see combined values for your portfolios.
2. Read Total Value, Unrealized P/L, and Realized P/L. Open a portfolio
   for the positions and transactions behind an amount.
3. Change the Portfolio History range. Inspect allocation and movers
   for the current view and drill into the relevant portfolio for details.

<a id="dashboard-summary-cards"></a>

### Summary cards

Total Value is the tracked portfolio value based on available valuations.
Unrealized P/L is the gain or loss on positions still held. Realized P/L
is based on completed disposals. These measures answer different questions.
Check quantities, prices, currencies, and cost basis when a total surprises you.

<a id="dashboard-portfolio-history"></a>

### Portfolio History

Select 7D, 30D, 1Y, or All. The curve shows recorded portfolio values over
time. Contributions, withdrawals, and market changes can all move it.
An account with a short history may have few or no recorded points.

<a id="dashboard-asset-allocation"></a>

### Asset Allocation

Read the legend and chart together. Inspect a slice to see its share or
value when displayed. Small positions can be grouped as Other. A holding
with no positive value can be absent from the chart even when its units
appear in Holdings.

<a id="dashboard-top-movers"></a>

### Top Movers

Read Top Gainers and Top Losers for the displayed time window. Check the
underlying quote when an asset is absent or the move looks stale.

<a id="privacy-mode"></a>

### Privacy Mode

Select the eye control to mask sensitive dashboard figures. The history
chart has a privacy placeholder and allocation tooltip values are masked
in Privacy Mode. Before sharing a screen, verify every visible panel,
tooltip, and account label. Use a demo account for documentation images.

Example. If you buy a position for ₹10,000 and its market value rises to
₹11,500, the ₹1,500 gain is unrealized while you hold it. A later sale
produces a realized result on the quantity sold.

<a id="portfolios"></a>

<a id="managing-portfolios"></a>

## 03. Portfolios and Holdings

![Demo portfolio with the Additional actions menu open](user_guide/assets/08-portfolio-actions.jpg)

<a id="creating-portfolio"></a>

### Creating a Portfolio

1. Open Portfolios and select Create New Portfolio. Enter a name and
   select Create. Select a portfolio name to open it.
2. Read the summary and Holdings. The available groups depend on the
   portfolio's assets. Select an asset row or name to see its detail.
3. Use **View History** to inspect transactions for this portfolio and
   **Add Transaction** for new records and corporate actions. Use
   **Additional actions → Add ESPP/RSU Award** for employee awards.

<a id="deleting-portfolio"></a>

### Deleting a Portfolio

Use the delete action on a portfolio card after checking the account,
name, and backup. Deleting a portfolio removes its data.

Holdings reference. Check remaining units, average price and cost basis,
latest available quote or NAV, current value, and P/L. A quote of N/A
means a price is unavailable. For stocks and mutual funds, the app uses
zero as current value for an unavailable price. Check the holding and
symbol before interpreting the apparent loss. An unlisted security can
have units and acquisition history without a live price.

Holding detail. Review transaction history, buy lots, and performance
figures. XIRR annualizes dated cash flows. The portfolio XIRR label
**Excludes trade fees** describes its gross cash-flow convention. Check
the convention of any other return figure before comparing it with net P/L.
A short holding period can produce an unusually large annualized result.

![Current Holdings Breakdown with remaining units and transaction history for the synthetic INFY holding](user_guide/assets/19-holding-lots.jpg)

Advanced Analytics. Open Diversification Analysis and inspect By Asset
Class, By Geography, By Market Cap, By Sector (Equities), By Industry
(Equities), and By Investment Style (Equities). A group can be unavailable
when holdings lack the classification. In Benchmark Comparison, use
Select benchmark and read overlapping dates, the comparison chart, and
summary metrics such as Alpha where shown. Portfolio and benchmark
results can change with the chosen time range and available price data.

![Light mode Diversification Analysis with all six demo portfolio pie charts and their legends](user_guide/assets/20-portfolio-diversification.jpg)

![Light mode Benchmark Comparison showing portfolio and Nifty 50 XIRR, Alpha, and the chart with both axes and legend entries](user_guide/assets/21-portfolio-benchmark.jpg)

Example. The demo fixture leaves 7 INFY shares and 5 TCS shares. Their
remaining cost basis is ₹7,000 and ₹11,250. At capture, the portfolio's
XIRR was 12.04%. Current holding XIRR was 14.13% for INFY and 13.36%
for TCS. The remaining lots had CAGRs of 14.11% and 13.33% respectively.
These figures change with quotes and the valuation date. A positive
annualized return can coexist with a negative day's price change.
If a holding is missing, check the selected portfolio, transaction date
and direction, import mappings, and remaining units.

<a id="transactions"></a>

<a id="managing-transactions"></a>

## 04. Transactions

![The updated synthetic trades and example FD activity in Transaction History](user_guide/assets/03-transaction-history.jpg)

### Transaction History

1. Select Transactions, then choose Portfolio. Choose Asset after the
   portfolio has loaded. Keep All Assets for the full set.
2. Choose Type and use the date controls to narrow the results. The
   live type list includes Buy, Sell, Dividend, DRIP, Coupon, Split,
   Bonus, Merger, Demerger, RSU Vest, and ESPP Purchase. It has no
   dedicated FD Deposit or FD Maturity filter.
3. Review each row's date, asset, type, quantity, price, and total. Use
   pagination when present. Use Reset to clear filters.
4. Use Edit to correct a record. Review the consequences before selecting
   Delete and confirming, especially if related lots or actions exist.

<a id="adding-transaction"></a>

### Entering a transaction

![Add Transaction form showing the controls for a stock purchase in the demo portfolio](user_guide/assets/18-add-transaction.jpg)

1. Open Portfolios → your portfolio → Add Transaction.
2. Select the asset type. Search for the asset by ticker or name. Confirm
   the exchange, identifier, or fund plan before selecting a result.
3. Choose the transaction type. Complete the date, units, unit price,
   currency, fees, and any fields displayed for the selected type.
4. Select Save Transaction. Check both Transaction History and Holdings.
5. For a sell, check your available units on that date and any lot controls.
   FIFO uses oldest available units first. When an applicable screen offers
   another method or specific lots, confirm the selected lots before saving.
   Check filing treatment separately from the record-entry workflow.

Examples. Buy 10 at ₹1,000, then sell 3 at ₹1,150 with fees zero. Sale
proceeds are ₹3,450 and the sold lot basis is ₹3,000, giving a gross gain
of ₹450. Seven units and ₹7,000 of cost basis remain. For a USD example, a purchase of
10 shares at $100 with USD/INR 80 costs ₹80,000 before fees. A sale of
4 shares at $110 with rate 82 yields ₹36,080 before fees. The proportional
INR acquisition basis is ₹32,000 in this single-lot example. Compare
displayed native amounts, applicable exchange rates, and how the report
expresses the gain. A tax report may use a different conversion convention.

### Corporate actions

1. Open **Add Transaction**, select the source asset, set **Transaction
   Type** to **Corporate Action**, then choose **Action Type**.
2. For **Dividend**, enter the cash details and use **Reinvest Dividend?**
   when the distribution buys additional units. For **Stock Split** and
   **Bonus Issue**, confirm the date and ratio against the notice.
3. For **Demerger/Spin-off**, enter **Record Date**, **Demerger Ratio
   (new:old)**, **Cost Allocation to Demerged (%)**, and **Demerged
   Company Ticker**. For **Merger/Amalgamation**, confirm the destination
   security and enter the announced exchange ratio in the displayed fields.
   For **Ticker Rename**, verify the replacement ticker and effective date.
4. Select **Save Transaction**. Verify resulting units and basis in both
   Holdings and Transaction History. Check **Automated Activity Receipts**
   before adding an event that the app may already have recorded.

Examples. A 2-for-1 split on 10 shares with ₹1,000 basis leaves 20 shares
with ₹50 per share and unchanged total basis. For a demerger followed by
a merger, start with 100 parent shares at ₹100 and one destination share
at ₹10. A 1-for-2 demerger allocating 25% of the parent's basis adds 50
destination shares with ₹2,500 in basis. A later 1-for-4 merger of the
remaining 100 parent shares adds 25 more destination shares and transfers
₹7,500 of basis. The destination ends with 76 shares and ₹10,010 total
basis. Enter the events on their respective dates and verify the first
event before entering the second.

Troubleshooting. An empty list can be a portfolio, asset, or date mismatch.
An oversell can occur when a buy was dated after a sell or opening holdings
are incomplete. Fix the source history before repeating the sell.

<a id="asset-types"></a>

## 05. Asset Types

Stocks, ETFs, and foreign equities. Select the appropriate supported type
in Add Transaction. Confirm exchange, ticker, currency, units, trade price
and fees. Review quote availability, lot dates, and FX in the holding view.
Example. Two stocks with similar tickers can belong to different exchanges.
Verify the listed company and currency before selecting either.

Mutual funds. Search for the exact plan and option. Confirm identifiers and
units against the statement. Enter purchase or redemption using the relevant
NAV and date. Distinguish direct and regular plans and growth and payout
options. If a NAV is unavailable, check the fund mapping and transaction
history before changing data.

Bonds. Search for the security and enter the investment using the required
fields. Confirm face value, coupon rate, coupon schedule, and maturity
against the issuer. Inspect the bond holding after saving. Review coupon
activity and maturity redemptions in history and receipts. Example. The
annual coupon amount at 8% on ₹10,000 face value is ₹800 before any frequency
or schedule adjustments. Market value can differ from face value.

<a id="tracking-fixed-deposits"></a>

### Fixed deposits

1. Select Add Transaction → Fixed Deposit, or choose the matching FD
   statement in Import.
2. Enter institution, principal, annual rate, start and maturity dates,
   compounding frequency, and payout frequency when shown. Verify the
   inputs against the deposit advice. Save.
3. Open Holdings → Deposits and select the deposit. Compare principal,
   accrued or current value, projected maturity, and any payout history.
4. For a matured deposit, open **Transactions**, select the same
   **Portfolio**, and leave **Type** on **All**. Use **Start Date** and
   **End Date** to narrow the list. Look for **FD_DEPOSIT** and
   **FD_MATURITY**, compare the **Total Value (INR)** amounts, and use
   **View details** to confirm the asset and date. Review these records
   before entering another maturity event.

![Transaction History with the ₹10,000 synthetic deposit and the ₹10,799.43 maturity row](user_guide/assets/10-fd-maturity-history.jpg)

The demo records show a ₹10,000 deposit and a recorded maturity amount of
₹10,799.43. A simplified example using exactly one annual interest period
at 8% gives ₹10,800. Compare the recorded result with your deposit advice
and check the dates, compounding and payout settings if amounts differ.

<a id="tracking-recurring-deposits"></a>

### Recurring deposits

Choose Recurring Deposit. Enter institution, installment, start date,
tenure, rate, and compounding where offered. Open Deposits to see the
detail and projected maturity. For ₹1,000 paid twelve times, total
scheduled contributions are ₹12,000. Interest depends on when each
installment is credited. Verify elapsed payments before reconciling value.

<a id="tracking-ppf"></a>

### PPF

Choose PPF Account. On first setup, enter the institution, opening date,
account details, and first contribution. For later contributions select the
existing account and enter the amount and date. Find the Government
Schemes section and open its passbook for balances, contributions, and
interest credits. If credits differ, check the contribution date and the
app's configured rates for that period. Keep account numbers outside
screenshots and support attachments.

<a id="employee-plans"></a>

<a id="espp-rsu"></a>

## 06. Employee Awards

1. Open the portfolio → Additional actions → Add ESPP/RSU Award.
2. For an RSU vest, supply stock, vest date, quantity, and vest-date fair
   market value. Record sell-to-cover if it applies and reconcile gross
   units, units withheld or sold, and remaining units.
3. For an ESPP purchase, enter stock, purchase date, quantity, purchase
   price, and purchase-date FMV in the fields shown.
4. Review the recorded lot and the related transactions. When shares are
   sold later, check the lot and basis with the award and sale statements.

Example. A 10-share vest and a 3-share sell-to-cover leaves 7 shares in a
simplified example. Verify dates, currency, FMV, and net share quantity.
If basis looks wrong, check whether the purchase price, FMV, or withholding
amount was entered into the wrong field.

<a id="import"></a>

<a id="importing-transactions"></a>

## 07. Import Transactions

![Generic CSV Import Preview with three new trades in the empty Handbook Import Preview Demo portfolio](user_guide/assets/02-import-preview.jpg)

1. Open Import. Under Select Portfolio, choose the target account portfolio.
2. Choose Statement Type using the exact report name below. Select Upload
   a file, choose the file, then select Upload and Preview.
3. If the app prompts to unlock an encrypted PDF, enter the document
   password. Keep the password and the statement out of support images.
4. In Import Preview, review New Transactions, duplicates, mapping
   requirements, and invalid rows when present. Check dates, quantities,
   prices, fees, instrument and direction. For deposits reconcile
   principal, maturity values and dates against the advice.
5. For a row requiring mapping, use the offered Map Ticker action, look
   up the exact security or scheme, verify its identifier and select the
   matching asset. Leave uncertain rows unselected. Confirm what status
   they move to after mapping.
6. Review selected rows and the count on Commit. Duplicates are typically
   left unselected. Re-importing the same file should not add those rows
   by default. An explicit override can create an extra record. Verify
   why a flagged row should be included before selecting it.
7. Commit, open Transactions, choose the same portfolio and date range,
   and match the persisted rows. For FD imports also inspect Deposits.
   If a response is interrupted, check history before repeating the commit.

<a id="import-duplicates"></a>

### Reviewing potential duplicates

Compare flagged rows with **Transaction History** for the selected
portfolio. Check the ticker, date, transaction type, quantity, and unit
price. Leave matching rows unselected. If all rows are duplicates,
**Commit 0 Transactions** is disabled by default. Select a flagged row
only after verifying that it represents a separate transaction.

Try [Handbook_Demo_Generic_Import.csv](user_guide/assets/Handbook_Demo_Generic_Import.csv)
as **Generic CSV**. An empty demo portfolio shows three new
rows. After committing, look for two buys (₹10,000 and ₹11,250) and
one sale (₹3,450), with zero fees. Previewing the same file again in
that portfolio should show **Potential Duplicates (3)** and a disabled
**Commit 0 Transactions** button.

![Generic CSV preview in Handbook Demo Portfolio with three potential duplicates and disabled Commit](user_guide/assets/07-duplicate-preview.jpg)

### Statement Type reference

| Statement Type | Asset Class & Notes |
| --- | --- |
| **Generic CSV** | Use the [sample header](user_guide/assets/Handbook_Demo_Generic_Import.csv) and enter dates as `YYYY-MM-DD` |
| **Zerodha Tradebook (CSV)** | Download the equity tradebook CSV from your Zerodha account and upload it in its original format |
| **ICICI Direct Tradebook (CSV)** | Download the tradebook CSV from your ICICI Direct account and upload it in its original format |
| **ICICI Direct Portfolio Equity (CSV/XLS)** | Supported equity portfolio export layout (file extension alone is insufficient) |
| **MFCentral CAS (XLSX) - Mutual Funds** | Consolidated mutual fund statement workbook |
| **CAMS Statement (XLSX) - Mutual Funds** | CAMS mutual fund transaction workbook |
| **Zerodha Coin (CSV/XLSX) - Mutual Funds** | Coin mutual fund transaction export |
| **KFintech Statement (PDF) - Mutual Funds** | KFintech mutual fund transaction PDF |
| **KFintech Transaction (XLS) - Mutual Funds** | KFintech mutual fund transaction workbook |
| **ICICI Securities MF (PDF) - Mutual Funds** | ICICI Securities mutual fund PDF |
| **Zerodha Dividend (XLSX) - Equity** | Equity dividend workbook |
| **ICICI DEMAT Dividend (PDF) - Equity** | DEMAT dividend statement |
| **HDFC Bank FD Statement (PDF) - FD** | HDFC Bank fixed deposit statement |
| **ICICI Bank FD Statement (PDF) - FD** | ICICI Bank fixed deposit statement |
| **SBI FD Statement (PDF) - FD** | SBI fixed deposit statement |

### Direct Broker API Sync (ICICI Breeze)

1. Open Profile & Settings → Broker Integrations and configure ICICI
   Breeze. Complete the provider's authentication steps and verify status.
2. Return to Import → Direct Broker API Sync (ICICI Breeze). Choose
   Target Portfolio and Import Mode.
3. Current Holdings Snapshot uses a snapshot date and current positions.
   The broker snapshot does not supply original buy dates. Check
   Import Date for All Holdings. Use Trade Book History when actual trade
   dates in the available history are needed.
4. Review the returned data and verify the saved rows before repeating.
   For Zerodha trades, choose the corresponding file upload option.
   Profile & Settings describes the separate Zerodha quote connection.

Troubleshooting. For zero rows, check the selected format, report subtype,
date range, and password. An alternate portfolio spreadsheet can have the
right extension and an unsupported layout. For missing sell lots, import
the opening holdings or earlier buys first. If a fund label is ambiguous,
match the plan, option, and identifier before committing. For an expired
broker session, re-authenticate in Broker Integrations and review the
portfolio before retrying.

<a id="goals"></a>

<a id="managing-goals"></a>

## 08. Goals

1. Open **Goals → Create Goal**. Fill **Goal Name**, **Target Amount**,
   **Target Date**, and **Expected Annual Return (%)**, then select **Create Goal**.
2. Open the goal. Select **Link Item**, choose a portfolio or search for
   an asset, and select **Link**. Confirm that it appears under **Linked Items**.
3. Compare **Current Amount**, **Projected Future Value**, **Required Monthly
   SIP**, **Goal Status**, and the **Growth Projection Path**. Review the
   return assumption, target date, and current value together.
4. Update targets or links when plans change. Review the goal before
   using its delete control.

![Create New Goal form for a fictional ₹1,00,000 education goal](user_guide/assets/11-goal-setup.jpg)

![Light mode Growth Projection Path with the Projected Value and Target Path lines, both legend entries, date and rupee axis labels, and the linked demo portfolio](user_guide/assets/12-goal-projection.jpg)

Example. ₹20,000 linked to a ₹100,000 target is 20% funded before any
projection. If the progress looks wrong, check linked holdings, current
quotes, valuation, and goal dates. A projection depends on its assumptions.

<a id="market-research"></a>

## 09. Research & News

![Research and News with category tabs and demo holding filters](user_guide/assets/04-research-news.jpg)

Open Markets & Research → Research & News. Choose All Holdings or select
a ticker to narrow the feed. Use the five tabs to separate the content.

- All Insights combines the available research categories.
- News & Pulse shows market news and company announcements.
- Broker Targets shows broker research, headline ratings, and targets
  when available. Open the source for call date, broker, and assumptions.
- Earnings Concalls shows recordings or filings and Analyze Concall.
- Quarterly Results shows selected company reporting articles and filings.

Click Sync Now once. It can run in the background for several minutes.
Read the final fetched and saved or updated counts and the provider
summary. A completion can list a failed provider. If a card names the
wrong issuer or period, open its source filing to confirm the company,
ticker and reporting period. Ticker tags and card labels are matched
automatically. Headline age and refresh time measure different things.

### Analyze Concall

1. Open Earnings Concalls, find the call and select Listen Concall Audio
   or Read Filing PDF when available. Verify the company and quarter.
2. Select Analyze Concall, then Transcribe & Analyze Audio for an
   audio-only item. The CPU estimate is 10–20 minutes. If the initial
   request stops waiting and the dialog reports background processing,
   let the periodic check run or use Refresh & Check Results.
3. To use the issuer transcript, select Paste Custom Transcript. Paste
   the discussion and Q&A text, then select Analyze Text. A saved report
   can offer Re-analyze with Custom Text.
4. Reopen saved output with View AI Insights. The source tag identifies
   audio-derived or user-pasted input. Read tone, hedging, aspect
   scores, risk flags, targets, and extracted takeaways when present.
5. Verify extracted financial amounts and periods in the official source.
   For example, the audio may preserve revenue but mishear a profit value.

Troubleshooting. Check holdings or watchlist coverage, the ticker filter,
and source availability for an empty feed. If analysis remains pending
after a page reset, revisit the card and check for View AI Insights before
starting again. Ask an administrator to check shared models if audio
analysis repeatedly fails.

<a id="watchlists"></a>

## 10. Watchlists

1. Open **Markets & Research → Watchlists**. Select **Create Watchlist**,
   enter **Watchlist Name**, select **Save**, and choose it under **My Watchlists**.
2. Select **Add Asset**, search by ticker or company name, choose the
   correct listing, and select **Add to Watchlist**.
3. Use the available list and row actions to switch lists, edit a list or
   remove tracked items. Watchlist membership alone records no trade.
4. Read quotes together with the timestamp and availability where shown.
   Check a particular ticker in Research & News for related cards.

![Light mode Demo Market Watch with TCS selected in Add Asset to Watchlist, showing the full name TATA CONSULTANCY SERVICES LTD.](user_guide/assets/13-watchlist.jpg)

If a company name is shortened in the watchlist table, open **Add Asset**
and select the matching search result to read the full name. Select
**Cancel** to close the dialog after checking the name.

Example. Create “Demo Market Watch” and add INFY and TCS. If a quote is N/A,
check the listing or source availability. Close the add dialog with
Cancel or Escape if you opened it by accident.

<a id="tax-readiness"></a>

## 11. Income & Tax Hub

Open Tax & Income → Income & Tax Hub. Use its three views.

### Income & TDS Ledger

1. Select + Add Source and identify the income source or category.
2. Select **+ Log Income Entry** and choose the source. Enter **Financial
   Year**, **Entry Date**, **Gross Amount (₹)**, and **TDS Deducted (₹)**.
   Review the calculated **Net Received (₹)** and enter optional notes.
3. For Salary, complete the relevant salary breakdown and HRA inputs
   where shown, including rent and the applicable location setting.
4. Select **Log Entry** and check **Defined Income Sources** and **Income Log Ledger**.

![Income & TDS Ledger with a fictional consulting source and gross, withheld and net amounts](user_guide/assets/14-income-tds-ledger.jpg)

Example. An entry with ₹10,000 gross and ₹1,000 TDS has ₹9,000 net if
there are no other adjustments. Compare the saved entry with your record.

### Tax Deductions (Chapter VI-A)

1. Open the tab and choose the financial year if offered.
2. Select **+ Log Tax Deduction**, choose **Deduction Section**, and enter
   the title, amount and payment date. Select **Save Deduction** and check
   **Tax Deduction Entries** and **Statutory Section Limits & Progress**.
3. Review which amounts the summary counts under each regime. Consult
   current filing guidance for the applicable year and your circumstances.

![Tax deductions tab showing one synthetic ₹2,500 entry and progress by section](user_guide/assets/15-tax-deductions.jpg)

Example. The demo uses one ₹2,500 entry. Check for duplication before
adding more entries.

### Tax Readiness Summary

1. Select the financial year and review Gross Income & TDS Credits
   and Chapter VI-A Deductions.
2. Compare Old Tax Regime and New Tax Regime estimates. Open relevant
   breakdowns and check the result against ledger records.
3. Use CSV Export and other export controls if shown in your build.

![Tax Readiness Summary with financial-year and export controls, both regime comparisons, and the supporting income and deduction totals](user_guide/assets/16-tax-readiness-summary.jpg)

Troubleshooting. If a figure is blank or inconsistent, confirm the
financial year, dates, source, and gross versus net input before retrying.

<a id="capital-gains"></a>

## 12. Capital Gains and Tax Reports

![Capital Gains tab showing fictional realized gains, the net taxable summary, exemption headroom, and the Loss Ledger control](user_guide/assets/05-tax-reports.jpg)

Open Tax & Income → Capital Gains. The screen is titled Tax Reports.
Check Financial Year and Tax Slab (%) where displayed. These controls
affect the estimate. They do not edit historical trade prices.

### Capital Gains tab

1. Choose the financial year. Review Total STCG, Total LTCG, the tax
   estimates, the Net Taxable Capital Gains Summary, and realized rows.
2. Select Loss Ledger to inspect eligible carry-forward entries or add
   a supported entry. Check financial year, category, and amounts against
   the records you intend to use.
3. Review Unrealized Capital Gains & Exemption Headroom and select
   View Lot Breakdown to inspect the acquisition date, holding period,
   remaining units, and estimated gain.
4. Inspect Tax-Loss Harvesting Opportunities and ITR-2 Schedule CG
   (Advance Tax Breakdown) when present. These views model or summarize
   amounts. A holding remains open until a transaction is recorded.
5. Select Export CSV where shown, then compare the exported year,
   categories, and sums with the screen.
Example. The synthetic sale in the demo fixture realizes ₹450 of gross
gain. Other years or recorded losses can change the report summary.

### Loss Ledger

1. From **Tax Reports → Capital Gains**, select **Loss Ledger** to open
   **Carry-Forward Capital Loss Ledger**.
2. Under **Add Brought-Forward Loss Record**, enter **Financial Year (FY)**,
   **Assessment Year (AY)**, the **ITR Filed On Time** selection, and the
   respective **STCL Amount (₹)** or **LTCL Amount (₹)**.
3. Select **Save Loss Entry**. Verify the saved year, amounts, filing
   status and **8-Year Meter** under **Brought-Forward Loss Records**.

![Carry-Forward Capital Loss Ledger showing one fictional record, all add-record fields, and the Close and Save Loss Entry controls](user_guide/assets/17-loss-ledger.jpg)

### Schedule FA (Foreign Assets)

Open the tab and select the period controls offered. Review the foreign
asset detail, issuer, currency and report values. Reconcile the units,
dates and money amounts from the statement before using an export.
### Dividend Report

Open the tab and review dividend dates, issuers, amounts, and currencies.
Check whether the source event was imported or entered manually. Review
the year and rows before exporting.
Troubleshooting. A lot can be missing because the buy was never recorded,
the symbol or dates differ, or the report window excludes it. A foreign
gain can be presented separately in native currency. Use the guidance
shown in the report for your chosen period, alongside source records.

<a id="profile"></a>

## 13. Profile & Settings

Account & Security. Open this tab, update permitted profile fields, and
select Save Changes. To change a password, use the fields in Change
Password and select Update Password. Use a password manager if appropriate.
If the control is disabled, check fields for changes or validation errors.

### Risk Profile

![First step of the demo Risk Tolerance Profile](user_guide/assets/06-risk-questionnaire.jpg)

Open the tab to start the 13-step Risk Tolerance Profile.
Choose a response and select Next. Use Back to review earlier answers.
At the end select Submit and read the result and any allocation summary.
A fresh account may be redirected here before reaching Dashboard.
The result reflects your answers and their scoring.

Broker Integrations. Choose the broker, complete only the credential
fields requested by your app and provider, and complete authentication.
Check the connection state and re-authenticate if the session expires.
Keep credentials out of backups you share, screenshots, and support logs.
See Import for the distinctions between Breeze snapshot and trade history,
Zerodha file import, and quote connectivity.

<a id="backup-restore"></a>

### Data & System


![Demo account Backup and Restore controls](user_guide/assets/09-backup-restore.jpg)

1. Open Backup & Restore and select Download Backup. Store the JSON
   somewhere private. The export can contain account financial data.
2. Before restoring, verify the active account and export its current
   data if it may be needed.
3. Choose the intended JSON in Import Data. Select Restore from Backup
   and review the confirmation. Restore replaces the current account's
   data. Confirm only after checking the destination and backup.
4. Reopen Portfolios and Transactions. Match sample rows, holdings and
   totals with the backup. If needed, re-export and compare the data.

AI & Intelligence is marked Coming Soon in this profile view. Use
Research & News for the current concall workflow. If a settings tab
or action is unavailable, check role, build, and deployment mode.

<a id="admin"></a>

## 14. Administration

Server administrators can open Administration from the app menu.
Availability of the controls differs in single-user deployments.
Use a separate demo or test account when writing examples.

<a id="user-management"></a>

### User Management

1. Open User Management and choose Create New User. Enter Full Name,
   Email and Password. Leave Administrator clear for a standard user.
2. Select Create User and verify the expected role. The table offers
   account edit and delete actions. Review the account identity, role
   and activity before changing or removing it.
Troubleshooting. Check duplicate email and password requirements. For a
missing Administration menu, confirm that the current account has access.

<a id="interest-rates"></a>

### Interest Rates

Open Interest Rates. Select the scheme or rate history available in
your build. Enter or edit the rate and effective date in the on-screen
form. Review overlapping periods before saving. Verify the effective
rate against the relevant scheme record before comparing PPF balances.

<a id="system-maintenance"></a>

### System Maintenance

- Asset Master Sync. Select Sync Assets. Read status and check asset
  search after completion. Respect any displayed cooldown. This refresh
  updates the asset reference data used by searches and mapping.
- Shared Edge ML Models. Use Refresh Model Status and review the
  FinBERT and Faster-Whisper availability. Confirm dependencies before
  removing a model. Removing a model may interrupt analysis for users.
- Cache & API Rate Limit Diagnostics. Review cache counters, hit ratio,
  and per-provider limit windows. Use Refresh to reread them. Flush Cache
  can cause later requests to fetch data again.
- Automated Tasks. Review job, next run and status. Use Activity History
  for completed runs and errors. Run Now triggers the chosen job. Pause
  affects future scheduled runs. The screen can show valuation snapshots,
  bond and stock corporate actions, and market research feed sync.
  Before a manual job, check history for an already active or recent run.

FMV Management. Open FMV 2018 Management and read About FMV 2018.
Use Seed from BSE/AMFI when the reference seed is needed and verify the
values for the instruments used by your reports. Compare a suspect value
with a reliable original source before using a tax estimate.

Symbol Aliases. Open Symbol Aliases and select Add Alias. Verify the
source label and canonical security, exchange, or fund plan before
saving. Test the affected import preview to confirm the intended mapping.
If the alias maps several unrelated assets, review its source and
identifier before import.

<a id="getting-help"></a>

## 15. Help and Release Highlights

Use the sidebar or press `Ctrl+F` (`Cmd+F` on macOS) to search by page name or control label, or click the **?** help icon inside the app to jump directly to the matching section. Before making bulk edits or restoring data, export a backup under **Profile & Settings → Data & System**.

### Quick troubleshooting index

- **Browser signs out:** Sign in again, reopen your workflow, and check **Transaction History** or saved results before repeating a commit.
- **Wrong figure:** Check transaction date, units, cost basis, quote or NAV, currency, and financial year, then compare with your source statement.
- **No portfolio or empty page:** Inspect the active account, portfolio selector, and date/asset filters.
- **Unexpected duplicate:** Review **Potential Duplicates** in Import Preview and compare against existing **Transaction History** before selecting rows.
- **PDF or file rejected:** Confirm you selected the exact **Statement Type** and entered any document password only in the upload prompt.
- **Sync reports a provider failure:** Read the completion banner for the affected feed, verify existing data, and retry or report the provider name.
- **Audio estimate looks wrong:** Open the official audio or filing PDF (`Read Filing PDF`) and verify the issuer, period, and exact numbers.
- **Missing feature or menu:** Check your deployment mode (**Desktop** vs **Server**), account role, and release version. Server administrators can inspect **Administration → System Maintenance** (**System Logs**, **Automated Tasks**, and **Shared Edge ML Models**).

### Reporting an issue

When reporting a bug to your server administrator or on GitHub Issues, include:

- App version, deployment mode (**Desktop** / **Server** / **Android**), and user role
- Page URL, active filters, and timestamp
- Expected vs. actual result, plus a minimal synthetic demo file or sanitized screenshot if reproducible

Note: Never include account numbers, passwords, API keys/secrets, tax identifiers, or unredacted personal financial statements in screenshots or bug reports.

<a id="whats-new"></a>

### What's New in v1.5.0

- **Market Research & Edge AI Concall Intelligence:** Portfolio-filtered **Research & News** (NSE/BSE filings, Trendlyne concalls, Yahoo Finance, broker targets), background **Sync Now** with provider status, and on-device **Faster-Whisper + FinBERT-Tone** concall analysis (Tone Divergence Alerts, Hedging Index, 4-Aspect Scorecards, Extractive Red Flags).
- **Direct Broker API Sync:** **ICICI Breeze** direct holdings/tradebook sync and **Zerodha Kite / ICICI Breeze** live market quote connectivity with encrypted credential storage.
- **Automated Tasks & Activity Receipts:** In-process background scheduler (`APScheduler`), Admin **Automated Tasks** dashboard, and **Automated Activity Receipts** for scheduled bond coupons, maturities, and stock corporate actions.
- **Navigation & Menu Reorganization:** Collapsible sidebar groups (**Markets & Research**, **Tax & Income**, **Administration**) and tabbed **Profile & Settings** (**Account & Security**, **Risk Profile**, **Broker Integrations**, **Data & System**, **AI & Intelligence**).
- **Admin, Security & Accessibility:** **AI Model Management**, **Cache & API Rate Limit Diagnostics**, admin JWT protection on system endpoints, **Privacy Mode** chart masking, and keyboard navigation (`Escape` to close dialogs, arrow keys on Dashboard range tabs).

<a id="glossary"></a>

## Glossary

| Term | Meaning in the handbook |
| --- | --- |
| **Cost basis / lot** | A lot is an acquisition record for a quantity of an asset. Its basis is the amount used when comparing those units with proceeds or value. Check how your view handles fees, currency and corporate actions. |
| **LTP / NAV** | Last traded price for a traded security and net asset value per unit for a fund. A quote's date matters when comparing it with a statement value. |
| **P/L** | Profit or loss. Realized P/L is based on disposed units. Unrealized P/L compares a current value with the basis of units still held. |
| **XIRR** | An annualized return calculated from cash flows on their actual dates. Read the fee convention on the result. |
| **FX** | Foreign exchange. Check the original currency, conversion rate, and applicable date. |
| **TDS / HRA** | Tax deducted at source and house rent allowance. The income screens use these as inputs to estimates. |
| **STCG / LTCG** | Short-term and long-term capital gains. Check the report's year and category for each lot. |
| **FMV** | Fair market value. Award-entry FMV and the FMV 2018 reference used for certain tax calculations have distinct purposes. |
| **ISIN** | A security identifier useful when two names or ticker strings look similar. |
