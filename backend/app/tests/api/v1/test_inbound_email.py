from email.message import EmailMessage
from typing import Callable, Dict
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.email_connection import EmailConnection
from app.services.inbound_email.alert_parser import (
    parse_coin_allotment_email,
    parse_transaction_alert,
    sanitize_html_to_text,
)
from app.services.inbound_email.imap_poller import decode_mime_header_value
from app.services.inbound_email.pdf_unlock import classify_statement_attachment
from app.tests.utils.user import create_random_user

pytestmark = pytest.mark.usefixtures("pre_unlocked_key_manager")


def test_html_sanitization_and_alert_parser() -> None:
    raw_html = (
        "<html><head><style>body{color:red}</style>"
        "<script>alert('xss')</script></head>"
        "<body>Dear Customer, INR 2,450.50 debited from HDFC Bank A/c XX1234 "
        "at SWIGGY on 22-12-2026. Avl Bal INR 45,100.00.</body></html>"
    )
    text = sanitize_html_to_text(raw_html)
    assert "alert('xss')" not in text
    assert "<script>" not in text

    parsed = parse_transaction_alert(
        subject="HDFC Bank Account Alert",
        body_text=text,
        sender="alerts@hdfcbank.net",
    )
    assert parsed is not None
    assert parsed["bank_name"] == "HDFC Bank"
    assert parsed["txn_type"] == "DEBIT"
    assert parsed["amount"] == 2450.50
    assert parsed["account_last4"] == "1234"
    assert parsed["merchant"] == "SWIGGY"
    assert parsed["available_balance"] == 45100.00


def test_real_world_statement_and_broker_classifications() -> None:
    # Bank Statements (HDFC/SBI/ICICI route to FD_STATEMENT parsers when FD-enabled; SBM stays BANK_STATEMENT)
    assert classify_statement_attachment(
        "statement.pdf", subject="HDFC Bank Combined Email Statement for November-2026"
    ) == ("FD_STATEMENT", "HDFC Bank FD Statement")
    assert classify_statement_attachment(
        "sbm.pdf", subject="Your SBM e-Statement for the period 01 Nov 2026 to 30 Nov 2026"
    ) == ("BANK_STATEMENT", None)
    assert classify_statement_attachment(
        "sbi.pdf", subject="E-account statement for your SBI account(s)"
    ) == ("FD_STATEMENT", "SBI FD Statement")
    assert classify_statement_attachment(
        "icici.pdf",
        subject="ICICI Bank Statement from November 01, 2026 to November 30, 2026 for XXXXXXXX3942",
    ) == ("FD_STATEMENT", "ICICI Bank FD Statement")

    # Credit Card Statements
    assert classify_statement_attachment(
        "cc.pdf", subject="Your HDFC Bank - Millennia Credit Card Statement - December-2026"
    ) == ("CC_STATEMENT", None)
    assert classify_statement_attachment(
        "icici_cc.pdf",
        subject="ICICI Bank Credit Card Statement for the period November 12 2026 to December 11 2026",
    ) == ("CC_STATEMENT", None)
    assert classify_statement_attachment(
        "pixel.pdf", subject="Your HDFC Bank Pixel Play Credit Card Statement for Nov 2026"
    ) == ("CC_STATEMENT", None)

    # NSDL CAS & Broker Contract Notes
    assert classify_statement_attachment(
        "nsdl.pdf", subject="Your NSDL CAS - November 2026 (NSDL ID - 12345678)"
    ) == ("CAS_OR_CONTRACT_NOTE", None)
    assert classify_statement_attachment(
        "zerodha_equity_contract.pdf",
        sender="no-reply-contract-notes@reportsmailer.zerodha.net",
        subject="Combined Equity Contract Note for CT0601 - November 18, 2026",
    ) == ("CAS_OR_CONTRACT_NOTE", "Zerodha Contract Note PDF")
    assert classify_statement_attachment(
        "tradebook.csv",
        sender="no-reply@reports.zerodha.net",
        subject="Zerodha Tradebook",
    ) == ("CAS_OR_CONTRACT_NOTE", "Zerodha Tradebook")
    assert classify_statement_attachment(
        "20261103_OrderTrades_61643.pdf",
        sender="service@icicisecurities.com",
        subject="Order and Trade Confirmations for 03-Nov-2026",
    ) == ("CAS_OR_CONTRACT_NOTE", "ICICI Contract Note PDF")
    assert classify_statement_attachment(
        "trade_details_123.pdf",
        sender="nse_alerts@nse.co.in",
        subject="Trades executed at NSE",
    ) == ("CAS_OR_CONTRACT_NOTE", "NSE Trade Details PDF")
    assert classify_statement_attachment(
        "JPL_IPO_ALLOTMENT_1518776.pdf",
        sender="nse-direct@nse.co.in",
        subject="NSE - Public issue - allotment information",
    ) == ("CAS_OR_CONTRACT_NOTE", "NSE IPO Allotment PDF")

    # Broker Fund Statement -> Explicitly Ignored
    assert classify_statement_attachment(
        "funds.pdf",
        subject="Statement of accounts for funds from 14-Dec-2026 to 20-Dec-2026",
    ) == ("IGNORED", None)

    # Broker / MF SIP Email Alerts
    nse_alert = parse_transaction_alert(
        subject="Trades executed at NSE", body_text="NSE trade executed on 17-11-2026"
    )
    assert nse_alert is not None
    assert nse_alert["instrument"] == "BROKER_TRADE"

    coin_alert = parse_transaction_alert(
        subject="Coin by Zerodha — Updates — 16-11-2026",
        body_text="Your SIP order for Rs. 5,000.00 was executed.",
    )
    assert coin_alert is not None
    assert coin_alert["instrument"] == "MF_SIP"
    assert coin_alert["amount"] == 5000.0
    assert decode_mime_header_value("=?unknown-8bit?Q?HDFC_Alert?=") == "HDFC Alert"

    coin_allotment_body = """Here are your latest mutual fund updates.
Allotment success
Fund Amount
NIPPON INDIA SMALL CAP FUND DIRECT PLAN GROWTH PLAN GROWTH
Folio no.: 488502938016, NAV: ₹206.78 Stamp Duty: ₹0.5 ₹9,999.50
48.358 units
BANK OF INDIA MANUFACTURING AND INFRASTRUCTURE FUNDDIRECT GROWTH
Folio no.: 91014682913, NAV: ₹81.86 Stamp Duty: ₹0.5 ₹9,999.50
122.154 units
ICICI PRUDENTIAL LARGE AND MID CAP FUND - DIRECT PLAN - GROWTH
Folio no.: 22055450/66, NAV: ₹1149.31 Stamp Duty: ₹1 ₹19,999.00
17.401 units
HDFC MID CAP FUND - DIRECT PLAN - GROWTH OPTION
Folio no.: 19361210/67, NAV: ₹233.62 Stamp Duty: ₹1.25 ₹24,998.75
107.007 units"""
    coin_txns = parse_coin_allotment_email(
        "Coin by Zerodha - Allotment report - 02-12-2026", coin_allotment_body
    )
    assert len(coin_txns) == 4
    assert coin_txns[0].ticker_symbol == "NIPPON INDIA SMALL CAP FUND DIRECT PLAN GROWTH PLAN GROWTH"
    assert coin_txns[0].quantity == 48.358
    assert coin_txns[0].price_per_unit == 206.78
    assert coin_txns[0].fees == 0.5
    assert coin_txns[3].quantity == 107.007
    assert coin_txns[3].transaction_date.strftime("%Y-%m-%d") == "2026-12-02"


def test_email_connection_crud_encryption_and_imap_sync(
    client: TestClient,
    db: Session,
    get_auth_headers: Callable[[str, str], Dict[str, str]],
) -> None:
    user, pw = create_random_user(db, is_admin=False)
    headers = get_auth_headers(user.email, pw)

    # 1. Presets include Gmail, Yahoo (app_password + oauth2), Outlook (oauth2), iCloud, Zoho, Forwarding
    presets_resp = client.get("/api/v1/email-connections/presets", headers=headers)
    assert presets_resp.status_code == 200
    presets_by_id = {p["provider"]: p for p in presets_resp.json()}
    assert {"gmail", "yahoo", "outlook", "icloud", "zoho", "forwarding"}.issubset(
        presets_by_id.keys()
    )
    assert "oauth2" in presets_by_id["yahoo"]["supported_auth_types"]

    yahoo_auth_resp = client.get(
        "/api/v1/email-connections/oauth/yahoo/authorize-url",
        headers=headers,
        params={
            "client_id": "yahoo-client-123",
            "redirect_uri": "http://localhost:3000/callback",
        },
    )
    assert yahoo_auth_resp.status_code == 200
    assert "api.login.yahoo.com/oauth2/request_auth" in yahoo_auth_resp.json()["authorize_url"]
    assert "mail-r" in yahoo_auth_resp.json()["authorize_url"]

    # 2. Create connection -> secrets encrypted at rest, masked in response
    create_resp = client.post(
        "/api/v1/email-connections/",
        headers=headers,
        json={
            "provider": "gmail",
            "auth_type": "app_password",
            "imap_host": "imap.gmail.com",
            "imap_port": 993,
            "use_ssl": True,
            "folder": "INBOX",
            "email_address": "watcher@gmail.com",
            "password": "super-secret-app-password",
            "lookback_days": 45,
            "pdf_passwords": ["ABCDE1234F"],
        },
    )
    assert create_resp.status_code == 201
    conn_data = create_resp.json()
    conn_id = conn_data["id"]
    assert conn_data["has_password"] is True
    assert conn_data["lookback_days"] == 45
    assert conn_data["pdf_password_count"] == 1
    assert "super-secret-app-password" not in str(conn_data)

    db_conn = db.query(EmailConnection).filter(EmailConnection.id == conn_id).first()
    assert db_conn is not None
    assert db_conn.encrypted_password != "super-secret-app-password"

    # 3. Mock IMAP4_SSL sync with a Bank Transaction Alert email
    msg = EmailMessage()
    msg["Message-ID"] = "<alert-001@icicibank.com>"
    msg["From"] = "credit_cards@icicibank.com"
    msg["Subject"] = "ICICI Bank Credit Card Transaction Alert"
    msg.set_content(
        "Dear Customer, Rs. 1,299.00 spent on ICICI Credit Card XX5678 at AMAZON on 22-12-2026."
    )

    mock_imap = MagicMock()
    mock_imap.login.return_value = ("OK", [b"Logged in"])
    mock_imap.select.return_value = ("OK", [b"1"])
    mock_imap.uid.side_effect = [
        ("OK", [b"101"]),
        ("OK", [(b"101 (RFC822 {100})", msg.as_bytes())]),
    ]

    with patch("app.services.inbound_email.imap_poller.imaplib.IMAP4_SSL", return_value=mock_imap):
        sync_resp = client.post(
            f"/api/v1/email-connections/{conn_id}/sync", headers=headers
        )
    assert sync_resp.status_code == 200
    sync_body = sync_resp.json()
    assert sync_body["fetched_count"] == 1
    assert sync_body["alert_count"] == 1
    assert sync_body["last_seen_uid"] == 101
    # Initial sync (last_seen_uid == 0) should use SINCE <DD-Mon-YYYY>
    assert mock_imap.uid.call_args_list[0][0][:3] == ("SEARCH", None, "SINCE")

    # 4. Verify InboundEmailEvent recorded
    events_resp = client.get("/api/v1/email-connections/events", headers=headers)
    assert events_resp.status_code == 200
    events = events_resp.json()["items"]
    assert len(events) == 1
    assert events[0]["category"] == "TXN_ALERT"
    assert events[0]["parsed_summary"]["amount"] == 1299.0
    assert events[0]["parsed_summary"]["account_last4"] == "5678"
    assert events[0]["parsed_summary"]["instrument"] == "CREDIT_CARD"

    # 5. Delete connection
    del_resp = client.delete(f"/api/v1/email-connections/{conn_id}", headers=headers)
    assert del_resp.status_code == 204
