import logging

from fastapi import APIRouter

from app.api.v1.endpoints import (
    admin_aliases,
    admin_assets,
    admin_audit_logs,
    admin_interest_rates,
    assets,
    auth,
    broker,
    cache_diagnostics,
    capital_gains,
    corporate_actions,
    dashboard,
    dividends,
    email_connections,
    fixed_deposits,
    fx,
    goals,
    import_sessions,
    income,
    me,
    ml,
    news,
    portfolio_analytics,
    portfolios,
    ppf_accounts,
    recurring_deposits,
    risk,
    schedule_fa,
    scheduler,
    system,
    tax_deductions,
    tax_summary,
    testing,
    transactions,
    users,
    watchlists,
)
from app.core.config import settings

api_router = APIRouter()
logger = logging.getLogger(__name__)

api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(me.router, prefix="/users", tags=["users"])
if settings.DEPLOYMENT_MODE != "desktop":
    api_router.include_router(users.router, prefix="/users", tags=["users"])
api_router.include_router(portfolios.router, prefix="/portfolios", tags=["portfolios"])
api_router.include_router(
    portfolio_analytics.router, prefix="/portfolios", tags=["portfolio-analytics"]
)
api_router.include_router(goals.router, prefix="/goals", tags=["goals"])
api_router.include_router(watchlists.router, prefix="/watchlists", tags=["watchlists"])
api_router.include_router(
    ppf_accounts.router, prefix="/ppf-accounts", tags=["ppf-accounts"]
)
api_router.include_router(
    transactions.router, prefix="/transactions", tags=["transactions"]
)
api_router.include_router(assets.router, prefix="/assets", tags=["assets"])
api_router.include_router(dashboard.router, prefix="/dashboard", tags=["dashboard"])
api_router.include_router(
    fixed_deposits.router, prefix="/fixed-deposits", tags=["fixed-deposits"]
)
api_router.include_router(
    recurring_deposits.router,
    prefix="/recurring-deposits",
    tags=["recurring-deposits"],
)
api_router.include_router(
    admin_interest_rates.router,
    prefix="/admin/interest-rates",
    tags=["admin-interest-rates"],
)
api_router.include_router(
    admin_audit_logs.router,
    prefix="/admin/audit-logs",
    tags=["admin-audit-logs"],
)
api_router.include_router(
    admin_assets.router,
    prefix="/admin/assets",
    tags=["admin-assets"],
)
api_router.include_router(
    admin_aliases.router,
    prefix="/admin/aliases",
    tags=["admin-aliases"],
)
api_router.include_router(fx.router, prefix="/fx-rate", tags=["fx-rate"])
api_router.include_router(risk.router, prefix="/risk", tags=["risk"])


# Conditionally include the testing router in test, android, or desktop environments
if settings.ENVIRONMENT == "test" or settings.DEPLOYMENT_MODE in ("android", "desktop"):
    logger.warning(f"Adding testing route in api.py (Mode: {settings.DEPLOYMENT_MODE})")
    api_router.include_router(testing.router, prefix="/testing", tags=["testing"])
api_router.include_router(
    import_sessions.router, prefix="/import-sessions", tags=["import-sessions"]
)

# System endpoints for desktop app (seeding status, etc.)
api_router.include_router(system.router, prefix="/system", tags=["system"])

# Capital Gains Tax Reports (FR6.5)
api_router.include_router(
    capital_gains.router, prefix="/capital-gains", tags=["capital-gains"]
)

# Dividend Tax Reports (FR6.6)
api_router.include_router(dividends.router, prefix="/dividends", tags=["dividends"])

# Schedule FA - Foreign Assets (Calendar Year)
api_router.include_router(
    schedule_fa.router, prefix="/schedule-fa", tags=["schedule-fa"]
)

# Income & TDS Management (FR16.1 & FR16.2)
api_router.include_router(income.router, prefix="/income", tags=["income"])

# Tax Deductions under Chapter VI-A (FR16.3)
api_router.include_router(
    tax_deductions.router, prefix="/tax/deductions", tags=["tax-deductions"]
)

# Tax Summary Report & Profile Dashboard (FR16.4)
api_router.include_router(
    tax_summary.router, prefix="/tax/summary", tags=["tax-summary"]
)

# Admin Cache Diagnostics & Rate Limiting (NFR13)
api_router.include_router(
    cache_diagnostics.router, prefix="/admin/cache", tags=["admin-cache"]
)

# Admin Background Job Scheduler (FR17 / NFR14)
api_router.include_router(
    scheduler.router, prefix="/admin/scheduler", tags=["admin-scheduler"]
)

# Broker Integration (NFR12 / FR558)
api_router.include_router(broker.router, prefix="/broker", tags=["broker"])

# Automated Corporate Actions (FR4.6 / FR17 / #562)
api_router.include_router(
    corporate_actions.router, prefix="/corporate-actions", tags=["corporate-actions"]
)

# Portfolio Research & Market News Feed (FR8.2 / #86)
api_router.include_router(news.router, prefix="/news", tags=["news"])

# Edge Machine Learning & NLP Models
api_router.include_router(ml.router, prefix="/ml", tags=["ml"])

# Inbound Email Watcher (#659 / FR7.1.12)
api_router.include_router(
    email_connections.router, prefix="/email-connections", tags=["email-connections"]
)
