import numpy as np
import pytest

from app.services.portfolio_optimization_math import (
    compute_downside_deviation,
    compute_efficient_frontier,
    compute_ledoit_wolf_cov,
    compute_omega_ratio,
    compute_risk_contributions,
    project_box_simplex,
    solve_black_litterman,
    solve_hrp,
    solve_max_omega,
    solve_max_sortino,
    solve_min_cvar,
    solve_min_downside_dev,
    solve_min_variance,
    solve_risk_parity,
)


def _synthetic_returns(seed: int = 42) -> np.ndarray:
    rng = np.random.default_rng(seed)
    t = 252
    mkt = rng.normal(0.0005, 0.01, size=(t, 1))
    a1 = 1.1 * mkt + rng.normal(0.0002, 0.008, size=(t, 1))
    a2 = 0.8 * mkt + rng.normal(0.0001, 0.012, size=(t, 1))
    a3 = 0.3 * mkt + rng.normal(0.0001, 0.004, size=(t, 1))  # low-vol asset
    a4 = 1.1 * mkt + rng.normal(0.0002, 0.008, size=(t, 1))  # near-collinear with a1
    return np.hstack([a1, a2, a3, a4])


def test_box_simplex_and_infeasible_bounds() -> None:
    w = project_box_simplex(np.array([0.8, 0.1, 0.05, 0.05]), lb=0.1, ub=0.4)
    assert np.isclose(np.sum(w), 1.0, atol=1e-6)
    assert np.all(w >= 0.1 - 1e-6) and np.all(w <= 0.4 + 1e-6)

    with pytest.raises(ValueError):
        project_box_simplex(np.array([0.5, 0.5]), lb=0.6, ub=0.9)


def test_mpt_erc_hrp_cvar_and_black_litterman() -> None:
    ret = _synthetic_returns()
    cov_d = compute_ledoit_wolf_cov(ret)
    cov_a = cov_d * 252.0
    mu_a = np.mean(ret, axis=0) * 252.0

    # Min variance should have <= equal-weight variance
    w_min = solve_min_variance(cov_a, lb=0.0, ub=0.6)
    w_eq = np.full(4, 0.25)
    assert np.isclose(np.sum(w_min), 1.0, atol=1e-6)
    assert float(w_min @ cov_a @ w_min) <= float(w_eq @ cov_a @ w_eq) + 1e-8

    # Efficient frontier & Max Sharpe
    w_sr, frontier = compute_efficient_frontier(mu_a, cov_a, rf=0.06, lb=0.0, ub=0.6)
    assert len(frontier) >= 5
    assert np.isclose(np.sum(w_sr), 1.0, atol=1e-6)

    # Risk Parity (ERC) equalizes risk contribution (~25% each)
    w_erc = solve_risk_parity(cov_a, lb=0.0, ub=1.0)
    rc = compute_risk_contributions(w_erc, cov_a)
    assert np.allclose(rc, 25.0, atol=1.5)

    # HRP handles collinear assets cleanly
    w_hrp = solve_hrp(ret, lb=0.0, ub=0.6)
    assert np.isclose(np.sum(w_hrp), 1.0, atol=1e-6)
    assert np.all(w_hrp >= 0.0)

    # Min CVaR produces valid weights
    w_cvar = solve_min_cvar(ret, alpha=0.95, lb=0.0, ub=0.6)
    assert np.isclose(np.sum(w_cvar), 1.0, atol=1e-6)
    assert np.all(w_cvar >= -1e-6)

    # Black-Litterman bullish view on asset 1 shifts weight toward asset 1
    w_bl_prior, _, _ = solve_black_litterman(cov_a, w_eq, [], rf=0.06, lb=0.0, ub=0.6)
    w_bl_view, _, _ = solve_black_litterman(
        cov_a, w_eq, [(1, 0.35, 0.9)], rf=0.06, lb=0.0, ub=0.6
    )
    assert w_bl_view[1] >= w_bl_prior[1]


def test_pmpt_optimizers_and_metrics():
    ret = _synthetic_returns(seed=99)
    mar = 0.065

    w_dd = solve_min_downside_dev(ret, mar_annual=mar, lb=0.0, ub=0.6)
    w_sort = solve_max_sortino(ret, mar_annual=mar, lb=0.0, ub=0.6)
    w_omega = solve_max_omega(ret, mar_annual=mar, lb=0.0, ub=0.6)

    for w in (w_dd, w_sort, w_omega):
        assert np.isclose(np.sum(w), 1.0, atol=1e-6)
        assert np.all(w >= -1e-6) and np.all(w <= 0.6 + 1e-6)

    w_eq = np.full(4, 0.25)
    assert compute_downside_deviation(ret @ w_dd, mar) <= compute_downside_deviation(ret @ w_eq, mar) + 1e-6
    assert compute_omega_ratio(ret @ w_omega, mar) >= compute_omega_ratio(ret @ w_eq, mar) - 1e-6
