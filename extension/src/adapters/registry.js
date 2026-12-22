/**
 * Broker & MF platform adapters for ArthSaarthi Sync (Manifest V3).
 * Runs inside the user's authenticated browser tab via chrome.scripting.executeScript.
 */

export const BROKER_ADAPTERS = {
  zerodha_console: {
    id: 'zerodha_console',
    label: 'Zerodha Console (Equity)',
    hostPattern: /console\.zerodha\.com/i,
    urlPatterns: ['https://console.zerodha.com/*'],
    loginUrl: 'https://console.zerodha.com/reports/tradebook',
    hint: 'Log in to console.zerodha.com in any tab, pick dates below, and click Fetch — no need to submit the form.',
  },
  zerodha_coin: {
    id: 'zerodha_coin',
    label: 'Zerodha Coin (Mutual Funds)',
    hostPattern: /coin\.zerodha\.com/i,
    urlPatterns: ['https://coin.zerodha.com/*'],
    loginUrl: 'https://coin.zerodha.com/dashboard/mf/orders',
    hint: 'Log in to coin.zerodha.com and click Fetch. Note: Coin only returns last 30 days; use MFCentral CAS for older history.',
  },
  groww: {
    id: 'groww',
    label: 'Groww (Equity & MF)',
    hostPattern: /groww\.in/i,
    urlPatterns: ['https://groww.in/*'],
    loginUrl: 'https://groww.in/user/orders/stocks',
    hint: 'Log in to groww.in in any tab, pick dates below, and click Fetch.',
  },
  mfcentral: {
    id: 'mfcentral',
    label: 'MFCentral (All CAMS + KFintech MFs)',
    hostPattern: /app\.mfcentral\.com/i,
    urlPatterns: ['https://app.mfcentral.com/*'],
    loginUrl: 'https://app.mfcentral.com/portal/transactions',
    hint: 'MFCentral exports SEBI CAS as Excel/PDF under Statement. Download it and upload on ArthSaarthi Data Import (MFCentral).',
  },
  icici_direct: {
    id: 'icici_direct',
    label: 'ICICI Direct (Equity)',
    hostPattern: /(secure|ireports)\.icicidirect\.com/i,
    urlPatterns: [
      'https://ireports.icicidirect.com/*',
      'https://secure.icicidirect.com/*',
    ],
    loginUrl: 'https://ireports.icicidirect.com/orders/OrderBook',
    hint: 'Open ireports.icicidirect.com/orders/OrderBook, select date range, click View so trades are visible, then click Fetch.',
  },
  icici_direct_mf: {
    id: 'icici_direct_mf',
    label: 'ICICI Direct (Mutual Funds)',
    hostPattern: /mf\.icicidirect\.com/i,
    urlPatterns: ['https://mf.icicidirect.com/*'],
    loginUrl: 'https://mf.icicidirect.com/orders/orderbook',
    hint: 'Open mf.icicidirect.com/orders/orderbook, select date range, click View so orders are visible, then click Fetch.',
  },
};

export function detectBrokerFromUrl(url) {
  if (!url) return null;
  for (const adapter of Object.values(BROKER_ADAPTERS)) {
    if (adapter.hostPattern.test(url)) {
      return adapter;
    }
  }
  return null;
}

/**
 * Normalizes raw broker trade objects into ArthSaarthi ExtensionTransactionItem payloads.
 */
export function normalizeTransactions(rawRows, brokerId) {
  if (!Array.isArray(rawRows)) return [];
  const out = [];
  for (const row of rawRows) {
    const amount = Number(row.amount ?? row.order_amount ?? row.value ?? 0) || 0;
    let qty = Number(
      row.quantity ?? row.allotted_units ?? row.qty ?? row.units ?? 0
    );
    let price = Number(
      row.price_per_unit ??
        row.allotted_nav ??
        row.price ??
        row.nav ??
        row.last_price ??
        row.average_price ??
        0
    );
    if (qty <= 0 && amount > 0 && price > 0) {
      qty = Number((amount / price).toFixed(4));
    } else if (price <= 0 && amount > 0 && qty > 0) {
      price = Number((amount / qty).toFixed(4));
    }
    const txTypeRaw = String(
      row.transaction_type ?? row.trade_type ?? row.type ?? ''
    ).toUpperCase();
    const symbol = String(
      row.ticker_symbol ??
        row.tradingsymbol ??
        row.symbol ??
        row.scheme_name ??
        row.fund ??
        row.scheme ??
        ''
    ).trim();
    const rawDate = String(
      row.transaction_date ??
        row.trade_date ??
        row.execution_date ??
        row.order_execution_time ??
        row.order_timestamp ??
        row.created_at ??
        row.date ??
        ''
    );
    const txDate = rawDate.slice(0, 10);
    if (!symbol || !txDate) continue;
    const isin =
      row.isin ||
      (/^INF[A-Z0-9]{9}$/i.test(row.tradingsymbol || '') ? row.tradingsymbol : null);
    const name = row.name || row.fund || row.scheme_name || row.scheme || null;
    const baseExtId =
      row.trade_id || row.order_id || `${brokerId}_${txDate}_${symbol}_${qty}`;
    const fees = Number(row.fees ?? row.charges ?? 0) || 0;

    // Match cams_parser.py / kfintech_parser.py convention:
    // IDCW / Dividend Reinvestment creates 2 paired transactions (DIVIDEND + BUY)
    const isReinvest =
      /REINVEST|DRIP/i.test(txTypeRaw) &&
      /DIV|IDCW|DRIP/i.test(txTypeRaw);
    const isDivPaid =
      !isReinvest && /IDCW|DIVIDEND/i.test(txTypeRaw);

    if (isReinvest) {
      const divAmt = amount > 0 ? amount : Number((qty * price).toFixed(2));
      if (divAmt > 0) {
        out.push({
          transaction_date: txDate,
          ticker_symbol: symbol,
          transaction_type: 'DIVIDEND',
          quantity: divAmt,
          price_per_unit: 1.0,
          fees: 0,
          isin,
          name,
          external_id: `${baseExtId}_DIV`,
        });
      }
      if (qty > 0 && price > 0) {
        out.push({
          transaction_date: txDate,
          ticker_symbol: symbol,
          transaction_type: 'BUY',
          quantity: qty,
          price_per_unit: price,
          fees: 0,
          isin,
          name,
          external_id: `${baseExtId}_BUY`,
        });
      }
      continue;
    }

    if (isDivPaid) {
      const divAmt = amount > 0 ? amount : Number((qty * price).toFixed(2));
      if (divAmt > 0) {
        out.push({
          transaction_date: txDate,
          ticker_symbol: symbol,
          transaction_type: 'DIVIDEND',
          quantity: divAmt,
          price_per_unit: 1.0,
          fees: 0,
          isin,
          name,
          external_id: `${baseExtId}_DIV`,
        });
      }
      continue;
    }

    if (qty <= 0 || price <= 0) continue;
    const txType =
      txTypeRaw.includes('SELL') || txTypeRaw.includes('REDEEM') ? 'SELL' : 'BUY';
    out.push({
      transaction_date: txDate,
      ticker_symbol: symbol,
      transaction_type: txType,
      quantity: qty,
      price_per_unit: price,
      fees,
      isin,
      name,
      external_id: baseExtId,
    });
  }
  return out;
}

/**
 * In-page extractor executed inside the active broker tab.
 * Uses the user's live authenticated browser cookies + DOM table fallback (never stores credentials).
 */
export async function extractTradesFromPage(brokerId, fromDate, toDate) {
  const isLoginPage =
    /\/(login|signin|connect\/login)/i.test(window.location.pathname) ||
    Boolean(document.querySelector('input[type="password"]'));
  if (isLoginPage) {
    return { loggedIn: false, rows: [] };
  }

  const getCookie = (name) => {
    const m = document.cookie.match(new RegExp(`(?:^|;\\s*)${name}=([^;]+)`));
    return m ? decodeURIComponent(m[1]) : '';
  };

  const extractRowsFromDomTables = (ignoreDateFilter = false) => {
    const docs = [document];
    for (const ifr of Array.from(document.querySelectorAll('iframe'))) {
      try {
        if (ifr.contentDocument) docs.push(ifr.contentDocument);
      } catch {
        // Cross-origin iframe
      }
    }
    const tables = docs.flatMap((doc) =>
      Array.from(
        doc.querySelectorAll('table, [role="table"], [role="grid"], mat-table')
      )
    );
    const extracted = [];
    let pendingHeaders = null;

    const parseHeaders = (headerCells) => {
      const headers = headerCells.map((th) => th.innerText.trim().toLowerCase());
      const symIdx = headers.findIndex((h) => /symbol|instrument|stock|scrip|scheme|fund|security/.test(h));
      const dateIdx = headers.findIndex((h) => /date|time/.test(h));
      const typeIdx = headers.findIndex((h) => /type|side|action|transaction/.test(h));
      const qtyIdx = headers.findIndex((h) => /qty|quantity|units/.test(h));
      const priceIdx = headers.findIndex((h) => /price|rate|nav|avg/.test(h));
      const isinIdx = headers.findIndex((h) => /isin/.test(h));
      const statusIdx = headers.findIndex((h) => /status/.test(h));
      if (symIdx === -1 || qtyIdx === -1 || priceIdx === -1) return null;
      return { symIdx, dateIdx, typeIdx, qtyIdx, priceIdx, isinIdx, statusIdx };
    };

    for (const table of tables) {
      const headerCells = Array.from(
        table.querySelectorAll('thead th, tr:first-child th, [role="columnheader"], mat-header-cell')
      );
      let cols = headerCells.length >= 4 ? parseHeaders(headerCells) : null;
      const bodyRows = Array.from(
        table.querySelectorAll('tbody tr, [role="row"]:not(:first-child), mat-row')
      );

      // Handle split header/body tables (e.g. sticky-header UI tables)
      if (cols && bodyRows.length === 0) {
        pendingHeaders = cols;
        continue;
      }
      if (!cols && bodyRows.length > 0 && pendingHeaders) {
        cols = pendingHeaders;
        pendingHeaders = null;
      } else {
        pendingHeaders = null;
      }
      if (!cols) continue;

      const { symIdx, dateIdx, typeIdx, qtyIdx, priceIdx, isinIdx, statusIdx } = cols;
      for (const tr of bodyRows) {
        const tds = Array.from(
          tr.querySelectorAll('td, [role="cell"], [role="gridcell"], mat-cell')
        ).map((td) => td.innerText.trim());
        if (tds.length < 4) continue;
        if (statusIdx >= 0 && /cancel|reject|fail|expire/i.test(tds[statusIdx] || '')) {
          continue;
        }
        const cleanNum = (s) => {
          const m = String(s || '').replace(/,/g, '').match(/\d+(?:\.\d+)?/);
          return m ? Number(m[0]) : 0;
        };
        const qty = cleanNum(tds[qtyIdx]);
        const price = cleanNum(tds[priceIdx]);
        const rawDate = dateIdx >= 0 ? tds[dateIdx] : '';
        const isoMatch = rawDate.match(/(\d{4}-\d{2}-\d{2})/);
        let txDate = isoMatch ? isoMatch[1] : '';
        if (!txDate) {
          const dmyMatch = rawDate.match(/(\d{1,2})[-/](\d{1,2})[-/](\d{4})/);
          if (dmyMatch) {
            txDate = `${dmyMatch[3]}-${dmyMatch[2].padStart(2, '0')}-${dmyMatch[1].padStart(2, '0')}`;
          } else {
            const monMap = {
              jan: '01', feb: '02', mar: '03', apr: '04', may: '05', jun: '06',
              jul: '07', aug: '08', sep: '09', oct: '10', nov: '11', dec: '12',
            };
            const mmm = rawDate.match(/(\d{1,2})[-\s]+([A-Za-z]{3,})[-\s,]+(\d{4})/);
            if (mmm) {
              const mm = monMap[mmm[2].slice(0, 3).toLowerCase()];
              if (mm) txDate = `${mmm[3]}-${mm}-${mmm[1].padStart(2, '0')}`;
            } else {
              const parsedD = new Date(rawDate);
              if (!Number.isNaN(parsedD.getTime())) {
                txDate = parsedD.toISOString().slice(0, 10);
              }
            }
          }
        }
        if (!txDate || !(qty > 0) || !(price > 0)) continue;
        if (!ignoreDateFilter) {
          if (fromDate && txDate < fromDate) continue;
          if (toDate && txDate > toDate) continue;
        }
        extracted.push({
          ticker_symbol: tds[symIdx].split('\n')[0].trim(),
          transaction_date: txDate,
          transaction_type: typeIdx >= 0 ? tds[typeIdx] : 'BUY',
          quantity: qty,
          price_per_unit: price,
          isin: isinIdx >= 0 ? tds[isinIdx] : null,
        });
      }
      if (extracted.length > 0) break;
    }
    return extracted;
  };

  try {
    if (brokerId === 'zerodha_console') {
      const csrf = getCookie('public_token') || getCookie('csrftoken');
      const headers = csrf ? { 'x-csrftoken': csrf } : {};
      const allRows = [];
      let lastResp = null;
      let lastJson = null;

      const extractPageRows = (json) => {
        const rawResult = json?.data?.result;
        return (
          (Array.isArray(rawResult) ? rawResult : null) ||
          (rawResult && typeof rawResult === 'object'
            ? rawResult.rows || rawResult.trades || rawResult.data || rawResult.items
            : null) ||
          json?.data?.rows ||
          json?.data?.trades ||
          (Array.isArray(json?.data) ? json.data : null) ||
          json?.result ||
          []
        );
      };

      for (let page = 1; page <= 200; page++) {
        const url = `/api/reports/tradebook?segment=EQ&from_date=${encodeURIComponent(fromDate)}&to_date=${encodeURIComponent(toDate)}&page=${page}`;
        let json = null;
        let resp = null;
        for (let attempt = 0; attempt < 10; attempt++) {
          resp = await fetch(url, { credentials: 'include', headers });
          if (!resp.ok) break;
          json = await resp.json();
          const state = String(json?.data?.state || '').toUpperCase();
          const isPending =
            /PENDING|PROCESSING|STARTED|QUEUED|INITIATED|PROGRESS/.test(state);
          if (!isPending) break;
          await new Promise((r) => setTimeout(r, 800));
        }
        lastResp = resp;
        lastJson = json;
        if (!resp || !resp.ok || !json) break;

        const pageRows = extractPageRows(json);
        if (!Array.isArray(pageRows) || pageRows.length === 0) break;
        allRows.push(...pageRows);

        const totalPages = Number(json?.data?.pagination?.total_pages || 0);
        if (totalPages > 0 && page >= totalPages) break;
        if (totalPages === 0 && pageRows.length < 50) break;
      }

      if (allRows.length > 0) {
        return { loggedIn: true, rows: allRows };
      }
      const domRows = extractRowsFromDomTables(false);
      if (domRows.length > 0) return { loggedIn: true, rows: domRows };
      const domRowsAnyDate = extractRowsFromDomTables(true);
      if (domRowsAnyDate.length > 0) return { loggedIn: true, rows: domRowsAnyDate };

      if (lastResp && lastResp.ok && lastJson) {
        const stateStr = String(lastJson?.data?.state || 'none');
        const resVal = lastJson?.data?.result;
        const resDesc = Array.isArray(resVal)
          ? `arr(${resVal.length})`
          : typeof resVal;
        const tblCount = document.querySelectorAll('table').length;
        return {
          loggedIn: true,
          rows: [],
          error: `0 trades extracted (API state: ${stateStr}, result: ${resDesc}, DOM tables: ${tblCount}). Ensure trades are visible on Reports -> Tradebook.`,
        };
      }
      if (lastResp && lastResp.status === 401) return { loggedIn: false, rows: [] };
      return {
        loggedIn: true,
        rows: [],
        error: `Console API returned HTTP ${lastResp ? lastResp.status : 'err'}. Open Reports -> Tradebook, load the table, and retry.`,
      };
    }

    const safeJson = async (resp) => {
      if (!resp || !resp.ok) return null;
      const ct = resp.headers.get('content-type') || '';
      if (!ct.includes('json')) {
        const txt = await resp.text();
        try {
          return JSON.parse(txt);
        } catch {
          return null;
        }
      }
      return resp.json().catch(() => null);
    };

    if (brokerId === 'zerodha_coin') {
      const csrf = getCookie('public_token') || getCookie('csrftoken');
      const headers = csrf ? { 'x-csrftoken': csrf } : {};
      const endpoints = ['/api/mf/orders', '/api/v1/mf/orders', '/api/orders'];
      let got401 = false;
      for (const ep of endpoints) {
        const resp = await fetch(ep, { credentials: 'include', headers });
        if (resp.status === 401) {
          got401 = true;
          continue;
        }
        const json = await safeJson(resp);
        const list = json?.data?.orders || json?.data?.result || json?.data || [];
        if (Array.isArray(list) && list.length > 0) {
          const rows = list.filter((o) => {
            const d = String(o.order_timestamp || o.created_at || o.execution_date || '').slice(0, 10);
            return (!fromDate || d >= fromDate) && (!toDate || d <= toDate);
          });
          if (rows.length > 0) return { loggedIn: true, rows };
        }
      }
      const domRows = extractRowsFromDomTables();
      if (domRows.length > 0) return { loggedIn: true, rows: domRows };
      if (got401) return { loggedIn: false, rows: [] };
      return {
        loggedIn: true,
        rows: [],
        error: 'No Coin orders found via API. Open Coin -> Orders / History so the table is visible and retry.',
      };
    }

    if (brokerId === 'groww') {
      const resp = await fetch(
        '/v1/api/stocks/order/v1/history?page=0&size=100',
        { credentials: 'include' }
      );
      const json = await safeJson(resp);
      if (json) {
        const rows = (json?.orderList || json?.data || []).filter((o) => {
          const d = String(o.createdAt || o.tradeDate || '').slice(0, 10);
          return (!fromDate || d >= fromDate) && (!toDate || d <= toDate);
        });
        if (rows.length > 0) return { loggedIn: true, rows };
      }
      const domRows = extractRowsFromDomTables();
      if (domRows.length > 0) return { loggedIn: true, rows: domRows };
      if (resp.status === 401) return { loggedIn: false, rows: [] };
      return {
        loggedIn: true,
        rows: [],
        error: 'No Groww orders found via API. Open Groww -> Orders so the table is visible and retry.',
      };
    }

    if (brokerId === 'mfcentral') {
      const resp = await fetch('/api/v1/transactions', { credentials: 'include' });
      const json = await safeJson(resp);
      if (json) {
        const rows = (json?.data || []).filter((o) => {
          const d = String(o.tradeDate || o.date || '').slice(0, 10);
          return (!fromDate || d >= fromDate) && (!toDate || d <= toDate);
        });
        if (rows.length > 0) return { loggedIn: true, rows };
      }
      const domRows = extractRowsFromDomTables();
      if (domRows.length > 0) return { loggedIn: true, rows: domRows };
      if (resp.status === 401) return { loggedIn: false, rows: [] };
      return {
        loggedIn: true,
        rows: [],
        error: 'MFCentral exports transactions via Statement -> SEBI CAS (Download as Excel/PDF). Upload that file in ArthSaarthi Data Import (MFCentral CAS).',
      };
    }

    if (brokerId === 'icici_direct' || brokerId === 'icici_direct_mf') {
      // Auto-expand "View More" / "Load More" buttons so all matching orders are included
      const expandViewMore = async () => {
        for (let step = 0; step < 25; step++) {
          const btn = Array.from(document.querySelectorAll('button, a, [role="button"]')).find(
            (el) =>
              /^(view more|load more|show more)$/i.test((el.innerText || '').trim()) &&
              !el.disabled &&
              el.offsetParent !== null
          );
          if (!btn) break;
          const prevLen = (document.body?.innerText || '').length;
          btn.click();
          await new Promise((r) => setTimeout(r, 700));
          const nextLen = (document.body?.innerText || '').length;
          if (nextLen <= prevLen) break;
        }
      };
      await expandViewMore();

      const parseLocalDate = (raw) => {
        const s = String(raw || '').trim();
        const iso = s.match(/(\d{4})-(\d{2})-(\d{2})/);
        if (iso) return `${iso[1]}-${iso[2]}-${iso[3]}`;
        const dmy = s.match(/(\d{1,2})[-/](\d{1,2})[-/](\d{4})/);
        if (dmy) {
          return `${dmy[3]}-${dmy[2].padStart(2, '0')}-${dmy[1].padStart(2, '0')}`;
        }
        const monMap = {
          jan: '01', feb: '02', mar: '03', apr: '04', may: '05', jun: '06',
          jul: '07', aug: '08', sep: '09', oct: '10', nov: '11', dec: '12',
        };
        const mmm = s.match(/(\d{1,2})[-\s]([A-Za-z]{3,})[-\s,](\d{4})/);
        if (mmm) {
          const mm = monMap[mmm[2].slice(0, 3).toLowerCase()];
          if (mm) return `${mmm[3]}-${mm}-${mmm[1].padStart(2, '0')}`;
        }
        return '';
      };
      const cleanNum = (s) => {
        const m = String(s || '').replace(/,/g, '').match(/-?\d+(?:\.\d+)?/);
        return m ? Number(m[0]) : 0;
      };

      const extractIciciEquity = () => {
        const rowsOut = [];
        const tables = Array.from(document.querySelectorAll('table'));
        for (const table of tables) {
          const trs = Array.from(table.querySelectorAll('tr'));
          if (trs.length < 2) continue;
          const headerIdx = trs.findIndex((tr) =>
            /symbol|contract|trade price/i.test(tr.innerText || '')
          );
          if (headerIdx === -1) continue;
          const headers = Array.from(
            trs[headerIdx].querySelectorAll('th, td')
          ).map((c) => c.innerText.trim().toLowerCase());
          const dateIdx = headers.findIndex((h) => /date/.test(h));
          const symIdx = headers.findIndex((h) => /symbol|contract|stock|scrip|scheme/.test(h));
          const qtyIdx = headers.findIndex((h) => /qty|quantity|units/.test(h));
          const tradePriceIdx = headers.findIndex((h) => /trade\s*price|exec.*price|nav/.test(h));
          const orderPriceIdx = headers.findIndex((h) => /order\s*price|price/.test(h));
          const priceIdx = tradePriceIdx >= 0 ? tradePriceIdx : orderPriceIdx;
          const brokIdx = headers.findIndex((h) => /brokerage/.test(h));
          const taxIdx = headers.findIndex((h) => /tax|charge/.test(h));
          const statusIdx = headers.findIndex((h) => /status/.test(h));
          if (symIdx === -1 || qtyIdx === -1 || priceIdx === -1) continue;

          for (let i = headerIdx + 1; i < trs.length; i++) {
            const cells = Array.from(trs[i].querySelectorAll('td')).map((td) =>
              td.innerText.trim()
            );
            if (cells.length <= Math.max(symIdx, qtyIdx, priceIdx)) continue;
            const statusVal = statusIdx >= 0 ? cells[statusIdx].toUpperCase() : 'EXECUTED';
            if (statusIdx >= 0 && !/EXEC|COMP|ALLOT|SUCCESS|PART/.test(statusVal)) continue;

            const txDate = dateIdx >= 0 ? parseLocalDate(cells[dateIdx]) : '';
            if (!txDate) continue;
            if (fromDate && txDate < fromDate) continue;
            if (toDate && txDate > toDate) continue;

            const lines = cells[symIdx]
              .split(/\n+/)
              .map((l) => l.trim())
              .filter(Boolean);
            let txType = 'BUY';
            let symbol = lines[0] || '';
            if (lines.length >= 2 && /^(BUY|SELL)$/i.test(lines[0])) {
              txType = lines[0].toUpperCase();
              symbol = lines[1];
            } else {
              const typeMatch = cells[symIdx].match(/\b(BUY|SELL|REDEEM|PURCHASE)\b/i);
              if (typeMatch) {
                txType = /SELL|REDEEM/i.test(typeMatch[1]) ? 'SELL' : 'BUY';
              }
            }
            const qtyRaw = String(cells[qtyIdx] || '').split('/')[0];
            const qty = cleanNum(qtyRaw);
            const price = cleanNum(cells[priceIdx]);
            const fees =
              (brokIdx >= 0 ? cleanNum(cells[brokIdx]) : 0) +
              (taxIdx >= 0 ? cleanNum(cells[taxIdx]) : 0);

            if (!symbol || qty <= 0 || price <= 0) continue;
            rowsOut.push({
              ticker_symbol: symbol,
              transaction_date: txDate,
              transaction_type: txType,
              quantity: qty,
              price_per_unit: price,
              fees: Number(fees.toFixed(2)),
            });
          }
          if (rowsOut.length > 0) break;
        }
        return rowsOut;
      };

      const extractIciciEquityFromText = () => {
        const lines = (document.body?.innerText || '')
          .split(/\r?\n/)
          .map((l) => l.trim())
          .filter(Boolean);
        const rowsOut = [];
        const dateLineRe = /^(\d{1,2}-[A-Za-z]{3}-\d{4})$/;
        for (let i = 0; i < lines.length; i++) {
          if (!dateLineRe.test(lines[i])) continue;
          const txDate = parseLocalDate(lines[i]);
          if (!txDate) continue;
          // Collect lines belonging to this order block until the next date or Order Detail
          const block = [];
          let j = i + 1;
          while (
            j < lines.length &&
            !dateLineRe.test(lines[j]) &&
            !/^Order Detail$/i.test(lines[j]) &&
            block.length < 18
          ) {
            block.push(lines[j]);
            j++;
          }
          i = j - 1;
          const statusLine = block.find((l) =>
            /^(Executed|Completed|Partially Executed|Cancelled|Rejected|Expired|Ordered)$/i.test(l)
          );
          if (statusLine && !/^(Executed|Completed|Partially Executed)$/i.test(statusLine)) {
            continue;
          }
          const typeIdx = block.findIndex((l) => /^(BUY|SELL)$/i.test(l));
          if (typeIdx === -1 || typeIdx + 1 >= block.length) continue;
          const txType = block[typeIdx].toUpperCase();
          const symbol = block[typeIdx + 1];
          const qtyIdx = block.findIndex((l) => /^\d+(?:\.\d+)?\s*\/\s*\d+(?:\.\d+)?$/.test(l));
          if (qtyIdx === -1) continue;
          const qty = cleanNum(block[qtyIdx].split('/')[0]);
          // After Qty: [Order Price, Trade Price, Trade Value, Brokerage, Taxes, Status]
          const numericAfterQty = block
            .slice(qtyIdx + 1)
            .filter((l) => !/^(Executed|Completed|Partially Executed|Order Detail)$/i.test(l))
            .map((l) => cleanNum(l))
            .filter((n) => !Number.isNaN(n));
          // Trade Price is numericAfterQty[1] (index 0 is Order Price like "5.15(Mkt.)")
          const tradePrice =
            numericAfterQty.length >= 2 ? numericAfterQty[1] : numericAfterQty[0] || 0;
          const brokerage = numericAfterQty.length >= 4 ? numericAfterQty[3] : 0;
          const taxes = numericAfterQty.length >= 5 ? numericAfterQty[4] : 0;
          if (!symbol || qty <= 0 || tradePrice <= 0) continue;
          if (fromDate && txDate < fromDate) continue;
          if (toDate && txDate > toDate) continue;
          rowsOut.push({
            ticker_symbol: symbol,
            transaction_date: txDate,
            transaction_type: txType,
            quantity: qty,
            price_per_unit: tradePrice,
            fees: Number((brokerage + taxes).toFixed(2)),
          });
        }
        return rowsOut;
      };

      const iciciRows = extractIciciEquity();
      if (iciciRows.length > 0) return { loggedIn: true, rows: iciciRows };

      const iciciTextRows = extractIciciEquityFromText();
      if (iciciTextRows.length > 0) return { loggedIn: true, rows: iciciTextRows };

      const domRows = extractRowsFromDomTables();
      if (domRows.length > 0) return { loggedIn: true, rows: domRows };

      const iframes = Array.from(document.querySelectorAll('iframe')).map((f) => f.src || 'inline');
      const roleRows = document.querySelectorAll('[role="row"]').length;
      const tbls = Array.from(document.querySelectorAll('table'));
      console.log('[ArthSaarthi Sync] ICICI diagnostic:', {
        url: window.location.href,
        tables: tbls.length,
        roleRows,
        iframes,
        bodySample: (document.body?.innerText || '').slice(0, 600),
      });
      const hdrSample = tbls
        .map((t) =>
          Array.from(t.querySelectorAll('th, tr:first-child td'))
            .map((th) => th.innerText.trim().replace(/\s+/g, ' '))
            .filter(Boolean)
            .slice(0, 8)
            .join('/')
        )
        .filter(Boolean)
        .slice(0, 2)
        .join(' | ');
      const portalLabel = brokerId === 'icici_direct_mf' ? 'ICICI Direct MF' : 'ICICI Direct Equity';
      return {
        loggedIn: true,
        rows: [],
        error: `No ${portalLabel} trades found (url: ${window.location.host}${window.location.pathname}, tables: ${tbls.length}, roleRows: ${roleRows}, iframes: ${iframes.length}${hdrSample ? `, headers: ${hdrSample}` : ''}). Check F12 Console for [ArthSaarthi Sync] log.`,
      };
    }
  } catch (err) {
    const domRows = extractRowsFromDomTables();
    if (domRows.length > 0) return { loggedIn: true, rows: domRows };
    return { loggedIn: true, rows: [], error: String(err) };
  }
  return { loggedIn: true, rows: [] };
}
