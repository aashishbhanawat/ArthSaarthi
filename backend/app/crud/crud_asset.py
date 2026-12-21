import uuid
from typing import List, Optional

from sqlalchemy import func, or_
from sqlalchemy.orm import Session, joinedload

from app import crud, models, schemas
from app.crud.base import CRUDBase
from app.models.asset import Asset
from app.schemas.asset import AssetCreate, AssetUpdate
from app.services.financial_data_service import financial_data_service


class CRUDAsset(CRUDBase[Asset, AssetCreate, AssetUpdate]):
    def get_or_create_by_ticker(
        self,
        db: Session,
        *,
        ticker_symbol: str,
        asset_type: Optional[str] = None,
    ) -> Optional[Asset]:
        """
        Gets an asset by ticker symbol or ISIN: prefix. If it doesn't exist,
        it fetches details from an external service and creates it.
        """
        db_asset = self.get_by_ticker(db, ticker_symbol=ticker_symbol)
        if db_asset:
            return db_asset

        # Asset not found locally, fetch details from the financial data service
        # This service also handles the ISIN: prefix
        details = financial_data_service.get_asset_details(
            ticker_symbol, asset_type=asset_type
        )
        if not details:
            return None  # Could not find asset details externally

        # Create the new asset.
        # Use the canonical ticker from details if available (e.g. AMFI scheme code)
        final_ticker = details.get("ticker_symbol") or ticker_symbol.upper()

        # Double check if we already have this asset by its canonical ticker
        db_asset = self.get_by_ticker(db, ticker_symbol=final_ticker)
        if db_asset:
            return db_asset

        extra_fields = {k: v for k, v in details.items() if k != "ticker_symbol"}
        if ticker_symbol.upper().startswith("ISIN:") and not extra_fields.get("isin"):
            extra_fields["isin"] = ticker_symbol.split(":", 1)[1].upper()

        new_asset_data = AssetCreate(
            ticker_symbol=final_ticker,
            **extra_fields,
        )
        return self.create(db=db, obj_in=new_asset_data)

    def get_all_by_type_and_portfolio(
        self, db: Session, *, asset_type: str, portfolio_id: uuid.UUID
    ) -> List[Asset]:
        """
        Retrieves all assets of a specific type that have at least one
        transaction in the specified portfolio.
        """
        return (
            db.query(self.model)
            .join(models.Transaction)
            .filter(
                models.Transaction.portfolio_id == portfolio_id,
                self.model.asset_type == asset_type,
            )
            .distinct()
            .all()
        )

    def get_multi_by_portfolio(
        self, db: Session, *, portfolio_id: uuid.UUID, asset_type: Optional[str] = None
    ) -> List[Asset]:
        """
        Retrieves all assets that have at least one transaction in the
        specified portfolio.
        """
        query = (
            db.query(self.model)
            .join(models.Transaction)
            .filter(models.Transaction.portfolio_id == portfolio_id)
        )

        # Join with Asset to filter by asset_type if provided
        if asset_type:
            query = query.filter(self.model.asset_type == asset_type)

        return query.distinct().all()

    def create_ppf_and_first_contribution(
        self, db: Session, *, portfolio_id: uuid.UUID, ppf_in: schemas.PpfAccountCreate
    ) -> models.Transaction:
        """
        Creates a PPF Asset and its initial contribution transaction.
        """
        # 1. Create the Asset
        user_id = (
            db.query(models.Portfolio.user_id)
            .filter(models.Portfolio.id == portfolio_id)
            .limit(1)
            .scalar()
        )
        user_id_short = ""
        if user_id:
            user_id_short = f"{str(user_id)[:8]}-"

        suffix = ppf_in.account_number or uuid.uuid4().hex[:8]
        ticker = f"PPF-{user_id_short}{suffix}".upper()

        asset_in = schemas.AssetCreate(
            name=ppf_in.institution_name,
            ticker_symbol=ticker,
            asset_type="PPF",
            currency="INR",
            account_number=ppf_in.account_number,
            opening_date=ppf_in.opening_date,
        )
        new_asset = self.create(db=db, obj_in=asset_in)

        # 2. Create the first contribution transaction
        from datetime import datetime, time

        new_transaction_in = schemas.TransactionCreate(
            asset_id=new_asset.id,
            portfolio_id=portfolio_id,
            transaction_type="CONTRIBUTION",
            quantity=ppf_in.amount,
            price_per_unit=1,
            # Android JSON payload compatibility workaround
            # Chaquopy (via local backend) needs string-based isoformat dates
            # which does not accept bare date objects for datetime fields.
            transaction_date=(
                datetime.combine(ppf_in.contribution_date, time.min).isoformat()
                if ppf_in.contribution_date
                else None
            ),
            fees=0,
        )
        new_transaction = crud.transaction.create_with_portfolio(
            db=db, obj_in=new_transaction_in, portfolio_id=portfolio_id
        )
        return new_transaction

    def get_by_ticker(self, db: Session, *, ticker_symbol: str) -> Asset | None:
        if not ticker_symbol or not isinstance(ticker_symbol, str):
            return None

        # Handle ISIN: prefix (check both `isin` column and `ticker_symbol` column)
        if ticker_symbol.upper().startswith("ISIN:"):
            isin_code = ticker_symbol.split(":", 1)[1]
            by_isin = self.get_by_isin(db, isin_code=isin_code)
            if by_isin:
                return by_isin

        return (
            db.query(self.model)
            .filter(self.model.ticker_symbol == ticker_symbol.upper())
            .first()
        )

    def get_by_isin(self, db: Session, *, isin_code: str) -> Asset | None:
        if not isin_code or not isinstance(isin_code, str):
            return None

        return db.query(self.model).filter(self.model.isin == isin_code.upper()).first()

    def search_by_name_or_ticker(
        self, db: Session, *, query: str, asset_type: Optional[str | List[str]] = None
    ) -> List[Asset]:
        # Use ILIKE for case-insensitive search on PostgreSQL, and it works
        # correctly on SQLite as well, providing a consistent behavior.
        search_term = f"%{query}%"
        db_query = db.query(self.model).filter(
            or_(
                self.model.name.ilike(search_term),
                self.model.ticker_symbol.ilike(search_term),
            )
        )
        if asset_type:
            if isinstance(asset_type, list):
                db_query = db_query.filter(
                    func.upper(self.model.asset_type).in_(
                        [t.upper() for t in asset_type]
                    )
                )
            else:
                # Use case-insensitive comparison for asset_type
                db_query = db_query.filter(
                    func.upper(self.model.asset_type) == asset_type.upper()
                )

        # Eager load bond details if asset_type is BOND
        if asset_type == "BOND":
            db_query = db_query.options(joinedload(self.model.bond))
        return db_query.limit(10).all()


asset = CRUDAsset(Asset)
