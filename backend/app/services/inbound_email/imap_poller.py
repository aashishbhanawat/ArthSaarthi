import email
import imaplib
import json
import logging
import re
import uuid
from datetime import datetime, timedelta, timezone
from email.header import decode_header
from email.message import Message
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
from sqlalchemy.orm import Session

from app import crud, schemas
from app.core.config import settings
from app.core.security import decrypt_credential, encrypt_credential
from app.models.email_connection import EmailConnection, InboundEmailEvent
from app.models.portfolio import Portfolio
from app.schemas.email_connection import EmailConnectionTestResult, EmailSyncResult
from app.services.import_parsers import parser_factory
from app.services.inbound_email.alert_parser import (
    parse_bank_or_cc_statement_summary,
    parse_coin_allotment_email,
    parse_transaction_alert,
    sanitize_html_to_text,
)
from app.services.inbound_email.pdf_unlock import (
    PdfPasswordRequiredError,
    classify_statement_attachment,
    extract_pdf_text_in_memory,
)
from app.services.inbound_email.providers import (
    build_xoauth2_sasl,
    refresh_oauth_access_token,
)
from app.utils.filename import secure_filename
from app.utils.pydantic_compat import model_dump

logger = logging.getLogger(__name__)

_SECRET_LOG_RE = re.compile(
    r"(password|secret|token|authorization|bearer)\s*[:=]\s*\S+", re.IGNORECASE
)


def scrub_log_text(text: str) -> str:
    """Redact potential secrets from error strings before persisting or logging."""
    if not text:
        return ""
    return _SECRET_LOG_RE.sub(r"\1=***", str(text))[:500]


def _safe_decode_bytes(data: bytes, encoding: Optional[str]) -> str:
    """Decode MIME bytes safely, falling back to utf-8 when charset is unknown (e.g. unknown-8bit)."""
    if encoding and encoding.lower() not in ("unknown-8bit", "x-unknown"):
        try:
            return data.decode(encoding, errors="replace")
        except LookupError:
            pass
    return data.decode("utf-8", errors="replace")


def decode_mime_header_value(raw: Optional[str]) -> str:
    if not raw:
        return ""
    parts: List[str] = []
    for chunk, encoding in decode_header(raw):
        if isinstance(chunk, bytes):
            parts.append(_safe_decode_bytes(chunk, encoding))
        else:
            parts.append(str(chunk))
    return "".join(parts).strip()


def get_decrypted_pdf_passwords(conn: EmailConnection) -> List[str]:
    if not conn.encrypted_pdf_passwords:
        return []
    try:
        raw_json = decrypt_credential(conn.encrypted_pdf_passwords)
        items = json.loads(raw_json)
        return [str(p) for p in items if p]
    except Exception:
        return []


def encrypt_pdf_passwords(passwords: List[str]) -> Optional[str]:
    cleaned = [p.strip() for p in passwords if p and p.strip()]
    if not cleaned:
        return None
    return encrypt_credential(json.dumps(cleaned))


def _open_imap_client(conn: EmailConnection, db: Optional[Session] = None) -> imaplib.IMAP4:
    if conn.use_ssl:
        client: imaplib.IMAP4 = imaplib.IMAP4_SSL(conn.imap_host, conn.imap_port)
    else:
        client = imaplib.IMAP4(conn.imap_host, conn.imap_port)

    if conn.auth_type == "oauth2":
        if not conn.oauth_client_id or not conn.encrypted_oauth_refresh_token:
            raise ValueError("OAuth2 Client ID and Refresh Token are required.")
        refresh_token = decrypt_credential(conn.encrypted_oauth_refresh_token)
        client_secret = (
            decrypt_credential(conn.encrypted_oauth_client_secret)
            if conn.encrypted_oauth_client_secret
            else None
        )
        token_payload = refresh_oauth_access_token(
            provider=conn.provider,
            refresh_token=refresh_token,
            client_id=conn.oauth_client_id,
            client_secret=client_secret,
        )
        access_token = token_payload["access_token"]
        if token_payload.get("refresh_token"):
            conn.encrypted_oauth_refresh_token = encrypt_credential(
                token_payload["refresh_token"]
            )
        conn.oauth_token_expires_at = token_payload.get("expires_at")
        if db is not None:
            db.add(conn)
            db.commit()

        sasl = build_xoauth2_sasl(conn.email_address, access_token)
        client.authenticate("XOAUTH2", lambda _challenge: sasl)
    else:
        if not conn.encrypted_password:
            raise ValueError("IMAP password / App Password is required.")
        password = decrypt_credential(conn.encrypted_password)
        client.login(conn.email_address, password)

    return client


def test_email_connection(
    conn: EmailConnection, db: Optional[Session] = None
) -> EmailConnectionTestResult:
    client: Optional[imaplib.IMAP4] = None
    try:
        client = _open_imap_client(conn, db=db)
        status, data = client.select(conn.folder or "INBOX", readonly=True)
        if status != "OK":
            return EmailConnectionTestResult(
                ok=False, message=f"Could not select folder '{conn.folder}'."
            )
        msg_count = int(data[0]) if data and data[0] else 0
        return EmailConnectionTestResult(
            ok=True,
            message=f"Connected to {conn.imap_host} ({conn.folder or 'INBOX'}).",
            mailbox_messages=msg_count,
        )
    except Exception as exc:
        scrubbed = scrub_log_text(str(exc))
        logger.warning("IMAP connection test failed for %s: %s", conn.id, scrubbed)
        return EmailConnectionTestResult(ok=False, message=scrubbed)
    finally:
        if client is not None:
            try:
                client.logout()
            except Exception:
                pass


def _extract_body_and_attachments(
    msg: Message,
) -> Tuple[str, List[Tuple[str, bytes]]]:
    plain_parts: List[str] = []
    html_parts: List[str] = []
    attachments: List[Tuple[str, bytes]] = []

    if msg.is_multipart():
        for part in msg.walk():
            disposition = str(part.get("Content-Disposition") or "").lower()
            filename = decode_mime_header_value(part.get_filename())
            content_type = (part.get_content_type() or "").lower()
            payload = part.get_payload(decode=True)
            if payload is None:
                continue

            if filename or "attachment" in disposition:
                attachments.append((filename or "attachment.bin", payload))
            elif content_type == "text/plain":
                plain_parts.append(_safe_decode_bytes(payload, part.get_content_charset()))
            elif content_type == "text/html":
                html_parts.append(_safe_decode_bytes(payload, part.get_content_charset()))
    else:
        payload = msg.get_payload(decode=True)
        if payload:
            text = _safe_decode_bytes(payload, msg.get_content_charset())
            if (msg.get_content_type() or "").lower() == "text/html":
                html_parts.append(text)
            else:
                plain_parts.append(text)

    body_text = "\n".join(plain_parts).strip()
    if not body_text and html_parts:
        body_text = sanitize_html_to_text("\n".join(html_parts))
    return body_text, attachments


def _sender_matches_filter(sender: str, sender_filter: Optional[str]) -> bool:
    if not sender_filter or not sender_filter.strip():
        return True
    tokens = [t.strip().lower() for t in sender_filter.split(",") if t.strip()]
    if not tokens:
        return True
    sender_lower = (sender or "").lower()
    return any(tok in sender_lower for tok in tokens)


def _resolve_target_portfolio_id(
    db: Session, conn: EmailConnection
) -> Optional[uuid.UUID]:
    if conn.portfolio_id:
        return conn.portfolio_id
    first_portfolio = (
        db.query(Portfolio).filter(Portfolio.user_id == conn.user_id).first()
    )
    return first_portfolio.id if first_portfolio else None


def _stage_import_session(
    db: Session,
    conn: EmailConnection,
    filename: str,
    file_bytes: bytes,
    source_type: str,
    matched_password: Optional[str] = None,
) -> Optional[uuid.UUID]:
    portfolio_id = _resolve_target_portfolio_id(db, conn)
    if not portfolio_id:
        return None

    upload_dir = Path(settings.IMPORT_UPLOAD_DIR)
    upload_dir.mkdir(parents=True, exist_ok=True)
    safe_name = secure_filename(filename) or "statement.pdf"
    temp_path = upload_dir / f"{uuid.uuid4()}_{safe_name}"
    temp_path.write_bytes(file_bytes)

    import_session = crud.import_session.create_with_owner(
        db=db,
        obj_in=schemas.ImportSessionCreate(
            file_name=safe_name,
            file_path=str(temp_path),
            portfolio_id=portfolio_id,
            source=source_type,
            status="UPLOADED",
        ),
        owner_id=conn.user_id,
    )

    try:
        parser = parser_factory.get_parser(source_type)
        ext = temp_path.suffix.lower()
        if ext == ".pdf":
            parsed = parser.parse(str(temp_path), password=matched_password)
        elif ext in (".xls", ".xlsx"):
            if source_type == "KFintech XLS":
                parsed = parser.parse(str(temp_path))
            else:
                df = pd.read_excel(temp_path)
                parsed = parser.parse(df)
        else:
            df = pd.read_csv(temp_path)
            parsed = parser.parse(df)

        parsed_json_path = upload_dir / f"{import_session.id}.json"
        parsed_df = pd.DataFrame([model_dump(t) for t in parsed])
        parsed_df.to_json(parsed_json_path, orient="records", date_format="iso")
        crud.import_session.update(
            db=db,
            db_obj=import_session,
            obj_in=schemas.ImportSessionUpdate(
                status="PARSED", parsed_file_path=str(parsed_json_path)
            ),
        )
    except Exception as exc:
        logger.warning(
            "Staged email attachment %s could not auto-parse (%s): %s",
            safe_name,
            source_type,
            scrub_log_text(str(exc)),
        )

    return import_session.id


def sync_email_connection(
    db: Session, conn: EmailConnection, max_messages: int = 200
) -> EmailSyncResult:
    """Poll an EmailConnection incrementally by IMAP UID (or SINCE lookback_days on initial sync)."""
    result = EmailSyncResult(
        connection_id=conn.id, last_seen_uid=int(conn.last_seen_uid or 0)
    )
    client: Optional[imaplib.IMAP4] = None
    pdf_passwords = get_decrypted_pdf_passwords(conn)

    try:
        client = _open_imap_client(conn, db=db)
        sel_status, _ = client.select(conn.folder or "INBOX", readonly=True)
        if sel_status != "OK":
            raise RuntimeError(f"Failed to select folder '{conn.folder}'.")

        last_uid = int(conn.last_seen_uid or 0)
        if last_uid == 0:
            lookback = max(1, int(conn.lookback_days or 30))
            since_str = (
                datetime.now(timezone.utc) - timedelta(days=lookback)
            ).strftime("%d-%b-%Y")
            search_status, uid_data = client.uid("SEARCH", None, "SINCE", since_str)
        else:
            start_uid = last_uid + 1
            search_status, uid_data = client.uid("SEARCH", None, f"UID {start_uid}:*")

        if search_status != "OK" or not uid_data or not uid_data[0]:
            conn.last_synced_at = datetime.now(timezone.utc)
            conn.last_error = None
            db.add(conn)
            db.commit()
            return result

        uids = [int(u) for u in uid_data[0].split() if u.isdigit()]
        uids = [u for u in uids if u > last_uid]
        uids.sort()
        # Process oldest-first so weekly/monthly logins advance last_seen_uid without gaps
        if max_messages > 0 and len(uids) > max_messages:
            uids = uids[:max_messages]

        highest_uid = int(conn.last_seen_uid or 0)

        for uid in uids:
            result.fetched_count += 1
            fetch_status, msg_data = client.uid("FETCH", str(uid), "(RFC822)")
            if fetch_status != "OK" or not msg_data:
                continue

            raw_bytes: Optional[bytes] = None
            for item in msg_data:
                if isinstance(item, tuple) and len(item) >= 2 and isinstance(item[1], bytes):
                    raw_bytes = item[1]
                    break
            if not raw_bytes:
                continue

            msg = email.message_from_bytes(raw_bytes)
            msg_id = (
                decode_mime_header_value(msg.get("Message-ID"))
                or f"uid-{uid}-{conn.id}"
            )[:250]
            sender = decode_mime_header_value(msg.get("From"))[:250]
            subject = decode_mime_header_value(msg.get("Subject"))[:490]

            received_at: Optional[datetime] = None
            raw_date = msg.get("Date")
            if raw_date:
                try:
                    received_at = parsedate_to_datetime(raw_date)
                except Exception:
                    received_at = None

            existing = (
                db.query(InboundEmailEvent)
                .filter(
                    InboundEmailEvent.connection_id == conn.id,
                    InboundEmailEvent.message_id_header == msg_id,
                )
                .first()
            )
            if existing:
                highest_uid = max(highest_uid, uid)
                continue

            if not _sender_matches_filter(sender, conn.sender_filter):
                result.ignored_count += 1
                highest_uid = max(highest_uid, uid)
                continue

            body_text, attachments = _extract_body_and_attachments(msg)

            event_category = "IGNORED"
            event_status = "IGNORED"
            import_session_id: Optional[uuid.UUID] = None
            parsed_summary: Optional[Dict[str, Any]] = None
            error_message: Optional[str] = None

            # 1. Inspect attachments first (statements / contract notes / CAS)
            for filename, att_bytes in attachments:
                text_preview = ""
                matched_pwd: Optional[str] = None
                if filename.lower().endswith(".pdf"):
                    try:
                        text_preview, matched_pwd = extract_pdf_text_in_memory(
                            att_bytes, pdf_passwords
                        )
                    except PdfPasswordRequiredError:
                        cat, _ = classify_statement_attachment(filename, sender, subject)
                        event_category = cat if cat != "IGNORED" else "BANK_STATEMENT"
                        event_status = "NEEDS_PASSWORD"
                        error_message = (
                            f"Attachment '{filename}' is password-protected."
                        )
                        parsed_summary = {"filename": filename}
                        result.needs_password_count += 1
                        break
                    except Exception as exc:
                        event_category = "BANK_STATEMENT"
                        event_status = "FAILED"
                        error_message = scrub_log_text(str(exc))
                        result.failed_count += 1
                        break

                cat, source_type = classify_statement_attachment(
                    filename, sender, subject, text_preview
                )
                if cat != "IGNORED":
                    event_category = cat
                    if source_type:
                        import_session_id = _stage_import_session(
                            db, conn, filename, att_bytes, source_type, matched_pwd
                        )
                        event_status = "STAGED" if import_session_id else "PARSED"
                        result.staged_count += 1
                        parsed_summary = {
                            "filename": filename,
                            "source_type": source_type,
                            "preview_excerpt": text_preview[:240] if text_preview else None,
                        }
                    elif cat in ("BANK_STATEMENT", "CC_STATEMENT"):
                        event_status = "PARSED"
                        parsed_summary = parse_bank_or_cc_statement_summary(
                            cat, text_preview, filename, sender
                        )
                    else:
                        event_status = "PARSED"
                        parsed_summary = {
                            "filename": filename,
                            "source_type": source_type,
                            "preview_excerpt": text_preview[:240] if text_preview else None,
                        }
                    break

            # 2. If no statement attachment matched, check for Coin MF Allotment email body
            if event_category == "IGNORED":
                coin_txns = parse_coin_allotment_email(
                    subject, body_text, received_at
                )
                if coin_txns:
                    portfolio_id = _resolve_target_portfolio_id(db, conn)
                    event_category = "CAS_OR_CONTRACT_NOTE"
                    if portfolio_id:
                        upload_dir = Path(settings.IMPORT_UPLOAD_DIR)
                        upload_dir.mkdir(parents=True, exist_ok=True)
                        imp = crud.import_session.create_with_owner(
                            db=db,
                            obj_in=schemas.ImportSessionCreate(
                                file_name=f"coin_allotment_{uid}.json",
                                file_path="",
                                portfolio_id=portfolio_id,
                                source="Zerodha Coin Email",
                                status="PARSED",
                            ),
                            owner_id=conn.user_id,
                        )
                        parsed_json_path = upload_dir / f"{imp.id}.json"
                        pd.DataFrame([model_dump(t) for t in coin_txns]).to_json(
                            parsed_json_path, orient="records", date_format="iso"
                        )
                        crud.import_session.update(
                            db=db,
                            db_obj=imp,
                            obj_in=schemas.ImportSessionUpdate(
                                parsed_file_path=str(parsed_json_path),
                                status="PARSED",
                            ),
                        )
                        import_session_id = imp.id
                        event_status = "STAGED"
                        result.staged_count += 1
                    else:
                        event_status = "PARSED"
                    parsed_summary = {
                        "filename": f"{len(coin_txns)} MF allotment(s) from Zerodha Coin",
                        "source_type": "Zerodha Coin Email",
                    }

            # 3. Otherwise check for Bank/CC transaction alert
            if event_category == "IGNORED":
                alert = parse_transaction_alert(subject, body_text, sender)
                if alert:
                    event_category = "TXN_ALERT"
                    event_status = "PARSED"
                    parsed_summary = alert
                    result.alert_count += 1
                else:
                    result.ignored_count += 1

            if event_category != "IGNORED":
                db.add(
                    InboundEmailEvent(
                        connection_id=conn.id,
                        user_id=conn.user_id,
                        message_uid=uid,
                        message_id_header=msg_id,
                        sender=sender,
                        subject=subject,
                        received_at=received_at,
                        category=event_category,
                        status=event_status,
                        import_session_id=import_session_id,
                        parsed_summary=parsed_summary,
                        error_message=error_message,
                    )
                )
            highest_uid = max(highest_uid, uid)
            conn.last_seen_uid = highest_uid
            if event_category != "IGNORED" or result.fetched_count % 10 == 0:
                db.add(conn)
                db.commit()

        conn.last_seen_uid = highest_uid
        conn.last_synced_at = datetime.now(timezone.utc)
        conn.last_error = None
        db.add(conn)
        db.commit()
        result.last_seen_uid = highest_uid
        return result

    except Exception as exc:
        scrubbed = scrub_log_text(str(exc))
        logger.warning("Inbound email sync failed for %s: %s", conn.id, scrubbed)
        conn.last_error = scrubbed
        db.add(conn)
        db.commit()
        raise
    finally:
        if client is not None:
            try:
                client.logout()
            except Exception:
                pass
