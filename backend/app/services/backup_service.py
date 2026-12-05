import logging
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app import crud, models, schemas
from app.schemas.transaction import TransactionType

logger = logging.getLogger(__name__)

BACKUP_VERSION = "1.2"


def _serialize_date(d: Any) -> str | None:
    if isinstance(d, datetime):
        return d.strftime("%Y-%m-%d")
    if isinstance(d, date):
        return d.strftime("%Y-%m-%d")
    if isinstance(d, str):
        return d.split("T")[0]
    return None


def _serialize_decimal(d: Decimal | None) -> float | None:
    if d is None:
        return None
    return float(d)


def _parse_decimal(v: Any, default: str = "0") -> Decimal:
    if v is None:
        return Decimal(default)
    if isinstance(v, Decimal):
        return v
    return Decimal(str(v))


def _parse_date(d: Any) -> date | None:
    if not d:
        return None
    if isinstance(d, datetime):
        return d.date()
    if isinstance(d, date):
        return d
    if isinstance(d, str):
        cleaned = d.split("T")[0]
        return datetime.strptime(cleaned, "%Y-%m-%d").date()
    return None


def _parse_datetime(d: Any) -> datetime | None:
    if not d:
        return None
    if isinstance(d, datetime):
        return d
    if isinstance(d, date):
        return datetime.combine(d, datetime.min.time())
    if isinstance(d, str):
        try:
            return datetime.fromisoformat(d.replace("Z", "+00:00"))
        except ValueError:
            parsed = _parse_date(d)
            if parsed is not None:
                return datetime.combine(parsed, datetime.min.time())
    return None


def create_backup(db: Session, user_id: uuid.UUID) -> Dict[str, Any]:
    user = crud.user.get(db, id=user_id)
    if not user:
        raise ValueError("User not found")

    # Fetch Portfolios
    portfolios = crud.portfolio.get_multi_by_owner(db, user_id=user_id)
    portfolio_map = {p.id: p.name for p in portfolios}

    # Fetch Transactions (iterating portfolios)
    all_transactions = []
    transaction_assets = set()

    for p in portfolios:
        txs = crud.transaction.get_multi_by_portfolio(db, portfolio_id=p.id)
        for tx in txs:
            transaction_assets.add(tx.asset_id)
            t_type = tx.transaction_type
            if t_type == TransactionType.CONTRIBUTION:
                t_type = "PPF_CONTRIBUTION"

            asset = crud.asset.get(db, id=tx.asset_id)

            tx_data = {
                "portfolio_name": p.name,
                "transaction_type": t_type,
                "quantity": _serialize_decimal(tx.quantity),
                "price_per_unit": _serialize_decimal(tx.price_per_unit),
                "transaction_date": _serialize_date(tx.transaction_date),
                "fees": _serialize_decimal(tx.fees),
                "details": tx.details,
            }

            if asset:
                if asset.asset_type == "PPF":
                    tx_data["ppf_account_number"] = asset.account_number
                else:
                    tx_data["ticker_symbol"] = asset.ticker_symbol
                    tx_data["isin"] = asset.isin

            all_transactions.append(tx_data)

    # Fetch Assets for Definitions (PPF, Bonds)
    ppf_accounts = []
    bonds = []

    # Use a set to track processed assets to avoid duplicates in definitions
    processed_assets = set()

    if transaction_assets:
        for aid in transaction_assets:
            if aid in processed_assets:
                continue
            processed_assets.add(aid)

            a = crud.asset.get(db, id=aid)
            if a:
                if a.asset_type == "PPF":
                    ppf_accounts.append(
                        {
                            "account_number": a.account_number,
                            "institution": a.name,
                            "opening_date": _serialize_date(a.opening_date),
                        }
                    )
                elif a.asset_type == "BOND":
                    # Access related bond - handling both relationship styles just in
                    # case
                    b = a.bond
                    if isinstance(b, list) and b:
                        b = b[0]

                    if b:
                        bonds.append(
                            {
                                "name": a.name,
                                "isin": a.isin,
                                "bond_type": b.bond_type,
                                "coupon_rate": _serialize_decimal(b.coupon_rate),
                                "face_value": _serialize_decimal(b.face_value),
                                "maturity_date": _serialize_date(b.maturity_date),
                            }
                        )

    # Fetch FDs
    fds = (
        db.query(models.FixedDeposit)
        .filter(models.FixedDeposit.user_id == user_id)
        .all()
    )
    fd_list = []
    for fd in fds:
        p_name = portfolio_map.get(fd.portfolio_id)
        fd_list.append(
            {
                "portfolio_name": p_name,
                "account_number": fd.account_number,
                "institution": fd.name,
                "principal": _serialize_decimal(fd.principal_amount),
                "interest_rate": _serialize_decimal(fd.interest_rate),
                "start_date": _serialize_date(fd.start_date),
                "maturity_date": _serialize_date(fd.maturity_date),
                "compounding_frequency": fd.compounding_frequency.upper()
                if fd.compounding_frequency
                else "ANNUALLY",
                "payout_type": fd.interest_payout.upper()
                if fd.interest_payout
                else "CUMULATIVE",
            }
        )

    # Fetch RDs
    rds = (
        db.query(models.RecurringDeposit)
        .filter(models.RecurringDeposit.user_id == user_id)
        .all()
    )
    rd_list = []
    for rd in rds:
        p_name = portfolio_map.get(rd.portfolio_id)
        rd_list.append(
            {
                "portfolio_name": p_name,
                "account_number": rd.account_number,
                "institution": rd.name,
                "monthly_installment": _serialize_decimal(rd.monthly_installment),
                "interest_rate": _serialize_decimal(rd.interest_rate),
                "start_date": _serialize_date(rd.start_date),
                "tenure_months": rd.tenure_months,
            }
        )

    # Fetch Goals
    goals = crud.goal.get_multi_by_owner(db, user_id=user_id)
    goal_list = []
    for g in goals:
        linked_names = []
        linked_assets = []
        for link in g.links:
            if link.portfolio:
                linked_names.append(link.portfolio.name)
            elif link.asset:
                linked_assets.append(link.asset.ticker_symbol)

        goal_list.append(
            {
                "name": g.name,
                "target_amount": _serialize_decimal(g.target_amount),
                "target_date": _serialize_date(g.target_date),
                "linked_portfolios": linked_names,
                "linked_assets": linked_assets,
            }
        )

    # Fetch Watchlists
    watchlists = crud.watchlist.get_multi_by_user(db, user_id=user_id)
    watchlist_list = []
    for w in watchlists:
        items = [wi.asset.ticker_symbol for wi in w.items if wi.asset]
        watchlist_list.append({"name": w.name, "items": items})

    # Portfolios list
    portfolio_list = [
        {"name": p.name, "description": p.description} for p in portfolios
    ]

    data = {
        "portfolios": portfolio_list,
        "transactions": all_transactions,
        "fixed_deposits": fd_list,
        "recurring_deposits": rd_list,
        "ppf_accounts": ppf_accounts,
        "bonds": bonds,
        "goals": goal_list,
        "watchlists": watchlist_list,
    }

    return {
        "metadata": {
            "version": BACKUP_VERSION,
            "export_date": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
        },
        "data": data,
    }


def restore_backup(db: Session, user_id: uuid.UUID, backup_data: Dict[str, Any]):
    metadata = backup_data.get("metadata", {})
    # Basic version check (allow major version match 1.x)
    version = metadata.get("version", "0.0")
    if not version.startswith("1."):
        raise HTTPException(
            status_code=400, detail=f"Unsupported backup version: {version}"
        )

    data = backup_data.get("data", {})

    try:
        with db.begin_nested():
            # 1. Delete Phase
            # Delete Watchlists
            watchlists = crud.watchlist.get_multi_by_user(db, user_id=user_id)
            for w in watchlists:
                db.delete(w)

            # Delete Goals
            goals = crud.goal.get_multi_by_owner(db, user_id=user_id)
            for g in goals:
                db.delete(g)

            # Delete FDs
            db.query(models.FixedDeposit).filter(
                models.FixedDeposit.user_id == user_id
            ).delete()

            # Delete RDs
            db.query(models.RecurringDeposit).filter(
                models.RecurringDeposit.user_id == user_id
            ).delete()

            # Delete Portfolios (Cascades transactions)
            portfolios = crud.portfolio.get_multi_by_owner(db, user_id=user_id)
            for p in portfolios:
                db.delete(p)

            db.flush()  # Ensure deletions are applied before recreation

            # 2. Restore Phase

            # Create Portfolios
            portfolio_map = {}  # name -> id
            for p_data in data.get("portfolios", []):
                p_in = schemas.PortfolioCreate(
                    name=p_data["name"], description=p_data.get("description")
                )
                p = crud.portfolio.create_with_owner(db, obj_in=p_in, user_id=user_id)
                portfolio_map[p.name] = p.id

            # Create Watchlists
            watchlist_map = {}  # name -> id
            for w_data in data.get("watchlists", []):
                w_in = schemas.WatchlistCreate(name=w_data["name"])
                w = crud.watchlist.create_with_user(db, obj_in=w_in, user_id=user_id)
                watchlist_map[w.name] = w.id

                for ticker in w_data.get("items", []):
                    asset = crud.asset.get_or_create_by_ticker(db, ticker_symbol=ticker)
                    if asset:
                        crud.watchlist_item.create_with_watchlist_and_user(
                            db,
                            obj_in=schemas.WatchlistItemCreate(asset_id=asset.id),
                            watchlist_id=w.id,
                            user_id=user_id,
                        )

            # Independent Assets: PPF
            for ppf_data in data.get("ppf_accounts", []):
                user_id_short = f"{str(user_id)[:8]}-"
                new_ticker = f"PPF-{user_id_short}{ppf_data['account_number']}".upper()
                asset = crud.asset.get_by_ticker(db, ticker_symbol=new_ticker)
                if not asset:
                    # Create Asset
                    asset_in = schemas.AssetCreate(
                        name=ppf_data["institution"],
                        ticker_symbol=new_ticker,
                        asset_type="PPF",
                        currency="INR",
                        account_number=ppf_data["account_number"],
                        opening_date=_parse_date(ppf_data.get("opening_date")),
                    )
                    crud.asset.create(db, obj_in=asset_in)

            # Independent Assets: Bonds
            for bond_data in data.get("bonds", []):
                isin = bond_data.get("isin")
                if not isin:
                    continue
                # Check if asset exists by ISIN or Ticker? ISIN is unique
                # Models don't always have ISIN unique constraint enforced in get_by,
                # but Asset model has unique index on ISIN.
                asset = db.query(models.Asset).filter(models.Asset.isin == isin).first()
                if not asset:
                    # Create Asset
                    asset_in = schemas.AssetCreate(
                        name=bond_data["name"],
                        ticker_symbol=isin,  # Bonds use ISIN as ticker
                        # Requirement doesn't specify ticker for bonds in backup.
                        # We can assume ticker=isin or check if backup provides ticker?
                        asset_type="BOND",
                        currency="INR",
                        isin=isin,
                    )
                    # Need unique ticker. If Bond definition doesn't have ticker, use
                    # ISIN.
                    asset = crud.asset.create(db, obj_in=asset_in)

                    # Create Bond details
                    bond_in = schemas.BondCreate(
                        asset_id=asset.id,
                        bond_type=bond_data["bond_type"],
                        face_value=_parse_decimal(bond_data["face_value"]),
                        coupon_rate=_parse_decimal(bond_data["coupon_rate"]),
                        maturity_date=_parse_date(bond_data["maturity_date"]),
                        isin=isin,
                    )
                    crud.bond.create(db, obj_in=bond_in)

            # FDs
            for fd_data in data.get("fixed_deposits", []):
                p_name = fd_data.get("portfolio_name")
                if p_name and p_name in portfolio_map:
                    fd_in = schemas.FixedDepositCreate(
                        name=fd_data["institution"],
                        account_number=fd_data["account_number"],
                        principal_amount=_parse_decimal(fd_data["principal"]),
                        interest_rate=_parse_decimal(fd_data["interest_rate"]),
                        start_date=_parse_date(fd_data["start_date"]),
                        maturity_date=_parse_date(fd_data["maturity_date"]),
                        compounding_frequency=fd_data.get("compounding_frequency"),
                        interest_payout=fd_data.get("payout_type"),
                        portfolio_id=portfolio_map[p_name],
                    )
                    crud.fixed_deposit.create_with_owner(
                        db, obj_in=fd_in, owner_id=user_id
                    )

            # RDs
            for rd_data in data.get("recurring_deposits", []):
                p_name = rd_data.get("portfolio_name")
                if p_name and p_name in portfolio_map:
                    rd_in = schemas.RecurringDepositCreate(
                        name=rd_data["institution"],
                        account_number=rd_data["account_number"],
                        monthly_installment=_parse_decimal(rd_data["monthly_installment"]),
                        interest_rate=_parse_decimal(rd_data["interest_rate"]),
                        start_date=_parse_date(rd_data["start_date"]),
                        tenure_months=rd_data.get("tenure_months", 12),
                        portfolio_id=portfolio_map[p_name],
                    )
                    crud.recurring_deposit.create_with_owner(
                        db, obj_in=rd_in, owner_id=user_id
                    )

            # Transactions
            transactions = data.get("transactions", [])

            def get_tx_sort_key(tx):
                t_date = tx.get("transaction_date")
                t_date_str = _serialize_date(t_date) or ""
                t_type = tx.get("transaction_type")
                priority = 2 if t_type and str(t_type).upper() == "SELL" else 1
                return (t_date_str, priority)

            sorted_transactions = sorted(transactions, key=get_tx_sort_key)

            for tx_data in sorted_transactions:
                p_name = tx_data.get("portfolio_name")
                if not p_name or p_name not in portfolio_map:
                    continue

                p_id = portfolio_map[p_name]
                t_type = tx_data.get("transaction_type")
                if t_type and isinstance(t_type, str):
                    t_type = t_type.upper()
                if t_type == "PPF_CONTRIBUTION":
                    t_type = TransactionType.CONTRIBUTION

                # Skip sell-to-cover SELL transactions - they are auto-created
                # when restoring the parent RSU_VEST transaction
                details = tx_data.get("details")
                if t_type == "SELL" and details and details.get("related_rsu_vest_id"):
                    logger.debug(f"Skipping sell-to-cover SELL: {tx_data}")
                    continue

                # Find Asset
                asset = None
                if "ppf_account_number" in tx_data:
                    user_id_short = f"{str(user_id)[:8]}-"
                    acc_num = tx_data["ppf_account_number"]
                    new_ticker = f"PPF-{user_id_short}{acc_num}".upper()
                    asset = crud.asset.get_by_ticker(db, ticker_symbol=new_ticker)
                elif "isin" in tx_data and tx_data["isin"]:
                    # First try to find by ISIN in the database
                    asset = (
                        db.query(models.Asset)
                        .filter(models.Asset.isin == tx_data["isin"])
                        .first()
                    )
                    # If not found in DB, try looking up ISIN in AMFI data
                    if not asset:
                        try:
                            from app.services.providers.amfi_provider import (
                                amfi_provider,
                            )

                            isin_code = tx_data["isin"]
                            all_mf_data = amfi_provider.get_all_nav_data()
                            for scheme_code, mf_info in all_mf_data.items():
                                isin_match = mf_info.get("isin") == isin_code
                                isin2_match = mf_info.get("isin2") == isin_code
                                if isin_match or isin2_match:
                                    # Found in AMFI - create the asset
                                    logger.info(
                                        f"Found MF in AMFI: {isin_code} -> "
                                        f"{mf_info.get('scheme_name', scheme_code)}"
                                    )
                                    asset = crud.asset.get_or_create_by_ticker(
                                        db,
                                        ticker_symbol=scheme_code,
                                        asset_type="Mutual Fund",
                                    )
                                    break
                        except Exception as e:
                            logger.warning(f"AMFI lookup failed for {tx_data}: {e}")
                    # Final fallback: try yfinance with ticker_symbol
                    if not asset and "ticker_symbol" in tx_data:
                        logger.debug(
                            f"AMFI lookup failed, trying yfinance: "
                            f"{tx_data['ticker_symbol']}"
                        )
                        asset = crud.asset.get_or_create_by_ticker(
                            db, ticker_symbol=tx_data["ticker_symbol"]
                        )
                elif "ticker_symbol" in tx_data:
                    logger.debug(
                        f"Looking up foreign stock via yfinance: "
                        f"{tx_data['ticker_symbol']}"
                    )
                    asset = crud.asset.get_or_create_by_ticker(
                        db, ticker_symbol=tx_data["ticker_symbol"]
                    )

                if not asset:
                    # Log warning but skip? Or fail?
                    # We should try best effort.
                    logger.warning(f"Could not find asset for transaction: {tx_data}")
                    continue

                # Create Transaction
                tx_in = schemas.TransactionCreate(
                    asset_id=asset.id,
                    transaction_type=t_type,
                    quantity=_parse_decimal(tx_data["quantity"]),
                    price_per_unit=_parse_decimal(tx_data["price_per_unit"]),
                    transaction_date=_parse_datetime(tx_data["transaction_date"]),
                    fees=_parse_decimal(tx_data.get("fees", 0)),
                    details=tx_data.get("details"),
                )
                crud.transaction.create_with_portfolio(
                    db, obj_in=tx_in, portfolio_id=p_id
                )

            # Goals
            for g_data in data.get("goals", []):
                g_in = schemas.GoalCreate(
                    name=g_data["name"],
                    target_amount=_parse_decimal(g_data["target_amount"]),
                    target_date=_parse_date(g_data["target_date"]),
                )
                goal = crud.goal.create_with_owner(db, obj_in=g_in, user_id=user_id)

                # Links
                for p_name in g_data.get("linked_portfolios", []):
                    if p_name in portfolio_map:
                        crud.goal_link.create_with_owner(
                            db,
                            obj_in=schemas.GoalLinkCreate(
                                goal_id=goal.id, portfolio_id=portfolio_map[p_name]
                            ),
                            user_id=user_id,
                        )

                # Asset Links
                for ticker in g_data.get("linked_assets", []):
                    asset = crud.asset.get_by_ticker(db, ticker_symbol=ticker)
                    if asset:
                        crud.goal_link.create_with_owner(
                            db,
                            obj_in=schemas.GoalLinkCreate(
                                goal_id=goal.id, asset_id=asset.id
                            ),
                            user_id=user_id,
                        )

        db.commit()

        # Comprehensive cache invalidation after restore
        from app.cache.factory import get_cache_client

        cache = get_cache_client()

        # 1. Collect all keys to delete
        keys_to_delete = [
            f"analytics:dashboard_summary:{user_id}",
            f"analytics:all_portfolios_holdings_and_summary:{user_id}",
        ]
        for range_str in ["7d", "30d", "1y", "all"]:
            keys_to_delete.append(f"analytics:dashboard_history:{user_id}:{range_str}")

        # 2. Portfolio and asset-level keys for all restored portfolios
        for p_name, p_id in portfolio_map.items():
            keys_to_delete.extend(
                [
                    f"analytics:portfolio_holdings_and_summary:{p_id}",
                    f"analytics:portfolio_analytics:{p_id}",
                ]
            )

            # Asset-level analytics for this portfolio
            portfolio_assets = crud.asset.get_multi_by_portfolio(db, portfolio_id=p_id)
            for asset in portfolio_assets:
                keys_to_delete.append(f"analytics:asset_analytics:{asset.id}")

        # 3. Bulk delete all collected cache keys
        if cache:
            cache.delete_multi(keys_to_delete)

        # 4. Bulk delete snapshots for all restored portfolios
        if portfolio_map:
            try:
                from sqlalchemy import delete as sql_delete

                from app.models.portfolio_snapshot import DailyPortfolioSnapshot

                portfolio_ids = list(portfolio_map.values())
                stmt = sql_delete(DailyPortfolioSnapshot).where(
                    DailyPortfolioSnapshot.portfolio_id.in_(portfolio_ids)
                )
                result = db.execute(stmt)
                db.commit()
                logger.info(
                    f"Deleted {result.rowcount} snapshots for "
                    f"{len(portfolio_ids)} restored portfolios."
                )
            except Exception as e:
                logger.warning(
                    f"Failed to delete snapshots for restored portfolios: {e}"
                )

        logger.info(f"Invalidated all caches for user {user_id} after restore")

    except Exception:
        db.rollback()
        logger.error("Restore failed", exc_info=True)
        raise HTTPException(status_code=500, detail="Restore failed.")
