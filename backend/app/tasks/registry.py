from typing import Any, Callable, Coroutine, Dict, NamedTuple

from apscheduler.triggers.base import BaseTrigger
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from app.core.config import settings
from app.tasks.corporate_actions_task import run_bond_corporate_actions_job
from app.tasks.inbound_email_task import run_inbound_email_sync_job
from app.tasks.news_task import run_market_news_job
from app.tasks.snapshot_task import run_daily_snapshot_job
from app.tasks.stock_corporate_actions_task import run_stock_corporate_actions_job


class TaskDefinition(NamedTuple):
    job_id: str
    name: str
    description: str
    func: Callable[[], Coroutine[Any, Any, Any]]
    trigger: BaseTrigger


def get_task_registry() -> Dict[str, TaskDefinition]:
    """
    Returns the dictionary of all registered background jobs.
    In Desktop/Android mode, tasks run with IntervalTrigger; in server/docker
    mode, tasks run with CronTrigger at scheduled hours.
    """
    if settings.DEPLOYMENT_MODE in ("desktop", "android"):
        snapshot_trigger = IntervalTrigger(hours=6)
        corporate_actions_trigger = IntervalTrigger(hours=6)
        stock_corporate_actions_trigger = IntervalTrigger(hours=6)
        news_trigger = IntervalTrigger(hours=4)
    else:
        snapshot_trigger = CronTrigger(hour=0, minute=5)
        corporate_actions_trigger = CronTrigger(hour=0, minute=15)
        stock_corporate_actions_trigger = CronTrigger(hour=0, minute=30)
        news_trigger = CronTrigger(hour="*/4", minute=0)

    tasks: Dict[str, TaskDefinition] = {
        "daily_portfolio_snapshot": TaskDefinition(
            job_id="daily_portfolio_snapshot",
            name="Daily Portfolio Valuation Snapshot",
            description=(
                "Calculates and persists daily consolidated portfolio valuation "
                "and asset allocation snapshots."
            ),
            func=run_daily_snapshot_job,
            trigger=snapshot_trigger,
        ),
        "bond_corporate_actions": TaskDefinition(
            job_id="bond_corporate_actions",
            name="Bond Corporate Actions & Coupon Processing",
            description=(
                "Checks active bond holdings and automatically generates scheduled "
                "coupon payments and maturity redemptions."
            ),
            func=run_bond_corporate_actions_job,
            trigger=corporate_actions_trigger,
        ),
        "stock_corporate_actions": TaskDefinition(
            job_id="stock_corporate_actions",
            name="Stock Corporate Actions (Dividends, Splits, Bonus)",
            description=(
                "Scans active stock holdings and fetches exchange corporate action "
                "events to credit dividends, splits, and bonus shares."
            ),
            func=run_stock_corporate_actions_job,
            trigger=stock_corporate_actions_trigger,
        ),
        "fetch_market_news": TaskDefinition(
            job_id="fetch_market_news",
            name="Market Research & News Feed Sync",
            description=(
                "Synchronizes market news, broker research reports, earnings concalls, "
                "and company results linked to active holdings and watchlists."
            ),
            func=run_market_news_job,
            trigger=news_trigger,
        ),
        "inbound_email_sync": TaskDefinition(
            job_id="inbound_email_sync",
            name="Inbound Email Statement & Alert Sync",
            description=(
                "Polls connected IMAP/OAuth2 mailboxes incrementally for bank/credit card "
                "statements, transaction alerts, CAS, and broker contract notes."
            ),
            func=run_inbound_email_sync_job,
            trigger=IntervalTrigger(minutes=30),
        ),
    }

    return tasks
