import uuid
from datetime import date, timedelta
from decimal import Decimal
from typing import Any, List, Literal, Optional

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    UploadFile,
    status,
)
from sqlalchemy.orm import Session

from app import crud, models, schemas
from app.core import dependencies as deps
from app.core.config import settings
from app.models.asset_financial_statement import AssetFinancialStatement
from app.models.asset_valuation import AssetValuation
from app.models.user import User
from app.services.financial_data_service import financial_data_service
from app.services.financial_excel_parser import (
    parse_screener_excel,
    parse_trendlyne_excel,
)
from app.services.forensics_service import (
    calculate_asset_forensics,
    evaluate_management_quality,
)
from app.services.risk_service import (
    calculate_asset_risk_metrics,
    fetch_benchmark_series_1y,
    fetch_market_vix,
)
from app.services.valuation_service import (
    calculate_asset_valuation,
    compute_expected_return,
)
from app.utils.pydantic_compat import model_dump, model_dump_json, model_validate

router = APIRouter()


@router.post("/", response_model=schemas.Asset, status_code=status.HTTP_201_CREATED)
def create_asset(
    *,
    db: Session = Depends(deps.get_db),
    asset_in: schemas.AssetCreate,
    current_user: models.User = Depends(deps.get_current_user),
) -> Any:
    """
    Create new asset.
    """
    # --- START OF DEBUG LOGS ---
    if settings.DEBUG:
        print("\n--- BACKEND DEBUG: CREATE ASSET ENDPOINT HIT ---")
        print(f"User: {current_user.email}")
        print(f"Received Payload: {model_dump_json(asset_in, indent=2)}")

    asset = crud.asset.get_by_ticker(db, ticker_symbol=asset_in.ticker_symbol)

    if settings.DEBUG:
        if asset:
            print(
                f"Asset with ticker '{asset_in.ticker_symbol}' "
                f"already exists in DB. ID: {asset.id}"
            )
        else:
            print(
                f"Asset with ticker '{asset_in.ticker_symbol}' "
                f"does NOT exist in DB. Proceeding with creation."
            )
        print("-------------------------------------------------\n")
    # --- END OF DEBUG LOGS ---
    if asset:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An asset with this ticker symbol already exists in the system.",
        )
    new_asset = crud.asset.create(db=db, obj_in=asset_in)
    db.commit()
    db.refresh(new_asset)
    return new_asset


@router.get("/", response_model=List[schemas.Asset])
def read_assets(
    db: Session = Depends(deps.get_db),
    skip: int = 0,
    limit: int = 100,
    current_user: User = Depends(deps.get_current_user),
):
    """
    Retrieve all assets.
    """
    assets = crud.asset.get_multi(db, skip=skip, limit=limit)
    return assets


@router.get("/search-stocks/", response_model=List[schemas.AssetSearchResult])
def search_stocks(
    query: str = Query(..., min_length=2, max_length=50),
    asset_type: Optional[str] = None,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
):
    """
    Search for stocks/assets without creating them. Returns search results
    from both local database and Yahoo Finance. Use this endpoint for
    autocomplete/typeahead. Asset is only created when user selects via /lookup/.
    """
    results = []

    # 1. Search local database first
    # If explicitly searching for STOCK, also include ETF
    search_types = [asset_type] if asset_type else None
    if asset_type and asset_type.upper() == "STOCK":
        search_types = ["STOCK", "ETF"]

    local_assets = crud.asset.search_by_name_or_ticker(
        db, query=query, asset_type=search_types
    )
    for asset in local_assets:
        results.append(
            {
                "id": str(asset.id),  # Include id for local assets
                "ticker_symbol": asset.ticker_symbol,
                "name": asset.name,
                "asset_type": asset.asset_type,
                "exchange": asset.exchange,
                "currency": asset.currency,
                "source": "local",
                "fmv_2018": float(asset.fmv_2018) if asset.fmv_2018 else None,
                "bond": (
                    model_validate(schemas.Bond, asset.bond)
                    if getattr(asset, "bond", None)
                    else None
                ),
            }
        )

    # 2. If few local results, also search Yahoo Finance
    if len(results) < 5:
        search_results = financial_data_service.search_stocks(query)
        for r in search_results:
            ticker = r.get("ticker_symbol", "")

            # Check if this is an Indian ticker (ends with .NS or .BO)
            # We only want to show it if the "root" ticker is NOT already in local
            # results. This prevents duplicates (e.g. locally we have "MON100",
            # Yahoo gives "MON100.NS") but allows new assets (e.g. locally missing
            # "MAHKTECH", Yahoo gives "MAHKTECH.NS")
            is_indian_variant = False
            root_ticker = ticker
            if ticker.upper().endswith(".NS"):
                root_ticker = ticker[:-3]
                is_indian_variant = True
            elif ticker.upper().endswith(".BO"):
                root_ticker = ticker[:-3]
                is_indian_variant = True

            # Check if root ticker matches any local result
            if is_indian_variant:
                root_exists = any(
                    lr["ticker_symbol"].upper() == root_ticker.upper() for lr in results
                )
                if root_exists:
                    continue  # Skip because we have the clean version locally

            # Skip if exact ticker is already in local results
            if any(lr["ticker_symbol"] == ticker for lr in results):
                continue

            # Filter by asset_type if provided
            if asset_type:
                r_type = r.get("asset_type", "STOCK").upper()
                r_name = r.get("name", "").upper()
                if asset_type.upper() == "STOCK":
                    # Allow STOCK, ETF
                    # ALSO ALLOW 'MUTUAL FUND' if the Name contains "ETF"
                    # (e.g. MAHKTECH)
                    is_etf_named_mf = r_type == "MUTUAL FUND" and "ETF" in r_name
                    if r_type not in ["STOCK", "ETF"] and not is_etf_named_mf:
                        continue
                elif r_type != asset_type.upper():
                    continue

            results.append(
                {
                    "ticker_symbol": ticker,
                    "name": r.get("name"),
                    "asset_type": r.get("asset_type", "STOCK"),
                    "exchange": r.get("exchange"),
                    "currency": r.get("currency"),
                    "source": "yahoo",
                }
            )

    # 3. Also search AMFI Mutual Funds (NAVAll.txt) when not restricted to stocks/bonds
    if (not asset_type or asset_type.upper() == "MUTUAL FUND") and len(results) < 15:
        try:
            mf_results = financial_data_service.search_mutual_funds(query=query)
            for mf in mf_results:
                code = mf.get("ticker_symbol", "")
                if not code or any(lr["ticker_symbol"] == code for lr in results):
                    continue
                results.append(
                    {
                        "ticker_symbol": code,
                        "name": mf.get("name"),
                        "asset_type": "Mutual Fund",
                        "exchange": "AMFI",
                        "currency": "INR",
                        "source": "amfi",
                    }
                )
                if len(results) >= 15:
                    break
        except Exception:
            pass

    if settings.DEBUG:
        print(f"Search for '{query}' returned {len(results)} results")

    return results[:15]  # Limit total results


@router.get("/lookup/", response_model=List[schemas.Asset])
def lookup_ticker_symbol(
    query: str = Query(..., min_length=2, max_length=50),
    asset_type: Optional[str] = None,
    force_external: bool = Query(
        False, description="Skip local search and force external lookup"
    ),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
):
    """
    Search for an asset by its ticker symbol or name.
    It first searches the local database. If not found, it queries the
    external financial data service. If found there, it creates the asset
    locally and returns it.

    Set force_external=true to skip local search and create from external source
    (used when user selects a Yahoo result from search).
    """
    # 1. Search local database (unless force_external)
    if not force_external:
        assets = crud.asset.search_by_name_or_ticker(
            db, query=query, asset_type=asset_type
        )
        if assets:
            if settings.DEBUG:
                print("--- BACKEND DEBUG: Asset Lookup ---")
                print(f"Found {len(assets)} assets locally for query: '{query}'")
                print("---------------------------------")
            return assets

    # If asset_type is BOND and no local assets were found, do not query external
    # service.
    if asset_type == "BOND":
        if settings.DEBUG:
            print("--- BACKEND DEBUG: Asset Lookup ---")
            print(
                f"No local BOND asset found for '{query}'. "
                "External lookup is disabled for bonds."
            )
            print("---------------------------------")
        return []

    # 2. If not found locally, query external service (case-insensitive for ticker)
    if settings.DEBUG:
        print("--- BACKEND DEBUG: Asset Lookup ---")
        print(f"No local asset found for '{query}'. Querying external service...")
        print("---------------------------------")

    # 2a. First, try direct ticker lookup (for exact ticker matches like "LEN")
    resolved_ticker = query.upper().strip()  # Default to cleaned query
    details = financial_data_service.get_asset_details(ticker_symbol=resolved_ticker)

    # 2b. If direct lookup fails and query contains spaces or is a company name,
    # use Yahoo search to find the ticker
    if not details:
        if settings.DEBUG:
            print(f"Direct lookup failed. Trying Yahoo search for '{query}'...")

        search_results = financial_data_service.search_stocks(query)
        if search_results:
            # Filter by asset_type if provided
            if asset_type:
                search_results = [
                    r
                    for r in search_results
                    if (
                        asset_type.upper() == "STOCK"
                        and r.get("asset_type", "").upper() in ["STOCK", "ETF"]
                    )
                    or r.get("asset_type", "").upper() == asset_type.upper()
                ]

            if search_results:
                # Try to get details for the first matching result
                ticker = search_results[0].get("ticker_symbol")
                if ticker:
                    if settings.DEBUG:
                        print(f"Yahoo search found ticker: {ticker}")
                    details = financial_data_service.get_asset_details(
                        ticker_symbol=ticker
                    )
                    if details:
                        resolved_ticker = ticker  # Use the ticker from search

    if not details:
        if settings.DEBUG:
            print("--- BACKEND DEBUG: Asset Lookup ---")
            print(f"No asset found in external service for '{query.upper()}'.")
            print("---------------------------------")
        return []

    # 2a. If an asset_type filter was provided, ensure the external result matches.
    if asset_type:
        found_type = details.get("asset_type", "").upper()
        allowed = False
        if asset_type.upper() == "STOCK" and found_type in ["STOCK", "ETF"]:
            allowed = True
        elif found_type == asset_type.upper():
            allowed = True

        if not allowed:
            if settings.DEBUG:
                print("--- BACKEND DEBUG: Asset Lookup ---")
                print(
                    f"External asset found, but type '{found_type}' "
                    f"does not match requested type '{asset_type}'. Discarding."
                )
                print("---------------------------------")
            return []

    # 3. If found externally, create it locally
    # Use the resolved ticker (from search or cleaned query)
    details["ticker_symbol"] = resolved_ticker
    details["asset_type"] = details["asset_type"].upper()

    # Check if asset already exists by ticker (may have been created by
    # concurrent request or restore)
    ticker = details["ticker_symbol"]
    existing_asset = crud.asset.get_by_ticker(db, ticker_symbol=ticker)
    if existing_asset:
        if settings.DEBUG:
            print("--- BACKEND DEBUG: Asset Lookup ---")
            print(f"Asset '{ticker}' already exists. Returning.")
            print("---------------------------------")
        return [existing_asset]

    # Also check by name+type+currency to avoid duplicate key errors.
    # This handles cases where the same asset has different tickers
    # on different exchanges.
    existing_by_name = (
        db.query(models.Asset)
        .filter(
            models.Asset.name == details.get("name"),
            models.Asset.asset_type == details.get("asset_type"),
            models.Asset.currency == details.get("currency"),
        )
        .first()
    )
    if existing_by_name:
        if settings.DEBUG:
            print("--- BACKEND DEBUG: Asset Lookup ---")
            print(
                f"Asset with same name/type/currency exists: "
                f"{existing_by_name.ticker_symbol}"
            )
            print("---------------------------------")
        return [existing_by_name]

    asset_in = schemas.AssetCreate(**details)
    new_asset = crud.asset.create(db=db, obj_in=asset_in)
    db.commit()
    db.refresh(new_asset)

    if settings.DEBUG:
        print("--- BACKEND DEBUG: Asset Lookup ---")
        print(f"Created new asset from external service: {new_asset.name}")
        print("---------------------------------")

    return [new_asset]


@router.get("/search-mf/", response_model=List[schemas.AssetSearchResult])
def search_mutual_funds(
    *,
    query: str = Query(..., min_length=3, max_length=50),
    current_user: User = Depends(deps.get_current_active_user),
) -> Any:
    """
    Search for Indian Mutual Funds by name or scheme code from the AMFI data source.
    """
    # The financial_data_service singleton handles caching.
    results = financial_data_service.search_mutual_funds(query=query)
    if not results:
        return []
    return results


@router.get("/{asset_id}", response_model=schemas.Asset)
def read_asset(
    asset_id: uuid.UUID,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
):
    """
    Get a specific asset by its ID.
    """
    asset = crud.asset.get(db, id=str(asset_id))
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")
    return asset


_RANGE_DAYS: dict[str, int] = {
    "1M": 30,
    "3M": 90,
    "6M": 180,
    "1Y": 365,
    "3Y": 365 * 3,
    "5Y": 365 * 5,
    "ALL": 365 * 15,
}


def _compute_user_asset_position(
    db: Session, user_id: uuid.UUID, asset: models.Asset
) -> Optional[schemas.AssetUserPosition]:
    """Aggregate the authenticated user's holdings and watchlist state for an asset."""
    watchlists = crud.watchlist.get_multi_by_user(db, user_id=user_id)
    in_watchlist = any(
        item.asset_id == asset.id for wl in watchlists for item in wl.items
    )

    portfolios = crud.portfolio.get_multi_by_owner(db, user_id=user_id)
    portfolio_positions: List[schemas.AssetPortfolioPosition] = []
    total_qty = Decimal("0")
    total_invested = Decimal("0")
    total_current = Decimal("0")

    for pf in portfolios:
        holdings_data = crud.holding.get_portfolio_holdings_and_summary(
            db, portfolio_id=pf.id
        )
        matched = next(
            (h for h in holdings_data.holdings if h.asset_id == asset.id), None
        )
        if matched and matched.quantity > 0:
            total_qty += matched.quantity
            total_invested += matched.total_invested_amount
            total_current += matched.current_value
            portfolio_positions.append(
                schemas.AssetPortfolioPosition(
                    portfolio_id=pf.id,
                    portfolio_name=pf.name,
                    quantity=matched.quantity,
                    invested_amount=matched.total_invested_amount,
                    current_value=matched.current_value,
                )
            )

    if total_qty <= 0 and not in_watchlist:
        return None

    avg_buy = (total_invested / total_qty) if total_qty > 0 else Decimal("0")
    unrealized_pnl = total_current - total_invested
    unrealized_pnl_pct = (
        float((unrealized_pnl / total_invested) * 100)
        if total_invested > 0
        else 0.0
    )

    return schemas.AssetUserPosition(
        total_quantity=total_qty,
        avg_buy_price=avg_buy,
        total_invested=total_invested,
        current_value=total_current,
        unrealized_pnl=unrealized_pnl,
        unrealized_pnl_pct=round(unrealized_pnl_pct, 2),
        in_watchlist=in_watchlist,
        portfolios=portfolio_positions,
    )


@router.get("/{asset_id}/detail", response_model=schemas.AssetDetailResponse)
def read_asset_detail(
    asset_id: uuid.UUID,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
) -> Any:
    """
    Get comprehensive asset detail view: live quote, fundamentals, corporate events,
    NSE delivery trend, financial statements, user's position, and recent news.
    """
    asset = crud.asset.get(db, id=str(asset_id))
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")

    asset_dict = {
        "ticker_symbol": asset.ticker_symbol,
        "asset_type": asset.asset_type,
        "exchange": asset.exchange,
        "currency": asset.currency or "INR",
        "isin": asset.isin,
    }

    prices = financial_data_service.get_current_prices([asset_dict])
    quote_raw = prices.get(asset.ticker_symbol, {})
    cur_price = quote_raw.get("current_price")
    prev_close = quote_raw.get("previous_close")
    day_change = (
        (cur_price - prev_close)
        if cur_price is not None and prev_close is not None
        else None
    )
    day_change_pct = (
        round(float((day_change / prev_close) * 100), 2)
        if day_change is not None and prev_close
        else None
    )

    fundamentals_raw = financial_data_service.get_asset_fundamentals(asset_dict)
    corp_events_raw = financial_data_service.get_corporate_events(asset_dict)
    delivery_raw = financial_data_service.get_delivery_data(asset_dict, trading_days=10)
    uploaded_financials = _load_user_uploaded_financials(db, current_user.id, asset)
    financials_raw = (
        None
        if uploaded_financials is not None
        else financial_data_service.get_financial_statements(asset_dict)
    )
    user_position = _compute_user_asset_position(db, current_user.id, asset)
    recent_news, _ = crud.market_news.get_feed(
        db, symbols=[asset.ticker_symbol], limit=10
    )

    financials_obj = (
        uploaded_financials
        if uploaded_financials is not None
        else (
            schemas.AssetFinancialStatements(**financials_raw)
            if financials_raw
            else None
        )
    )
    if financials_obj is not None:
        _append_ttm_period(financials_obj)

    return schemas.AssetDetailResponse(
        asset=asset,
        quote=schemas.AssetQuote(
            current_price=cur_price,
            previous_close=prev_close,
            day_change=day_change,
            day_change_pct=day_change_pct,
            currency=asset.currency or "INR",
        ),
        fundamentals=(
            schemas.AssetFundamentals(**fundamentals_raw)
            if fundamentals_raw
            else None
        ),
        corporate_events=[
            schemas.AssetCorporateEvent(**ev) for ev in corp_events_raw
        ],
        delivery_trend=[schemas.AssetDeliveryPoint(**d) for d in delivery_raw],
        financials=financials_obj,
        user_position=user_position,
        recent_news=recent_news,
    )


def _append_ttm_period(financials: schemas.AssetFinancialStatements) -> None:
    """Append a Trailing Twelve Months (TTM) P&L column from the last 4 quarters."""
    if len(financials.quarterly_pnl) < 4:
        return
    if any(p.label == "TTM" for p in financials.annual_pnl):
        return

    last_4 = financials.quarterly_pnl[-4:]
    skip_sum_keys = {"operating_margin_pct", "tax_pct", "gross_npa_pct", "net_npa_pct", "dividend_payout_pct"}
    all_keys = {k for q in last_4 for k in q.metrics}
    ttm_metrics: dict[str, Optional[float]] = {}
    for k in all_keys:
        if k in skip_sum_keys:
            continue
        vals = [q.metrics.get(k) for q in last_4 if q.metrics.get(k) is not None]
        if len(vals) == 4:
            ttm_metrics[k] = round(sum(vals), 2)

    rev = ttm_metrics.get("revenue")
    op = ttm_metrics.get("operating_profit")
    if rev and op is not None and rev > 0:
        ttm_metrics["operating_margin_pct"] = round((op / rev) * 100, 2)

    if ttm_metrics:
        financials.annual_pnl.append(
            schemas.FinancialStatementPeriod(
                period_end="TTM",
                label="TTM",
                metrics=ttm_metrics,
            )
        )


def _load_user_uploaded_financials(
    db: Session, user_id: uuid.UUID, asset: models.Asset
) -> Optional[schemas.AssetFinancialStatements]:
    """Load user-uploaded Screener/Trendlyne financial statements for an asset."""
    rows = (
        db.query(AssetFinancialStatement)
        .filter(
            AssetFinancialStatement.asset_id == asset.id,
            AssetFinancialStatement.user_id == user_id,
        )
        .order_by(AssetFinancialStatement.period_end_date.asc())
        .all()
    )
    if not rows:
        return None

    annual_pnl: List[schemas.FinancialStatementPeriod] = []
    quarterly_pnl: List[schemas.FinancialStatementPeriod] = []
    annual_bs: List[schemas.FinancialStatementPeriod] = []
    annual_cf: List[schemas.FinancialStatementPeriod] = []

    for r in rows:
        period = schemas.FinancialStatementPeriod(
            period_end=r.period_end_date.isoformat(),
            label=r.period_end_date.strftime("%b %Y"),
            metrics=r.data_json,
        )
        if r.period_type == "QUARTERLY" and r.statement_type == "PNL":
            quarterly_pnl.append(period)
        elif r.period_type == "ANNUAL" and r.statement_type == "PNL":
            annual_pnl.append(period)
        elif r.statement_type == "BALANCE_SHEET":
            annual_bs.append(period)
        elif r.statement_type == "CASH_FLOW":
            annual_cf.append(period)

    return schemas.AssetFinancialStatements(
        source=rows[-1].source,
        unit=rows[-1].unit,
        currency=asset.currency or "INR",
        annual_pnl=annual_pnl,
        quarterly_pnl=quarterly_pnl,
        annual_balance_sheet=annual_bs,
        annual_cash_flow=annual_cf,
    )


@router.post("/{asset_id}/financials/import")
async def import_asset_financials_excel(
    asset_id: uuid.UUID,
    file: UploadFile = File(...),
    source: Literal["screener", "trendlyne"] = Form("screener"),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
) -> Any:
    """
    Import 10Y+ Annual & Quarterly financial statements from a user-downloaded
    Screener.in or Trendlyne Excel (.xlsx) file.
    """
    asset = crud.asset.get(db, id=str(asset_id))
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")

    filename = (file.filename or "").lower()
    if not filename.endswith(".xlsx"):
        raise HTTPException(
            status_code=400, detail="Only .xlsx Excel files are supported."
        )

    content = await file.read()
    if len(content) > 10 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="File size exceeds 10 MB limit.")

    try:
        records = (
            parse_screener_excel(
                content,
                expected_name=asset.name,
                expected_ticker=asset.ticker_symbol,
            )
            if source == "screener"
            else parse_trendlyne_excel(content)
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception:
        raise HTTPException(
            status_code=400, detail="Unable to parse the uploaded Excel file."
        )

    for rec in records:
        existing = (
            db.query(AssetFinancialStatement)
            .filter(
                AssetFinancialStatement.asset_id == asset.id,
                AssetFinancialStatement.user_id == current_user.id,
                AssetFinancialStatement.source == rec["source"],
                AssetFinancialStatement.period_type == rec["period_type"],
                AssetFinancialStatement.period_end_date == rec["period_end_date"],
                AssetFinancialStatement.statement_type == rec["statement_type"],
            )
            .first()
        )
        if existing:
            existing.data_json = rec["data_json"]
            existing.unit = rec["unit"]
        else:
            db.add(
                AssetFinancialStatement(
                    asset_id=asset.id,
                    user_id=current_user.id,
                    source=rec["source"],
                    period_type=rec["period_type"],
                    period_end_date=rec["period_end_date"],
                    statement_type=rec["statement_type"],
                    data_json=rec["data_json"],
                    unit=rec["unit"],
                )
            )

    db.commit()
    return {
        "status": "success",
        "source": source,
        "periods_imported": len(records),
    }


@router.get("/{asset_id}/history", response_model=schemas.AssetPriceHistoryResponse)
def read_asset_history(
    asset_id: uuid.UUID,
    range: Literal["1M", "3M", "6M", "1Y", "3Y", "5Y", "ALL"] = Query("1Y"),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
) -> Any:
    """
    Get historical OHLCV price & volume series for an asset over a requested range.
    """
    asset = crud.asset.get(db, id=str(asset_id))
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")

    end_date = date.today()
    start_date = end_date - timedelta(days=_RANGE_DAYS[range])
    asset_dict = {
        "ticker_symbol": asset.ticker_symbol,
        "asset_type": asset.asset_type,
        "exchange": asset.exchange,
        "currency": asset.currency or "INR",
        "isin": asset.isin,
    }
    raw_points = financial_data_service.get_historical_ohlcv(
        asset_dict, start_date, end_date, range_key=range
    )
    return schemas.AssetPriceHistoryResponse(
        asset_id=asset.id,
        ticker_symbol=asset.ticker_symbol,
        currency=asset.currency or "INR",
        range=range,
        points=[schemas.AssetHistoryPoint(**pt) for pt in raw_points],
    )


def _load_fundamentals_and_financials(
    db: Session, current_user: User, asset: models.Asset
) -> tuple[Optional[schemas.AssetFundamentals], Optional[schemas.AssetFinancialStatements]]:
    asset_dict = {
        "ticker_symbol": asset.ticker_symbol,
        "asset_type": asset.asset_type,
        "exchange": asset.exchange,
        "currency": asset.currency or "INR",
        "isin": asset.isin,
    }
    fundamentals_raw = financial_data_service.get_asset_fundamentals(asset_dict)
    fundamentals = (
        schemas.AssetFundamentals(**fundamentals_raw) if fundamentals_raw else None
    )

    financials = _load_user_uploaded_financials(db, current_user.id, asset)
    if financials is None:
        fin_raw = financial_data_service.get_financial_statements(asset_dict)
        if fin_raw:
            financials = schemas.AssetFinancialStatements(**fin_raw)
    if financials is not None:
        _append_ttm_period(financials)
    return fundamentals, financials


@router.get("/{asset_id}/valuation", response_model=schemas.AssetValuationResponse)
def read_asset_valuation(
    asset_id: uuid.UUID,
    playbook_override: Optional[str] = Query(None),
    growth_rate_pct: Optional[float] = Query(None, ge=-20.0, le=50.0),
    discount_rate_pct: Optional[float] = Query(None, ge=1.0, le=35.0),
    terminal_growth_pct: Optional[float] = Query(None, ge=0.0, le=15.0),
    target_pe: Optional[float] = Query(None, ge=1.0, le=100.0),
    target_ev_ebitda: Optional[float] = Query(None, ge=1.0, le=60.0),
    holding_discount_pct: float = Query(40.0, ge=0.0, le=90.0),
    capex_override: Optional[float] = Query(None, ge=0.0),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
) -> Any:
    """
    Compute intrinsic valuation models (DCF, Residual Income, Graham, Lynch, EV/EBITDA,
    SOTP, Reverse DCF, Monte Carlo, Sensitivity Matrix) for an asset.
    """
    asset = crud.asset.get(db, id=str(asset_id))
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")

    asset_dict = {
        "ticker_symbol": asset.ticker_symbol,
        "asset_type": asset.asset_type,
        "exchange": asset.exchange,
        "currency": asset.currency or "INR",
        "isin": asset.isin,
    }
    prices = financial_data_service.get_current_prices([asset_dict])
    cur_price_dec = prices.get(asset.ticker_symbol, {}).get("current_price")
    cur_price = float(cur_price_dec) if cur_price_dec is not None else None

    fundamentals, financials = _load_fundamentals_and_financials(
        db, current_user, asset
    )

    effective_playbook = playbook_override
    if effective_playbook is None:
        saved_val = (
            db.query(AssetValuation)
            .filter(
                AssetValuation.asset_id == asset.id,
                AssetValuation.user_id == current_user.id,
            )
            .first()
        )
        if saved_val and saved_val.playbook_override:
            effective_playbook = saved_val.playbook_override

    return calculate_asset_valuation(
        asset_id=asset.id,
        ticker_symbol=asset.ticker_symbol,
        currency=asset.currency or "INR",
        sector=asset.sector,
        industry=asset.industry,
        current_price=cur_price,
        fundamentals=fundamentals,
        financials=financials,
        playbook_override=effective_playbook,
        growth_rate_pct=growth_rate_pct,
        discount_rate_pct=discount_rate_pct,
        terminal_growth_pct=terminal_growth_pct,
        target_pe=target_pe,
        target_ev_ebitda=target_ev_ebitda,
        holding_discount_pct=holding_discount_pct,
        capex_override=capex_override,
    )


@router.get("/{asset_id}/forensics", response_model=schemas.AssetForensicsResponse)
def read_asset_forensics(
    asset_id: uuid.UUID,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
) -> Any:
    """
    Compute quant forensics scores (Piotroski F-Score, Altman Z, Beneish M, Sloan STA),
    capital allocation metrics (ROIC vs WACC, SSGR, ROIIC, Wealth Creation), and
    Common-Size P&L (% of Revenue).
    """
    asset = crud.asset.get(db, id=str(asset_id))
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")

    fundamentals, financials = _load_fundamentals_and_financials(
        db, current_user, asset
    )
    forensics = calculate_asset_forensics(
        asset_id=asset.id,
        ticker_symbol=asset.ticker_symbol,
        sector=asset.sector,
        industry=asset.industry,
        fundamentals=fundamentals,
        financials=financials,
    )
    try:
        asset_dict = {
            "ticker_symbol": asset.ticker_symbol,
            "asset_type": asset.asset_type,
            "exchange": asset.exchange,
            "currency": asset.currency or "INR",
            "isin": asset.isin,
        }
        shp_raw = financial_data_service.get_shareholding_pattern(asset_dict)
        if isinstance(shp_raw, schemas.ShareholdingPatternResponse):
            forensics.shareholding = shp_raw
        elif isinstance(shp_raw, dict):
            forensics.shareholding = schemas.ShareholdingPatternResponse(**shp_raw)

        pit_raw = financial_data_service.get_insider_trades(asset_dict)
        if isinstance(pit_raw, schemas.InsiderTradingSummary):
            forensics.insider_trading = pit_raw
        elif isinstance(pit_raw, dict):
            forensics.insider_trading = schemas.InsiderTradingSummary(**pit_raw)
    except Exception:
        pass
    try:
        asset_dict = {
            "ticker_symbol": asset.ticker_symbol,
            "asset_type": asset.asset_type,
            "exchange": asset.exchange,
            "currency": asset.currency or "INR",
            "isin": asset.isin,
        }
        end_dt = date.today()
        start_dt = end_dt - timedelta(days=730)
        ohlcv = financial_data_service.get_historical_ohlcv(
            asset_dict, start_dt, end_dt, range_key="3Y"
        )
        cache_cli = getattr(financial_data_service.yfinance_provider, "cache_client", None)
        vix_label, vix_val = fetch_market_vix(asset.currency or "INR", cache_cli)
        bench_label, bench_ret, bench_pts = fetch_benchmark_series_1y(
            asset.currency or "INR", cache_cli
        )
        asset_growth_pct: Optional[float] = None
        if financials and len(financials.annual_balance_sheet) >= 2:
            ta_prev = financials.annual_balance_sheet[-2].metrics.get("total_assets")
            ta_curr = financials.annual_balance_sheet[-1].metrics.get("total_assets")
            if ta_prev and ta_curr and ta_prev > 0:
                asset_growth_pct = ((ta_curr / ta_prev) - 1.0) * 100.0
        inst_pct: Optional[float] = None
        if forensics.shareholding and (
            forensics.shareholding.fii_pct is not None
            or forensics.shareholding.dii_pct is not None
        ):
            inst_pct = (forensics.shareholding.fii_pct or 0.0) + (
                forensics.shareholding.dii_pct or 0.0
            )
        forensics.risk_metrics = calculate_asset_risk_metrics(
            ohlcv,
            currency=asset.currency or "INR",
            vix_label=vix_label,
            vix_value=vix_val,
            benchmark_label=bench_label,
            benchmark_return_1y_pct=bench_ret,
            benchmark_points=bench_pts,
            beta=fundamentals.beta if fundamentals else None,
            market_cap=(
                fundamentals.market_cap
                if fundamentals and fundamentals.market_cap
                else (float(asset.market_cap) if asset.market_cap else None)
            ),
            price_to_book=fundamentals.price_to_book if fundamentals else None,
            pe_ratio=fundamentals.pe_ratio if fundamentals else None,
            roe=fundamentals.roe if fundamentals else None,
            asset_growth_pct=asset_growth_pct,
            institutional_pct=inst_pct,
        )
    except Exception:
        pass
    return forensics


@router.get("/{asset_id}/thesis", response_model=schemas.AssetThesisResponse)
def read_asset_thesis(
    asset_id: uuid.UUID,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
) -> Any:
    """
    Retrieve the current user's saved valuation assumptions, SOTP inputs, and thesis notes.
    """
    asset = crud.asset.get(db, id=str(asset_id))
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")

    row = (
        db.query(AssetValuation)
        .filter(
            AssetValuation.asset_id == asset.id,
            AssetValuation.user_id == current_user.id,
        )
        .first()
    )
    if not row:
        return schemas.AssetThesisResponse(asset_id=asset.id)

    return schemas.AssetThesisResponse(
        asset_id=asset.id,
        playbook_override=row.playbook_override,
        scenarios_json=row.scenarios_json,
        sotp_json=row.sotp_json,
        target_buy_price=row.target_buy_price,
        margin_of_safety_pct=row.margin_of_safety_pct,
        thesis_notes=row.thesis_notes,
        updated_at=row.updated_at.isoformat() if row.updated_at else None,
    )



@router.put("/{asset_id}/thesis", response_model=schemas.AssetThesisResponse)
def upsert_asset_thesis(
    asset_id: uuid.UUID,
    payload: schemas.AssetThesisPayload,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
) -> Any:
    """
    Save or update the current user's valuation assumptions, SOTP inputs, and thesis notes.
    """
    asset = crud.asset.get(db, id=str(asset_id))
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")

    row = (
        db.query(AssetValuation)
        .filter(
            AssetValuation.asset_id == asset.id,
            AssetValuation.user_id == current_user.id,
        )
        .first()
    )
    if not row:
        row = AssetValuation(
            asset_id=asset.id,
            user_id=current_user.id,
        )
        db.add(row)

    row.playbook_override = payload.playbook_override
    row.scenarios_json = payload.scenarios_json
    row.sotp_json = payload.sotp_json
    row.target_buy_price = payload.target_buy_price
    row.margin_of_safety_pct = payload.margin_of_safety_pct
    row.thesis_notes = payload.thesis_notes

    db.commit()
    db.refresh(row)

    return schemas.AssetThesisResponse(
        asset_id=asset.id,
        playbook_override=row.playbook_override,
        scenarios_json=row.scenarios_json,
        sotp_json=row.sotp_json,
        target_buy_price=row.target_buy_price,
        margin_of_safety_pct=row.margin_of_safety_pct,
        thesis_notes=row.thesis_notes,
        updated_at=row.updated_at.isoformat() if row.updated_at else None,
    )


def _get_or_create_valuation_row(
    db: Session, asset_id: uuid.UUID, user_id: uuid.UUID
) -> AssetValuation:
    row = (
        db.query(AssetValuation)
        .filter(
            AssetValuation.asset_id == asset_id,
            AssetValuation.user_id == user_id,
        )
        .first()
    )
    if not row:
        row = AssetValuation(asset_id=asset_id, user_id=user_id)
        db.add(row)
    return row


@router.get(
    "/{asset_id}/management-quality",
    response_model=schemas.ManagementQualityChecklistResponse,
)
def read_management_quality(
    asset_id: uuid.UUID,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
) -> Any:
    """Return Management Quality & Governance checklist for an asset."""
    asset = crud.asset.get(db, id=str(asset_id))
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")

    _, financials = _load_fundamentals_and_financials(db, current_user, asset)
    row = (
        db.query(AssetValuation)
        .filter(
            AssetValuation.asset_id == asset.id,
            AssetValuation.user_id == current_user.id,
        )
        .first()
    )
    stored = (
        schemas.ManagementQualityChecklistInput(**row.management_quality_json)
        if row and row.management_quality_json
        else schemas.ManagementQualityChecklistInput()
    )
    return evaluate_management_quality(
        asset.id,
        asset.ticker_symbol,
        financials,
        stored,
        updated_at=row.updated_at.isoformat() if row and row.updated_at else None,
    )


@router.put(
    "/{asset_id}/management-quality",
    response_model=schemas.ManagementQualityChecklistResponse,
)
def upsert_management_quality(
    asset_id: uuid.UUID,
    payload: schemas.ManagementQualityChecklistInput,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
) -> Any:
    """Save or update Management Quality & Governance checklist inputs."""
    asset = crud.asset.get(db, id=str(asset_id))
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")

    row = _get_or_create_valuation_row(db, asset.id, current_user.id)
    row.management_quality_json = model_dump(payload)
    db.commit()
    db.refresh(row)

    _, financials = _load_fundamentals_and_financials(db, current_user, asset)
    return evaluate_management_quality(
        asset.id,
        asset.ticker_symbol,
        financials,
        payload,
        updated_at=row.updated_at.isoformat() if row.updated_at else None,
    )


@router.get(
    "/{asset_id}/expected-return",
    response_model=schemas.ExpectedReturnResponse,
)
def read_expected_return(
    asset_id: uuid.UUID,
    horizon_years: Optional[int] = Query(None, ge=1, le=15),
    eps_cagr_pct: Optional[float] = Query(None, ge=-50.0, le=100.0),
    dividend_yield_pct: Optional[float] = Query(None, ge=0.0, le=30.0),
    target_exit_pe: Optional[float] = Query(None, ge=1.0, le=150.0),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
) -> Any:
    """Compute N-year annualized Expected Return projection."""
    asset = crud.asset.get(db, id=str(asset_id))
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")

    asset_dict = {
        "ticker_symbol": asset.ticker_symbol,
        "asset_type": asset.asset_type,
        "exchange": asset.exchange,
        "currency": asset.currency or "INR",
        "isin": asset.isin,
    }
    prices = financial_data_service.get_current_prices([asset_dict])
    cur_price_dec = prices.get(asset.ticker_symbol, {}).get("current_price")
    cur_price = float(cur_price_dec) if cur_price_dec is not None else None
    fundamentals, financials = _load_fundamentals_and_financials(
        db, current_user, asset
    )

    row = (
        db.query(AssetValuation)
        .filter(
            AssetValuation.asset_id == asset.id,
            AssetValuation.user_id == current_user.id,
        )
        .first()
    )
    saved = (
        schemas.ExpectedReturnInput(**row.expected_return_json)
        if row and row.expected_return_json
        else schemas.ExpectedReturnInput()
    )
    effective = schemas.ExpectedReturnInput(
        horizon_years=horizon_years if horizon_years is not None else saved.horizon_years,
        eps_cagr_pct=eps_cagr_pct if eps_cagr_pct is not None else saved.eps_cagr_pct,
        dividend_yield_pct=(
            dividend_yield_pct if dividend_yield_pct is not None else saved.dividend_yield_pct
        ),
        target_exit_pe=(
            target_exit_pe if target_exit_pe is not None else saved.target_exit_pe
        ),
    )
    return compute_expected_return(
        asset.id,
        asset.ticker_symbol,
        asset.currency or "INR",
        cur_price,
        fundamentals,
        financials,
        effective,
        updated_at=row.updated_at.isoformat() if row and row.updated_at else None,
    )


@router.put(
    "/{asset_id}/expected-return",
    response_model=schemas.ExpectedReturnResponse,
)
def upsert_expected_return(
    asset_id: uuid.UUID,
    payload: schemas.ExpectedReturnInput,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
) -> Any:
    """Save or update Expected Return assumptions and return updated projection."""
    asset = crud.asset.get(db, id=str(asset_id))
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")

    row = _get_or_create_valuation_row(db, asset.id, current_user.id)
    row.expected_return_json = model_dump(payload)
    db.commit()
    db.refresh(row)

    asset_dict = {
        "ticker_symbol": asset.ticker_symbol,
        "asset_type": asset.asset_type,
        "exchange": asset.exchange,
        "currency": asset.currency or "INR",
        "isin": asset.isin,
    }
    prices = financial_data_service.get_current_prices([asset_dict])
    cur_price_dec = prices.get(asset.ticker_symbol, {}).get("current_price")
    cur_price = float(cur_price_dec) if cur_price_dec is not None else None
    fundamentals, financials = _load_fundamentals_and_financials(
        db, current_user, asset
    )
    return compute_expected_return(
        asset.id,
        asset.ticker_symbol,
        asset.currency or "INR",
        cur_price,
        fundamentals,
        financials,
        payload,
        updated_at=row.updated_at.isoformat() if row.updated_at else None,
    )
