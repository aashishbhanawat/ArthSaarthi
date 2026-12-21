import collections
import logging
import re
import zipfile
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Optional, Set, Tuple

import pandas as pd
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import crud, models, schemas
from app.schemas.bond import BondCreate
from app.schemas.enums import BondType, PaymentFrequency

# Setup logger
logger = logging.getLogger(__name__)


class AssetSeeder:
    # Commit every N assets for live progress updates
    COMMIT_BATCH_SIZE = 500

    def __init__(self, db: Session, debug: bool = False):
        self.db = db
        self.debug = debug
        self.created_count = 0
        self.skipped_count = 0
        self.alias_count = 0
        self.skipped_series_counts = collections.Counter()
        self._pending_commits = 0  # Track pending assets since last commit
        self.nse_series_map = {}  # ISIN -> Series mapping from NSEScripMaster

        # Caches to prevent duplicates
        self.existing_isins: Set[str] = set()
        self.existing_tickers: Set[str] = set()
        self.existing_composite_keys: Set[Tuple[str, str, str]] = set()

        self._load_existing_assets()

    def _load_existing_assets(self):
        """Loads existing assets into memory to minimize DB queries."""
        # Check if tables exist first
        from sqlalchemy import inspect

        inspector = inspect(self.db.bind)
        if not inspector.has_table("assets"):
            return

        # Auto-correct any previously misclassified assets (Issue #438)
        self._fix_misclassified_bonds()

        assets = self.db.query(
            models.Asset.isin,
            models.Asset.ticker_symbol,
            models.Asset.name,
            models.Asset.asset_type,
            models.Asset.currency,
        ).all()

        for isin, ticker, name, atype, currency in assets:
            if isin:
                self.existing_isins.add(isin)
            if ticker:
                self.existing_tickers.add(ticker)
            self.existing_composite_keys.add((name, atype, currency))

        if self.debug:
            print(
                f"[DEBUG] Loaded {len(self.existing_isins)} ISINs, "
                f"{len(self.existing_tickers)} Tickers."
            )

    def _fix_misclassified_bonds(self):
        """Auto-corrects previously misclassified BOND assets."""
        try:
            from sqlalchemy.orm import joinedload

            # Query existing assets that are classified as BOND
            bond_assets = (
                self.db.query(models.Asset)
                .options(joinedload(models.Asset.bond))
                .filter(models.Asset.asset_type == "BOND")
                .all()
            )

            months = [
                "JAN",
                "FEB",
                "MAR",
                "APR",
                "MAY",
                "JUN",
                "JUL",
                "AUG",
                "SEP",
                "OCT",
                "NOV",
                "DEC",
            ]
            corrected_count = 0

            for asset in bond_assets:
                name = asset.name.upper()
                ticker = asset.ticker_symbol.upper()

                # Check if it matches any strong bond indicators under new rules
                # 1. Government / Sovereign Bonds
                is_gov = (
                    any(
                        k in name
                        for k in [
                            "GSEC",
                            "GOI",
                            "SDL",
                            "STRIP",
                            "T-BILL",
                            "TBILL",
                            "TREASURY BILL",
                        ]
                    )
                    or "SGB" in ticker
                    or "SOVEREIGN GOLD" in name
                )

                # 2. Corporate Bond Keywords
                is_corp_kw = any(
                    k in name
                    for k in [
                        "NCD",
                        "DEBENTURE",
                        "PERP",
                        "ZEROCOUP",
                        "SUB DEBT",
                        "TIER I",
                        "TIER II",
                        "UPPER TIER",
                        "INFRA BOND",
                    ]
                )

                # 3. Bond Structural Indicators
                has_fv = bool(re.search(r"\bFV\s*\d+\s*(L|LAC|CR|K|00)\b", name))
                has_complex_date = bool(re.search(r"\d{2}[A-Z]{2,3}\d{2}", name))
                has_series = bool(
                    re.search(r"\b(SR|SERIES|OP|OPT)\s*[-]?\s*[IVX\d]+\b", name)
                )
                is_tax_free = "TAX FREE" in name

                # 4. Contextual Heuristics
                is_finance = any(k in name for k in ["FINANCE", "FINCORP", "FIN"])
                has_bond_ind = any(k in name for k in ["SR-", "SR ", "%"])
                has_coupon_pattern = bool(re.search(r"\b\d{1,2}\.\d{1,2}\b", name))

                # Old month match vs new month match
                matched_old_month = any(m in name for m in months)
                matched_new_month = bool(
                    re.search(
                        r"(\b|\d)(JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)"
                        r"(\b|\d)",
                        name,
                    )
                )
                has_year = bool(re.search(r"20\d{2}", name))

                # Legitimate bond if matches any indicator
                is_legit_bond = (
                    is_gov
                    or is_corp_kw
                    or has_fv
                    or has_complex_date
                    or has_series
                    or is_tax_free
                    or (
                        is_finance
                        and (has_bond_ind or has_coupon_pattern or has_complex_date)
                    )
                    or has_year
                    or matched_new_month
                )

                # False positive: matched month in the past but doesn't now
                is_false_positive = (
                    not is_legit_bond and matched_old_month and not matched_new_month
                )

                if is_false_positive:
                    if self.debug:
                        print(
                            f"[DEBUG] Correcting misclassified asset: "
                            f"{asset.ticker_symbol} ({asset.name}) "
                            f"from BOND to STOCK."
                        )
                    asset.asset_type = "STOCK"

                    # Delete linked bond record if it exists
                    associated_bond = asset.bond
                    if associated_bond:
                        self.db.delete(associated_bond)

                    corrected_count += 1

            if corrected_count > 0:
                self.db.commit()
                if self.debug:
                    print(f"[DEBUG] Corrected {corrected_count} misclassified assets.")
        except Exception as e:
            self.db.rollback()
            if self.debug:
                print(f"[DEBUG] Error correcting misclassified assets: {e}")

    def _parse_date(self, value: Any) -> Optional[date]:
        """Parses a date from various formats."""
        if pd.isna(value) or value == "":
            return None
        try:
            if isinstance(value, (datetime, date)):
                return value if isinstance(value, date) else value.date()
            # Try parsing string
            return pd.to_datetime(value, dayfirst=True).date()
        except Exception:
            return None

    def _parse_decimal(self, value: Any) -> Optional[Decimal]:
        """Parses a decimal value."""
        if pd.isna(value) or value == "":
            return None
        try:
            # Handle percentage strings if present (e.g. "8.5%")
            if isinstance(value, str):
                value = value.replace("%", "").replace(",", "").strip()
            return Decimal(str(value))
        except Exception:
            return None

    def _parse_frequency(self, value: Any) -> Optional[PaymentFrequency]:
        """Parses payment frequency string to Enum."""
        if pd.isna(value) or not value:
            return None
        v = str(value).upper().strip()

        # Check for None/NA explicit values first
        if v in ["NA", "N.A.", "IRREGULAR OCCURRENCE", "AT ANY TIME"]:
            return None

        # On Maturity / Cumulative
        if "MATURITY" in v or "CUMULATIVE" in v:
            return PaymentFrequency.ON_MATURITY

        # Semi-Annual (Twice a year)
        if "HALF" in v or "SEMI" in v or "TWICE" in v:
            return PaymentFrequency.SEMI_ANNUALLY

        # Quarterly (Four times a year)
        if "QUARTER" in v or "FOUR TIMES" in v:
            return PaymentFrequency.QUARTERLY

        # Monthly (Twelve times a year)
        if "MONTH" in v or "TWELVE TIMES" in v:
            return PaymentFrequency.MONTHLY

        # Annual (Once a year) - Check this last as it's the most common fallback
        # e.g. "ANNUALLY ON..."
        if "YEAR" in v or "ANNUAL" in v or "ONCE" in v:
            return PaymentFrequency.ANNUALLY

        return None

    def _create_asset(self, data: dict) -> Optional[models.Asset]:
        """Creates an asset and optionally a bond record.

        Returns the created Asset object, or None if skipped/failed.
        """
        # Duplicate checks
        isin = data.get("isin")
        ticker = data.get("ticker_symbol")
        name = data.get("name")
        asset_type = data.get("asset_type")

        if isin and isin in self.existing_isins:
            return None
        if ticker and ticker in self.existing_tickers:
            return None

        composite_key = (name, asset_type, "INR")
        if composite_key in self.existing_composite_keys:
            return None

        try:
            asset_in = schemas.AssetCreate(
                name=name,
                ticker_symbol=ticker,
                isin=isin,
                asset_type=asset_type,
                currency="INR",
                exchange=data.get("exchange", "N/A"),
            )
            asset = crud.asset.create(db=self.db, obj_in=asset_in)

            if asset_type == "BOND" and data.get("bond_type"):
                bond_in = BondCreate(
                    asset_id=asset.id,
                    bond_type=data["bond_type"],
                    maturity_date=(data.get("maturity_date") or date(1970, 1, 1)),
                    isin=isin,
                    face_value=data.get("face_value"),
                    coupon_rate=data.get("coupon_rate"),
                    payment_frequency=(data.get("payment_frequency")),
                )
                crud.bond.create(db=self.db, obj_in=bond_in)

            # Update caches
            if isin:
                self.existing_isins.add(isin)
            self.existing_tickers.add(ticker)
            self.existing_composite_keys.add(composite_key)
            self.created_count += 1
            self._pending_commits += 1

            # Commit periodically for live progress
            if self._pending_commits >= self.COMMIT_BATCH_SIZE:
                self.db.commit()
                self._pending_commits = 0
                if self.debug:
                    print(f"[DEBUG] Committed batch, total: {self.created_count}")

            return asset
        except IntegrityError:
            self.db.rollback()
            self.skipped_count += 1
            return None
        except Exception as e:
            if self.debug:
                print(f"[ERROR] Failed to create asset {name}: {e}")
            self.skipped_count += 1
            return None

    def _create_alias(
        self,
        alias_symbol: str,
        source: str,
        asset_id,
    ) -> bool:
        """Create an alias if it doesn't already exist.

        Returns True if a new alias was created.
        """
        existing = crud.asset_alias.get_by_alias(
            self.db,
            alias_symbol=alias_symbol,
            source=source,
        )
        if existing:
            return False
        try:
            alias_in = schemas.AssetAliasCreate(
                alias_symbol=alias_symbol,
                source=source,
                asset_id=asset_id,
            )
            crud.asset_alias.create(db=self.db, obj_in=alias_in)
            self.alias_count += 1
            return True
        except IntegrityError:
            self.db.rollback()
            return False

    def flush_pending(self):
        """Commit any pending assets that haven't been committed yet."""
        if self._pending_commits > 0:
            self.db.commit()
            self._pending_commits = 0
            if self.debug:
                print(f"[DEBUG] Flushed pending, total: {self.created_count}")

    # --- Phase 1: Master Debt Lists ---
    def process_nsdl_file(self, filepath: str):
        """Phase 1 Source 1: NSDL Debt Instruments (TSV/XLS)."""
        print(f"Processing NSDL file: {filepath}")
        try:
            # Try reading as CSV with tab separator (as discovered)
            df = pd.read_csv(filepath, sep="\t", on_bad_lines="skip", encoding="latin1")
        except Exception:
            try:
                df = pd.read_excel(filepath)
            except Exception as e:
                print(f"Failed to read NSDL file: {e}")
                return

        for _, row in df.iterrows():
            isin = str(row.get("ISIN", "")).strip()
            if not isin or pd.isna(isin):
                continue

            # Use ISIN as ticker if no other identifier, but usually ISIN
            # is the key here. We map NSDL -> BOND definitively.
            name = str(row.get("NAME_OF_THE_INSTRUMENT", "")).strip()
            if not name:
                name = f"Bond {isin}"

            maturity_date = self._parse_date(row.get("REDEMPTION"))
            face_value = self._parse_decimal(row.get("FACE_VALUE"))
            coupon_rate = self._parse_decimal(row.get("COUPON_RATE"))
            payment_freq = self._parse_frequency(
                row.get("FREQUENCY_OF_THE_INTEREST_PAYMENT")
            )

            data = {
                "isin": isin,
                "ticker_symbol": isin,  # Fallback ticker
                "name": name,
                "asset_type": "BOND",
                "bond_type": BondType.CORPORATE,  # Default, could be refined
                "maturity_date": maturity_date,
                "face_value": face_value,
                "coupon_rate": coupon_rate,
                "payment_frequency": payment_freq,
                "exchange": "N/A",  # OTC / NSDL
            }
            self._create_asset(data)

    def process_bse_public_debt(self, filepath: str):
        """Phase 1 Source 2: BSE Public Bond (XLSX inside Zip)."""
        print(f"Processing BSE Public Debt: {filepath}")
        try:
            with zipfile.ZipFile(filepath) as z:
                for filename in z.namelist():
                    if filename.endswith(".xlsx"):
                        with z.open(filename) as f:
                            df = pd.read_excel(f, engine="openpyxl")
                            self._process_bse_public_debt_df(df)
        except Exception as e:
            print(f"Error processing BSE Public Debt zip: {e}")

    def _process_bse_public_debt_df(self, df: pd.DataFrame):
        for _, row in df.iterrows():
            isin = str(row.get("ISIN", "")).strip()
            ticker = str(row.get("Scrip_ Code", "")).strip()
            name = str(row.get("Scrip_Long_Name", "")).strip()

            if not isin or not ticker:
                continue

            maturity_date = self._parse_date(row.get("Conversion_Date"))
            face_value = self._parse_decimal(row.get("Scrip_Face_Value"))
            coupon_rate = self._parse_decimal(row.get("Interest_Rate"))

            data = {
                "isin": isin,
                "ticker_symbol": ticker,
                "name": name,
                "asset_type": "BOND",
                "bond_type": BondType.CORPORATE,  # Mostly corporate public issues
                "maturity_date": maturity_date,
                "face_value": face_value,
                "coupon_rate": coupon_rate,
                "exchange": "BSE",
            }
            self._create_asset(data)

    # --- Phase 2: Exchange Bhavcopy ---
    def process_bse_equity_bhavcopy(self, filepath: str):
        """Phase 2 Source 3: BSE Equity Bhavcopy (CSV)."""
        print(f"Processing BSE Equity Bhavcopy: {filepath}")
        try:
            df = pd.read_csv(filepath)
            for _, row in df.iterrows():
                self._process_bse_equity_row(row)
        except Exception as e:
            print(f"Error reading BSE Equity CSV: {e}")

    def _process_bse_equity_row(self, row: pd.Series):
        isin = str(row.get("ISIN", "")).strip()
        ticker = str(row.get("TckrSymb", "")).strip()
        series = str(row.get("SctySrs", "")).strip().upper()
        name = str(row.get("FinInstrmNm", "")).strip()

        if not isin or not ticker:
            return

        # Classification based on Series (SctySrs)
        asset_type = None
        bond_type = None

        if series in ["A", "B", "T", "X", "XT", "Z", "P"]:  # Standard Equity Series
            asset_type = "STOCK"
        elif series == "E":
            asset_type = "ETF"  # Or STOCK with specific flag
        elif series == "G":
            asset_type = "BOND"
            bond_type = BondType.GOVERNMENT
        elif series == "F":
            asset_type = "BOND"
            bond_type = BondType.CORPORATE
        else:
            # Unknown series, maybe skip or log?
            # For now, default to STOCK if looks like equity,
            # but better to skip if unsure.
            if series in ["M", "MT"]:  # SME
                asset_type = "STOCK"
            else:
                self.skipped_series_counts[series] += 1
                return

        data = {
            "isin": isin,
            "ticker_symbol": ticker,
            "name": name,
            "asset_type": asset_type,
            "bond_type": bond_type,
            "exchange": "BSE",
        }
        self._create_asset(data)

    def process_nse_equity_bhavcopy(self, filepath: str):
        """Phase 2 Source 4: NSE Equity Bhavcopy (CSV inside Zip)."""
        print(f"Processing NSE Equity Bhavcopy: {filepath}")
        try:
            with zipfile.ZipFile(filepath) as z:
                for filename in z.namelist():
                    if filename.endswith(".csv"):
                        with z.open(filename) as f:
                            df = pd.read_csv(f)
                            self._process_nse_equity_df(df)
        except Exception as e:
            print(f"Error processing NSE Equity Zip: {e}")

    def _process_nse_equity_df(self, df: pd.DataFrame):
        for _, row in df.iterrows():
            isin = str(row.get("ISIN", "")).strip()
            ticker = str(row.get("SYMBOL", "")).strip()
            series = str(row.get("SERIES", "")).strip().upper()
            # NSE Bhavcopy usually doesn't have full name, use Ticker as fallback
            name = ticker

            if not isin or not ticker:
                continue

            asset_type = "STOCK"
            bond_type = None

            # NSE Classification Logic
            if series in ["EQ", "BE", "SM", "ST"]:
                asset_type = "STOCK"
            elif series == "GB":
                asset_type = "BOND"
                bond_type = BondType.SGB
            elif series in ["GS", "SG", "CG"]:
                asset_type = "BOND"
                bond_type = BondType.GOVERNMENT
            elif series.startswith(("N", "Y", "Z")):
                # Corporate bonds often start with N, Y, Z on NSE
                asset_type = "BOND"
                bond_type = BondType.CORPORATE

            data = {
                "isin": isin,
                "ticker_symbol": ticker,
                "name": name,
                "asset_type": asset_type,
                "bond_type": bond_type,
                "exchange": "NSE",
            }
            self._create_asset(data)

    # --- Phase 3: Specialized Debt ---
    def process_nse_daily_debt(self, filepath: str):
        """Phase 3 Source 5: NSE Daily Debt (XLSX)."""
        print(f"Processing NSE Daily Debt: {filepath}")
        try:
            df = pd.read_excel(filepath, engine="openpyxl")
            for _, row in df.iterrows():
                self._process_nse_debt_row(row)
        except Exception as e:
            print(f"Error reading NSE Daily Debt: {e}")

    def _process_nse_debt_row(self, row: pd.Series):
        isin = str(row.get("ISIN_CODE", "")).strip()
        if not isin:
            return

        name = str(row.get("ISSUE_DESC", "")).strip()
        issue_type = str(row.get("ISSUE_TYPE", "")).strip().upper()

        bond_type = BondType.CORPORATE
        if issue_type in ["GS", "SB", "SDL"]:
            bond_type = BondType.GOVERNMENT
        elif issue_type == "TBILLS":
            bond_type = BondType.TBILL

        maturity_date = self._parse_date(row.get("MAT_DT"))
        coupon_rate = self._parse_decimal(row.get("COUPON_RATE"))

        # Ticker often missing in this file, use ISIN
        ticker = isin

        data = {
            "isin": isin,
            "ticker_symbol": ticker,
            "name": name,
            "asset_type": "BOND",
            "bond_type": bond_type,
            "maturity_date": maturity_date,
            "coupon_rate": coupon_rate,
            "exchange": "NSE",
        }
        self._create_asset(data)

    def process_bse_debt_bhavcopy(self, filepath: str):
        """Phase 3 Source 6: BSE Debt Bhavcopy (Zip)."""
        print(f"Processing BSE Debt Bhavcopy: {filepath}")
        try:
            with zipfile.ZipFile(filepath) as z:
                for filename in z.namelist():
                    if filename.lower().endswith(".csv"):
                        with z.open(filename) as f:
                            # Use python engine and sep=None to auto-detect
                            # delimiter, as it can be comma or pipe.
                            df = pd.read_csv(f, sep=None, engine="python")
                            self._process_bse_debt_csv(filename, df)
        except Exception as e:
            print(f"Error processing BSE Debt Zip: {e}")

    def _process_bse_debt_csv(self, filename: str, df: pd.DataFrame):
        # fgroup, icdm -> Corporate. wdm -> Govt usually
        is_gov = "wdm" in filename.lower()

        for _, row in df.iterrows():
            # Column names vary slightly
            isin = row.get("ISIN No.") or row.get("ISIN")
            if not isin or pd.isna(isin):
                continue
            isin = str(isin).strip()

            ticker = (
                row.get("Security Code")
                or row.get("Security_cd")
                or row.get("Scrip Code")
            )
            ticker = str(ticker).strip() if ticker else isin

            name = (
                row.get("sc_name")
                or row.get("Issuer Name")
                or row.get("Security Description")
            )
            name = str(name).strip() if name else f"Bond {isin}"

            maturity_date = self._parse_date(
                row.get("Maturity Date") or row.get("MaturityDate")
            )
            coupon_rate = self._parse_decimal(
                row.get("COUP0N (%)")
                or row.get("Coupon (%)")
                or row.get("Coupon Rate (%)")
            )
            face_value = self._parse_decimal(
                row.get("Face Value") or row.get("FACE VALUE")
            )

            data = {
                "isin": isin,
                "ticker_symbol": ticker,
                "name": name,
                "asset_type": "BOND",
                "bond_type": BondType.GOVERNMENT if is_gov else BondType.CORPORATE,
                "maturity_date": maturity_date,
                "face_value": face_value,
                "coupon_rate": coupon_rate,
                "exchange": "BSE",
            }
            self._create_asset(data)

    # --- Phase 4: Indices ---
    def process_bse_index(self, filepath: str):
        """Phase 4 Source 7: BSE Index (CSV)."""
        print(f"Processing BSE Index: {filepath}")
        try:
            df = pd.read_csv(filepath)
            for _, row in df.iterrows():
                ticker = str(row.get("IndexID", "")).strip()
                name = str(row.get("IndexName", "")).strip()

                if not ticker:
                    continue

                data = {
                    "isin": None,  # Indices usually don't have ISINs in this file
                    "ticker_symbol": ticker,
                    "name": name,
                    "asset_type": "INDEX",
                    "exchange": "BSE",
                }
                self._create_asset(data)
        except Exception as e:
            print(f"Error reading BSE Index: {e}")

    # --- Phase 5: Fallback (ICICI) with Heuristics ---
    def process_icici_fallback(self, filepath: str):
        """Phase 5: ICICI Master (Zip/Txt) with Heuristics."""
        print(f"Processing Fallback (ICICI): {filepath}")
        try:
            with zipfile.ZipFile(filepath) as z:
                # Find the txt file
                txt_files = [
                    f for f in z.namelist() if f.endswith(".txt") or f.endswith(".csv")
                ]

                # Prioritize NSEScripMaster.txt to build the ISIN -> Series
                # mapping first. Only process standard scrip master files,
                # skipping derivatives/F&O.
                target_files = ["NSEScripMaster.txt", "BSEScripMaster.txt"]
                txt_files = [f for f in target_files if f in txt_files]

                for filename in txt_files:
                    exchange = "NSE" if "NSE" in filename else "BSE"
                    with z.open(filename) as f:
                        # Assuming CSV/Txt format. ICICI usually comma or pipe?
                        # Code in cli.py used csv.DictReader, implying comma.
                        # But user might have different format now?
                        # Let's assume standard CSV for now or check extension.
                        df = pd.read_csv(f, on_bad_lines="skip")
                        # NSEScripMaster uses ", " (comma-space)
                        # delimiters, causing leading spaces in
                        # column names. Strip them.
                        df.columns = df.columns.str.strip().str.replace('"', "")
                        # Strip whitespace and double quotes from string values
                        str_cols = df.select_dtypes(include="object").columns
                        df[str_cols] = df[str_cols].apply(
                            lambda s: s.str.strip().str.replace('"', "")
                        )

                        # If processing NSE master, build the ISIN -> Series map first
                        if (
                            filename == "NSEScripMaster.txt"
                            and "ISINCode" in df.columns
                            and "Series" in df.columns
                        ):
                            clean_df = df.dropna(subset=["ISINCode", "Series"])
                            self.nse_series_map.update(
                                zip(
                                    clean_df["ISINCode"].astype(str).str.strip(),
                                    clean_df["Series"]
                                    .astype(str)
                                    .str.strip()
                                    .str.upper(),
                                )
                            )

                        for _, row in df.iterrows():
                            self._process_fallback_row(row, exchange)
        except Exception as e:
            print(f"Error processing Fallback Zip: {e}")

    def _process_fallback_row(self, row: pd.Series, exchange: Optional[str] = None):
        # NSE: ExchangeCode, CompanyName, ISINCode, Series
        # BSE: ScripID, ScripName, ISINCode, Series

        nse_code = row.get("ExchangeCode")
        bse_code = row.get("ScripID")
        short_name = row.get("ShortName")
        name = row.get("CompanyName") or row.get("ScripName")
        isin = row.get("ISINCode")
        series = row.get("Series", "")

        ticker = None
        if not exchange:
            # Fallback to auto-detection (for tests and backwards compatibility)
            if nse_code and not pd.isna(nse_code):
                ticker = str(nse_code).strip()
                exchange = "NSE"
            elif bse_code and not pd.isna(bse_code):
                ticker = str(bse_code).strip()
                exchange = "BSE"
        else:
            if exchange == "NSE":
                ticker = row.get("ExchangeCode") or row.get("Symbol")
            else:
                ticker = row.get("ScripID") or row.get("ExchangeCode")

        if not ticker or pd.isna(ticker):
            return

        ticker = str(ticker).strip()
        name = str(name).strip() if name and not pd.isna(name) else ""
        isin = str(isin).strip() if isin and not pd.isna(isin) else None
        series = str(series).strip().upper() if series and not pd.isna(series) else ""

        # Apply Classification Logic using NSEScripMaster mapping lookup
        lookup_series = series
        if isin and isin in self.nse_series_map:
            lookup_series = self.nse_series_map[isin]

        asset_type = None
        bond_type = None

        if lookup_series in ["EQ", "BE", "SM", "ST"]:
            asset_type = "STOCK"
            bond_type = None
        elif series == "C":
            asset_type = "STOCK"
            bond_type = None
        elif lookup_series == "GB":
            asset_type = "BOND"
            bond_type = BondType.SGB
        elif lookup_series == "GS":
            asset_type = "BOND"
            bond_type = BondType.GOVERNMENT
        elif lookup_series.startswith(("N", "Y", "Z")):
            asset_type = "BOND"
            bond_type = BondType.CORPORATE
        else:
            # Apply Heuristic Classification
            asset_type, bond_type = self._classify_asset_heuristic(
                ticker, name, lookup_series
            )

        if not asset_type:
            asset_type = "STOCK"

        data = {
            "isin": isin,
            "ticker_symbol": ticker,
            "name": name,
            "asset_type": asset_type,
            "bond_type": bond_type,
            "exchange": exchange,
        }
        asset = self._create_asset(data)

        # Auto-create ICICI ShortName alias (#216)
        # If asset was already created by an earlier phase,
        # look it up so we can still create the alias.
        if not asset:
            if isin and isin in self.existing_isins:
                asset = (
                    self.db.query(models.Asset)
                    .filter(models.Asset.isin == isin)
                    .first()
                )
            if not asset and ticker in self.existing_tickers:
                asset = crud.asset.get_by_ticker(self.db, ticker_symbol=ticker)

        if asset and short_name and not pd.isna(short_name):
            sn = str(short_name).strip()
            if sn and sn.upper() != ticker.upper():
                self._create_alias(
                    alias_symbol=sn,
                    source="ICICI Direct Tradebook",
                    asset_id=asset.id,
                )

    def _classify_asset_heuristic(
        self, ticker: str, name: str, series: str
    ) -> Tuple[Optional[str], Optional[BondType]]:
        """
        Refactored Heuristic Logic (FR 3.2).
        Returns (asset_type, bond_type).
        """
        name = name.upper()
        ticker = ticker.upper()

        # 1. Government / Sovereign Bonds
        # GSEC, SDL, GOI, TREASURY BILL
        if any(
            k in name
            for k in ["GSEC", "GOI", "SDL", "STRIP", "T-BILL", "TBILL", "TREASURY BILL"]
        ):
            return "BOND", BondType.GOVERNMENT
        if "SGB" in ticker or "SOVEREIGN GOLD" in name or series == "GB":
            return "BOND", BondType.SGB

        # 2. Corporate Bond Keywords (Strong)
        corp_keywords = [
            "NCD",
            "DEBENTURE",
            "PERP",
            "ZEROCOUP",
            "SUB DEBT",
            "TIER I",
            "TIER II",
            "UPPER TIER",
            "INFRA BOND",
        ]
        if any(k in name for k in corp_keywords):
            return "BOND", BondType.CORPORATE

        # 3. Bond Structural Indicators
        # Face Value: FV1LAC, FV 100, FV10L
        if re.search(r"\bFV\s*\d+\s*(L|LAC|CR|K|00)\b", name):
            return "BOND", BondType.CORPORATE

        # Maturity Date Pattern (e.g. 18JL25, 16FB15)
        if re.search(r"\d{2}[A-Z]{2,3}\d{2}", name):
            return "BOND", BondType.CORPORATE

        # Series/Option: SR-1, OP I, OPT-II
        # Avoid matching 'PROP' or 'TOP' by ensuring start of word or after space/hyphen
        if re.search(r"\b(SR|SERIES|OP|OPT)\s*[-]?\s*[IVX\d]+\b", name):
            return "BOND", BondType.CORPORATE

        # Tax Free Bonds
        if "TAX FREE" in name:
            return "BOND", BondType.CORPORATE

        # NSE Bond Series
        if series.startswith(("N", "Y", "Z")):
            return "BOND", BondType.CORPORATE

        # 4. Stock Indicators (If not identified as Bond yet)
        stock_keywords = ["LIMITED RE", "RIGHTS ENT", "OFS", "WARRANTS", " PP"]
        if any(k in name for k in stock_keywords) or name.endswith(" PP"):
            return "STOCK", None

        # 5. Contextual Heuristics (Finance/Dates/Coupons)
        # Rule A: Finance Bonds
        finance_keywords = ["FINANCE", "FINCORP", "FIN"]
        bond_indicators = ["SR-", "SR ", "%"]
        # Enhanced Rule A: Check for coupon pattern (e.g. 9.75)
        # and date pattern (e.g. 28AG20)
        has_coupon_pattern = bool(re.search(r"\b\d{1,2}\.\d{1,2}\b", name))
        # DDMMMYY
        has_complex_date = bool(re.search(r"\d{2}[A-Z]{2,3}\d{2}", name))

        is_finance = any(k in name for k in finance_keywords)
        has_bond_ind = any(k in name for k in bond_indicators)

        if is_finance and (has_bond_ind or has_coupon_pattern or has_complex_date):
            return "BOND", BondType.CORPORATE

        # Rule B: General Corporate Bonds
        # Use regex to only match months as standalone words or adjacent to
        # digits (e.g. 25JAN26 or JAN 26) to prevent matching substrings
        # inside words like INDRAPRASHTHA, AMARA, KUMAR.
        has_month = bool(
            re.search(
                r"(\b|\d)(JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)(\b|\d)", name
            )
        )
        has_year = bool(re.search(r"20\d{2}", name))  # 20xx

        stock_exclusions = [
            "INDUSTRIES",
            "MANUFACTURING",
            "TECHNOLOGIES",
            "SYSTEMS",
            "PROJECTS",
        ]
        is_stock_excl = any(k in name for k in stock_exclusions)

        if (has_month or has_year) and not is_stock_excl:
            return "BOND", BondType.CORPORATE

        # Pass 6: Default (Handled by caller or return None)
        return None, None

    def process_upstox_metadata(self) -> dict:
        """
        Phase 6: Upstox Metadata Integration & Cross-Verification.
        - Downloads/loads Upstox instrument master (NSE.json.gz).
        - Seeds new active equities and ETFs into assets DB.
        - Cross-verifies existing assets missing ISINs or full company names.
        """
        print("Processing Upstox Metadata Seeding & Cross-Verification...")
        stats = {"created": 0, "verified": 0, "updated": 0}
        try:
            from app.cache.factory import get_cache_client
            from app.services.upstox_metadata_service import UpstoxMetadataService

            metadata_service = UpstoxMetadataService(cache_client=get_cache_client())
            metadata_service.load_metadata_if_needed()

            # Access loaded instrument maps
            symbol_to_isin = metadata_service._symbol_to_isin_map
            symbol_to_key = metadata_service._symbol_to_key_map

            # 1. Seed new equities from Upstox metadata
            for symbol, isin in symbol_to_isin.items():
                is_new_isin = isin not in self.existing_isins
                is_new_ticker = symbol not in self.existing_tickers
                if is_new_isin and is_new_ticker:
                    is_etf = "ETF" in symbol or "BEES" in symbol
                    asset_type = "ETF" if is_etf else "STOCK"
                    data = {
                        "isin": isin,
                        "ticker_symbol": symbol,
                        "name": symbol,
                        "asset_type": asset_type,
                        "exchange": "NSE",
                    }
                    if self._create_asset(data):
                        stats["created"] += 1

            # 2. Cross-Verify existing assets in DB
            db_assets = (
                self.db.query(models.Asset)
                .filter(models.Asset.exchange.in_(["NSE", "N/A"]))
                .all()
            )

            for asset in db_assets:
                ticker = (asset.ticker_symbol or "").upper().replace(".NS", "")
                if not asset.isin and ticker in symbol_to_isin:
                    candidate_isin = symbol_to_isin[ticker]
                    # Check if candidate_isin is already assigned to another asset
                    if candidate_isin not in self.existing_isins:
                        asset.isin = candidate_isin
                        asset.exchange = "NSE"
                        self.existing_isins.add(candidate_isin)
                        stats["updated"] += 1
                elif asset.isin and ticker in symbol_to_key:
                    stats["verified"] += 1

            self.flush_pending()
            try:
                self.db.commit()
            except Exception as e:
                self.db.rollback()
                logger.error(f"Error committing Upstox metadata updates: {e}")

            print(
                f"Upstox Metadata Completed: Created={stats['created']}, "
                f"Verified={stats['verified']}, Updated={stats['updated']}"
            )
        except Exception as e:
            self.db.rollback()
            logger.error(f"Error in process_upstox_metadata: {e}")

        return stats

    # --- Phase 6: Diversification Enrichment (FR6.4) ---
    def process_amfi_mutual_funds(self) -> dict:
        """Seed all Indian Mutual Fund schemes from AMFI NAVAll.txt into the local assets table."""
        from app.cache.factory import get_cache_client
        from app.services.providers.amfi_provider import AmfiIndiaProvider

        stats = {"created": 0, "skipped": 0}
        try:
            print("Processing AMFI Mutual Funds (NAVAll.txt)...")
            amfi = AmfiIndiaProvider(cache_client=get_cache_client())
            nav_data = amfi.get_all_nav_data()
            if not nav_data:
                print("AMFI NAVAll.txt returned no data; skipping MF seeding.")
                return stats

            existing_tickers = {
                row[0].upper()
                for row in self.db.query(models.Asset.ticker_symbol).all()
                if row[0]
            }
            existing_isins = {
                row[0].upper()
                for row in self.db.query(models.Asset.isin).filter(models.Asset.isin.isnot(None)).all()
                if row[0]
            }
            existing_mf_names = {
                row[0].upper()
                for row in self.db.query(models.Asset.name)
                .filter(
                    models.Asset.asset_type.in_(["Mutual Fund", "MUTUAL_FUND", "MUTUAL FUND"]),
                    models.Asset.currency == "INR",
                )
                .all()
                if row[0]
            }

            to_insert = []
            for scheme_code, fund_data in nav_data.items():
                code = str(scheme_code).strip().upper()
                name = str(fund_data.get("scheme_name") or "").strip()
                if not code or not name or code in existing_tickers:
                    stats["skipped"] += 1
                    continue
                if name.upper() in existing_mf_names:
                    stats["skipped"] += 1
                    continue

                raw_isin = (fund_data.get("isin") or "").strip().upper()
                isin_val = raw_isin if (raw_isin and raw_isin not in existing_isins) else None

                to_insert.append(
                    models.Asset(
                        ticker_symbol=code,
                        name=name,
                        asset_type="Mutual Fund",
                        exchange="AMFI",
                        currency="INR",
                        isin=isin_val,
                        sector=fund_data.get("mf_category") or "Mutual Fund",
                        industry=fund_data.get("mf_sub_category"),
                        country="India",
                    )
                )
                existing_tickers.add(code)
                existing_mf_names.add(name.upper())
                if isin_val:
                    existing_isins.add(isin_val)

            if to_insert:
                self.db.bulk_save_objects(to_insert)
                self.db.commit()
                stats["created"] = len(to_insert)
                self.created_count += len(to_insert)

            print(
                f"AMFI Mutual Funds Completed: Created={stats['created']}, "
                f"Skipped={stats['skipped']}"
            )
        except Exception as e:
            self.db.rollback()
            logger.error(f"Error in process_amfi_mutual_funds: {e}")
        return stats

    def enrich_assets(self, max_assets: int = 50) -> dict:
        """
        Enriches assets with sector/industry/country/market_cap data.
        Called as part of seed-assets to populate diversification metadata.

        - Equities (STOCK, ETF): Fetches from yfinance
        - Mutual Funds: Uses mf_category from AMFI NAVALL.txt
        - Fixed Income (BOND, FD, RD, PPF): Sets sector = "Fixed Income"

        Args:
            max_assets: Maximum number of assets to enrich per run (rate limiting)

        Returns:
            Dict with enrichment statistics
        """
        import yfinance as yf

        from app.cache.factory import get_cache_client
        from app.services.providers.amfi_provider import AmfiIndiaProvider

        stats = {"enriched": 0, "skipped": 0, "errors": 0}

        try:
            equities = (
                self.db.query(models.Asset)
                .filter(
                    models.Asset.sector.is_(None),
                    models.Asset.asset_type.in_(["STOCK", "ETF"]),
                )
                .limit(max_assets)
                .all()
            )
        except Exception as e:
            self.db.rollback()
            logger.warning(f"Session rollback triggered before enrich_assets: {e}")
            equities = (
                self.db.query(models.Asset)
                .filter(
                    models.Asset.sector.is_(None),
                    models.Asset.asset_type.in_(["STOCK", "ETF"]),
                )
                .limit(max_assets)
                .all()
            )

        mutual_funds = (
            self.db.query(models.Asset)
            .filter(
                models.Asset.sector.is_(None),
                models.Asset.asset_type.in_(
                    ["MUTUAL_FUND", "MUTUAL FUND", "Mutual Fund"]
                ),
            )
            .limit(max_assets)
            .all()
        )

        fixed_income = (
            self.db.query(models.Asset)
            .filter(
                models.Asset.sector.is_(None),
                models.Asset.asset_type.in_(
                    ["BOND", "FIXED_DEPOSIT", "RECURRING_DEPOSIT", "PPF"]
                ),
            )
            .limit(max_assets)
            .all()
        )

        total_to_enrich = len(equities) + len(mutual_funds) + len(fixed_income)
        if total_to_enrich == 0:
            print("No assets need enrichment.")
            return stats

        print(
            f"Enriching: {len(equities)} equities, "
            f"{len(mutual_funds)} MFs, {len(fixed_income)} fixed income..."
        )

        # Enrich Equities via yfinance (batch)
        if equities:
            print(f"Enriching {len(equities)} equities from yfinance...")
            ticker_map = {}
            for asset in equities:
                # Build yfinance ticker
                exchange = (asset.exchange or "").upper()
                if exchange == "NSE":
                    yf_ticker = f"{asset.ticker_symbol}.NS"
                elif exchange == "BSE":
                    yf_ticker = f"{asset.ticker_symbol}.BO"
                else:
                    yf_ticker = asset.ticker_symbol
                ticker_map[yf_ticker] = asset

            try:
                import concurrent.futures

                yf_tickers_str = " ".join(ticker_map.keys())
                yf_data = yf.Tickers(yf_tickers_str)

                # Helper for concurrent execution
                def fetch_info(symbol, ticker_obj):
                    try:
                        return symbol, ticker_obj.info, None
                    except Exception as e:
                        return symbol, None, e

                with concurrent.futures.ThreadPoolExecutor(
                    max_workers=min(10, len(equities))
                ) as executor:
                    futures = {
                        executor.submit(fetch_info, s, t): s
                        for s, t in yf_data.tickers.items()
                    }

                    for future in concurrent.futures.as_completed(futures):
                        yf_symbol, info, error = future.result()
                        asset = ticker_map.get(yf_symbol)

                        if not asset:
                            continue

                        if error:
                            if self.debug:
                                print(f"  Error for {yf_symbol}: {error}")
                            stats["errors"] += 1
                            continue

                        if info:
                            asset.sector = info.get("sector")
                            asset.industry = info.get("industry")
                            asset.country = info.get("country")
                            asset.market_cap = info.get("marketCap")
                            stats["enriched"] += 1
                            if self.debug:
                                print(f"  {asset.ticker_symbol}: sector={asset.sector}")

            except Exception as e:
                print(f"Error fetching yfinance batch: {e}")
                stats["errors"] += len(equities)

        # Enrich Mutual Funds via AMFI
        if mutual_funds:
            print(f"Enriching {len(mutual_funds)} mutual funds from AMFI...")
            amfi = AmfiIndiaProvider(cache_client=get_cache_client())
            nav_data = amfi.get_all_nav_data()

            for asset in mutual_funds:
                scheme_code = asset.ticker_symbol
                fund_data = nav_data.get(scheme_code, {})
                mf_category = fund_data.get("mf_category")
                mf_sub_category = fund_data.get("mf_sub_category")

                if mf_category:
                    asset.sector = mf_category
                    asset.industry = mf_sub_category
                    asset.country = "India"
                    stats["enriched"] += 1
                else:
                    asset.sector = "Mutual Fund"
                    stats["skipped"] += 1

        # Enrich Fixed Income (hardcoded)
        if fixed_income:
            print(f"Setting {len(fixed_income)} fixed income assets...")
            for asset in fixed_income:
                asset.sector = "Fixed Income"
                asset.industry = asset.asset_type  # e.g., "BOND", "PPF"
                asset.country = "India"
                stats["enriched"] += 1

        self.db.flush()
        print(
            f"Enrichment complete: {stats['enriched']} enriched, "
            f"{stats['skipped']} skipped, {stats['errors']} errors"
        )
        return stats
