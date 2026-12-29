import uuid
from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core import dependencies as deps
from app.models.user import User
from app.schemas.portfolio_optimization import (
    MonteCarloRequest,
    OptimizationRequest,
    OptimizationResponse,
    PortfolioDiagnosticsResponse,
    RebalanceRequest,
    RebalanceResponse,
    SimulationResponse,
)
from app.services import portfolio_optimization_service as opt_svc

router = APIRouter()


@router.get(
    "/{portfolio_id}/analytics/diagnostics",
    response_model=PortfolioDiagnosticsResponse,
)
def get_portfolio_diagnostics(
    portfolio_id: str,
    lookback_days: int = Query(365, ge=60, le=1825),
    portfolio_ids: Optional[List[uuid.UUID]] = Query(None),
    benchmark_ticker: str = Query("^NSEI", max_length=24),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_active_user),
) -> PortfolioDiagnosticsResponse:
    """Compute portfolio risk, return, tail risk, and structural diagnostics."""
    return opt_svc.get_diagnostics(
        db=db,
        user_id=current_user.id,
        portfolio_id_or_all=portfolio_id,
        lookback_days=lookback_days,
        portfolio_ids=portfolio_ids,
        benchmark_ticker=benchmark_ticker,
    )


@router.post(
    "/{portfolio_id}/analytics/optimize",
    response_model=OptimizationResponse,
)
def run_portfolio_optimization(
    portfolio_id: str,
    payload: OptimizationRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_active_user),
) -> OptimizationResponse:
    """Run Markowitz MPT, Black-Litterman, Risk Parity (ERC), HRP, or Min-CVaR optimization."""
    return opt_svc.optimize_portfolio(
        db=db,
        user_id=current_user.id,
        portfolio_id_or_all=portfolio_id,
        req=payload,
    )


@router.post(
    "/{portfolio_id}/analytics/simulate",
    response_model=SimulationResponse,
)
def run_portfolio_simulation(
    portfolio_id: str,
    payload: MonteCarloRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_active_user),
) -> SimulationResponse:
    """Run Monte Carlo fan-chart simulation and macro scenario stress shocks."""
    return opt_svc.simulate_portfolio(
        db=db,
        user_id=current_user.id,
        portfolio_id_or_all=portfolio_id,
        req=payload,
    )


@router.post(
    "/{portfolio_id}/analytics/rebalance",
    response_model=RebalanceResponse,
)
def get_portfolio_rebalance_plan(
    portfolio_id: str,
    payload: RebalanceRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_active_user),
) -> RebalanceResponse:
    """Generate drift-band rebalancing trade list with fee and STCG/LTCG tax drag estimates."""
    return opt_svc.generate_rebalance_plan(
        db=db,
        user_id=current_user.id,
        portfolio_id_or_all=portfolio_id,
        req=payload,
    )
