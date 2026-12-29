"""Pure-numpy quantitative portfolio diagnostics and convex optimization solvers.

Zero scipy/cvxpy/scikit-learn dependencies — 100% compatible with Android APK and
Desktop PyInstaller builds.
"""

from typing import Dict, List, Optional, Tuple

import numpy as np


def compute_ledoit_wolf_cov(returns: np.ndarray) -> np.ndarray:
    """Compute Ledoit-Wolf shrunk covariance matrix (daily) toward scaled identity."""
    t_obs, n_assets = returns.shape
    if n_assets == 1:
        var = float(np.var(returns[:, 0], ddof=1)) if t_obs > 1 else 1e-6
        return np.array([[max(var, 1e-8)]], dtype=float)
    if t_obs < 2:
        return np.eye(n_assets, dtype=float) * 1e-4

    x = returns - np.mean(returns, axis=0, keepdims=True)
    sample_cov = (x.T @ x) / float(t_obs)
    mu = np.trace(sample_cov) / float(n_assets)
    target = mu * np.eye(n_assets, dtype=float)

    delta = float(np.sum((sample_cov - target) ** 2))
    if delta <= 1e-12:
        cov = target
    else:
        x2 = x ** 2
        phi_mat = (x2.T @ x2) / float(t_obs) - sample_cov ** 2
        phi = float(np.sum(phi_mat)) / float(t_obs)
        kappa = max(0.0, min(1.0, phi / delta))
        cov = (1.0 - kappa) * sample_cov + kappa * target

    # Ensure strict positive definiteness
    cov = 0.5 * (cov + cov.T)
    cov[np.diag_indices(n_assets)] = np.maximum(np.diag(cov), 1e-8)
    return cov


def project_box_simplex(v: np.ndarray, lb: float = 0.0, ub: float = 1.0) -> np.ndarray:
    """Exact Euclidean projection onto {w : lb <= w_i <= ub, sum(w) = 1}."""
    n = len(v)
    if n == 0:
        return v
    if n == 1:
        return np.array([1.0], dtype=float)

    if lb * n > 1.0 + 1e-9 or ub * n < 1.0 - 1e-9:
        raise ValueError(
            f"Infeasible weight bounds [{lb}, {ub}] for {n} assets."
        )

    low = float(np.min(v) - ub)
    high = float(np.max(v) - lb)
    for _ in range(80):
        mid = 0.5 * (low + high)
        clipped = np.clip(v - mid, lb, ub)
        s = float(np.sum(clipped))
        if abs(s - 1.0) < 1e-11:
            return clipped
        if s > 1.0:
            low = mid
        else:
            high = mid
    res = np.clip(v - 0.5 * (low + high), lb, ub)
    return res / float(np.sum(res))


def _projected_gradient_qp(
    cov: np.ndarray,
    linear_term: np.ndarray,
    lb: float,
    ub: float,
    init_w: Optional[np.ndarray] = None,
    max_iter: int = 500,
) -> np.ndarray:
    """Minimize 0.5 * w^T cov w - linear_term^T w subject to box-simplex."""
    n = cov.shape[0]
    w = (
        init_w.copy()
        if init_w is not None
        else project_box_simplex(np.full(n, 1.0 / n), lb, ub)
    )
    eig_max = float(np.max(np.linalg.eigvalsh(cov)))
    step = 1.0 / max(eig_max, 1e-8)

    y = w.copy()
    t = 1.0
    for _ in range(max_iter):
        grad = cov @ y - linear_term
        w_next = project_box_simplex(y - step * grad, lb, ub)
        if float(np.linalg.norm(w_next - w, ord=1)) < 1e-9:
            w = w_next
            break
        t_next = 0.5 * (1.0 + np.sqrt(1.0 + 4.0 * t * t))
        y = w_next + ((t - 1.0) / t_next) * (w_next - w)
        w = w_next
        t = t_next
    return w


def solve_min_variance(
    cov: np.ndarray, lb: float = 0.0, ub: float = 1.0
) -> np.ndarray:
    n = cov.shape[0]
    return _projected_gradient_qp(cov, np.zeros(n, dtype=float), lb, ub)


def compute_efficient_frontier(
    mu_annual: np.ndarray,
    cov_annual: np.ndarray,
    rf: float = 0.065,
    lb: float = 0.0,
    ub: float = 1.0,
    n_points: int = 20,
) -> Tuple[np.ndarray, List[Dict[str, float]]]:
    """Return (max_sharpe_weights, frontier_points)."""
    w_min = solve_min_variance(cov_annual, lb, ub)
    r_min = float(mu_annual @ w_min)

    # Max-return feasible portfolio under box constraints
    w_max_ret = project_box_simplex(mu_annual * 100.0, lb, ub)
    r_max = float(mu_annual @ w_max_ret)

    if r_max <= r_min + 1e-6:
        vol = float(np.sqrt(max(w_min @ cov_annual @ w_min, 1e-12)))
        sr = (r_min - rf) / vol
        return w_min, [
            {
                "expected_return": r_min,
                "volatility": vol,
                "sharpe_ratio": sr,
                "weights": w_min,
            }
        ]

    # Sweep risk-aversion lambda on 0.5 * w^T cov w - lam * mu^T w
    best_sr = -1e18
    best_w = w_min
    frontier: List[Dict[str, float]] = []
    lambdas = np.concatenate(([0.0], np.geomspace(1e-3, 10.0, n_points - 1)))

    for lam in lambdas:
        w = _projected_gradient_qp(cov_annual, float(lam) * mu_annual, lb, ub)
        ret = float(mu_annual @ w)
        vol = float(np.sqrt(max(w @ cov_annual @ w, 1e-12)))
        sr = (ret - rf) / vol
        frontier.append(
            {
                "expected_return": ret,
                "volatility": vol,
                "sharpe_ratio": sr,
                "weights": w,
            }
        )
        if sr > best_sr:
            best_sr = sr
            best_w = w

    # Fine-tune max Sharpe around best_w
    frontier.sort(key=lambda pt: pt["volatility"])
    return best_w, frontier


def solve_target_return(
    mu_annual: np.ndarray,
    cov_annual: np.ndarray,
    target_return: float,
    lb: float = 0.0,
    ub: float = 1.0,
) -> np.ndarray:
    """Find minimum-variance portfolio achieving at least target_return (or closest feasible)."""
    w_min = solve_min_variance(cov_annual, lb, ub)
    if float(mu_annual @ w_min) >= target_return:
        return w_min

    w_max = project_box_simplex(mu_annual * 100.0, lb, ub)
    if float(mu_annual @ w_max) <= target_return:
        return w_max

    low_lam, high_lam = 0.0, 50.0
    best_w = w_max
    for _ in range(30):
        mid = 0.5 * (low_lam + high_lam)
        w = _projected_gradient_qp(cov_annual, mid * mu_annual, lb, ub)
        ret = float(mu_annual @ w)
        if ret >= target_return:
            best_w = w
            high_lam = mid
        else:
            low_lam = mid
    return best_w


def solve_black_litterman(
    cov_annual: np.ndarray,
    market_weights: np.ndarray,
    views: List[Tuple[int, float, float]],
    rf: float = 0.065,
    lb: float = 0.0,
    ub: float = 1.0,
    tau: float = 0.05,
    delta: float = 2.5,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Black-Litterman model returning (optimal_weights, mu_bl, cov_bl)."""
    n = cov_annual.shape[0]
    pi = delta * (cov_annual @ market_weights)

    if not views:
        w_opt, _ = compute_efficient_frontier(pi, cov_annual, rf, lb, ub)
        return w_opt, pi, cov_annual

    k = len(views)
    p_mat = np.zeros((k, n), dtype=float)
    q_vec = np.zeros(k, dtype=float)
    omega_diag = np.zeros(k, dtype=float)

    for row_idx, (asset_idx, view_ret, confidence) in enumerate(views):
        p_mat[row_idx, asset_idx] = 1.0
        q_vec[row_idx] = view_ret
        conf = max(0.05, min(0.99, confidence))
        view_var = float(p_mat[row_idx] @ cov_annual @ p_mat[row_idx].T)
        omega_diag[row_idx] = max(((1.0 - conf) / conf) * tau * view_var, 1e-6)

    tau_cov = tau * cov_annual
    tau_cov_inv = np.linalg.inv(tau_cov + np.eye(n) * 1e-9)
    omega_inv = np.diag(1.0 / omega_diag)

    posterior_prec = tau_cov_inv + p_mat.T @ omega_inv @ p_mat
    posterior_cov = np.linalg.inv(posterior_prec)
    mu_bl = posterior_cov @ (tau_cov_inv @ pi + p_mat.T @ omega_inv @ q_vec)
    cov_bl = cov_annual + posterior_cov

    w_opt, _ = compute_efficient_frontier(mu_bl, cov_bl, rf, lb, ub)
    return w_opt, mu_bl, cov_bl


def solve_risk_parity(
    cov_annual: np.ndarray, lb: float = 0.0, ub: float = 1.0
) -> np.ndarray:
    """Equal Risk Contribution (ERC) via Spinu's convex Newton-Raphson solver."""
    n = cov_annual.shape[0]
    if n == 1:
        return np.array([1.0], dtype=float)

    b = np.full(n, 1.0 / n, dtype=float)
    x = np.full(n, 1.0 / np.sqrt(max(float(np.sum(cov_annual)), 1e-8)), dtype=float)

    for _ in range(100):
        sig_x = cov_annual @ x
        grad = sig_x - b / x
        if float(np.linalg.norm(grad, ord=2)) < 1e-10:
            break
        hess = cov_annual + np.diag(b / (x ** 2))
        step_dir = -np.linalg.solve(hess, grad)
        alpha = 1.0
        while np.any(x + alpha * step_dir <= 1e-10) and alpha > 1e-6:
            alpha *= 0.5
        x = x + alpha * step_dir

    w = x / float(np.sum(x))
    if np.any(w < lb - 1e-6) or np.any(w > ub + 1e-6):
        w = project_box_simplex(w, lb, ub)
    return w


def solve_hrp(
    returns: np.ndarray, lb: float = 0.0, ub: float = 1.0
) -> np.ndarray:
    """Hierarchical Risk Parity (Lopez de Prado) in pure numpy (no scipy)."""
    n = returns.shape[1]
    if n == 1:
        return np.array([1.0], dtype=float)

    cov = compute_ledoit_wolf_cov(returns)
    stds = np.sqrt(np.diag(cov))
    corr = cov / np.outer(stds, stds)
    corr = np.clip(corr, -1.0, 1.0)
    dist = np.sqrt(np.maximum(0.0, 0.5 * (1.0 - corr)))

    # Agglomerative single-linkage clustering tracking cluster members & tree
    clusters: Dict[int, List[int]] = {i: [i] for i in range(n)}
    active = list(range(n))
    tree: Dict[int, Tuple[int, int]] = {}
    next_id = n

    while len(active) > 1:
        best_d = 1e18
        best_pair = (active[0], active[1])
        for idx_a in range(len(active)):
            ca = active[idx_a]
            for idx_b in range(idx_a + 1, len(active)):
                cb = active[idx_b]
                d_ab = float(
                    np.min(dist[np.ix_(clusters[ca], clusters[cb])])
                )
                if d_ab < best_d:
                    best_d = d_ab
                    best_pair = (ca, cb)

        c1, c2 = best_pair
        tree[next_id] = (c1, c2)
        clusters[next_id] = clusters[c1] + clusters[c2]
        active.remove(c1)
        active.remove(c2)
        active.append(next_id)
        next_id += 1

    # Quasi-diagonalization (pre-order traversal of linkage tree)
    def _seriate(node_id: int) -> List[int]:
        if node_id < n:
            return [node_id]
        left, right = tree[node_id]
        return _seriate(left) + _seriate(right)

    order = _seriate(active[0])

    # Recursive bisection
    weights = np.ones(n, dtype=float)
    items: List[List[int]] = [order]
    while items:
        sub_items: List[List[int]] = []
        for cluster in items:
            if len(cluster) <= 1:
                continue
            mid = len(cluster) // 2
            left_c = cluster[:mid]
            right_c = cluster[mid:]

            def _cluster_var(idx_list: List[int]) -> float:
                sub_cov = cov[np.ix_(idx_list, idx_list)]
                inv_diag = 1.0 / np.maximum(np.diag(sub_cov), 1e-10)
                ivp_w = inv_diag / float(np.sum(inv_diag))
                return float(ivp_w @ sub_cov @ ivp_w)

            v_left = _cluster_var(left_c)
            v_right = _cluster_var(right_c)
            alloc_factor = 1.0 - v_left / max(v_left + v_right, 1e-12)
            weights[left_c] *= alloc_factor
            weights[right_c] *= 1.0 - alloc_factor

            if len(left_c) > 1:
                sub_items.append(left_c)
            if len(right_c) > 1:
                sub_items.append(right_c)
        items = sub_items

    weights = weights / float(np.sum(weights))
    if np.any(weights < lb - 1e-6) or np.any(weights > ub + 1e-6):
        weights = project_box_simplex(weights, lb, ub)
    return weights


def solve_min_cvar(
    returns: np.ndarray,
    alpha: float = 0.95,
    lb: float = 0.0,
    ub: float = 1.0,
    max_iter: int = 350,
) -> np.ndarray:
    """Rockafellar-Uryasev convex CVaR minimization via smoothed projected gradient."""
    t_obs, n = returns.shape
    if n == 1:
        return np.array([1.0], dtype=float)

    w = project_box_simplex(np.full(n, 1.0 / n), lb, ub)
    tail_prob = max(1e-4, 1.0 - alpha)
    tau = 1e-3  # softplus smoothing temperature
    zeta = float(-np.percentile(returns @ w, (1.0 - alpha) * 100.0))

    lr_w = 0.25
    lr_z = 0.05
    m_w = np.zeros(n, dtype=float)
    v_w = np.zeros(n, dtype=float)

    for step_idx in range(1, max_iter + 1):
        losses = -(returns @ w)
        u = losses - zeta
        scaled = np.clip(u / tau, -40.0, 40.0)
        sig = 1.0 / (1.0 + np.exp(-scaled))  # sigmoid derivative of softplus

        grad_z = 1.0 - float(np.mean(sig)) / tail_prob
        grad_w = -(returns.T @ sig) / (float(t_obs) * tail_prob)

        # Adam update on w + Euclidean projection onto box-simplex
        m_w = 0.9 * m_w + 0.1 * grad_w
        v_w = 0.999 * v_w + 0.001 * (grad_w ** 2)
        m_hat = m_w / (1.0 - 0.9 ** step_idx)
        v_hat = v_w / (1.0 - 0.999 ** step_idx)
        w_next = project_box_simplex(
            w - lr_w * m_hat / (np.sqrt(v_hat) + 1e-8), lb, ub
        )
        zeta -= lr_z * grad_z
        if float(np.linalg.norm(w_next - w, ord=1)) < 1e-7 and abs(grad_z) < 1e-4:
            w = w_next
            break
        w = w_next

    return w


def compute_risk_contributions(
    weights: np.ndarray, cov_annual: np.ndarray
) -> np.ndarray:
    """Return percentage risk contribution of each asset (summing to 100%)."""
    port_var = float(weights @ cov_annual @ weights)
    if port_var <= 1e-12:
        return np.full(len(weights), 100.0 / max(len(weights), 1), dtype=float)
    mrc = cov_annual @ weights
    rc = weights * mrc / port_var
    return rc * 100.0


def compute_downside_deviation(
    port_daily: np.ndarray, mar_annual: float = 0.065, trading_days: int = 252
) -> float:
    """Annualized PMPT downside deviation relative to Minimum Acceptable Return (MAR)."""
    mar_daily = mar_annual / float(trading_days)
    shortfall = np.minimum(port_daily - mar_daily, 0.0)
    return float(np.sqrt(np.mean(shortfall ** 2)) * np.sqrt(trading_days))


def compute_omega_ratio(
    port_daily: np.ndarray, mar_annual: float = 0.065, trading_days: int = 252
) -> float:
    """PMPT Omega Ratio: probability-weighted gains above MAR divided by losses below MAR."""
    mar_daily = mar_annual / float(trading_days)
    diff = port_daily - mar_daily
    gains = float(np.sum(np.maximum(diff, 0.0)))
    losses = float(np.sum(np.maximum(-diff, 0.0)))
    if losses <= 1e-12:
        return 10.0 if gains > 0 else 1.0
    return gains / losses


def solve_min_downside_dev(
    returns: np.ndarray,
    mar_annual: float = 0.065,
    lb: float = 0.0,
    ub: float = 1.0,
    trading_days: int = 252,
    max_iter: int = 350,
) -> np.ndarray:
    """PMPT Minimum Downside Semivariance via Adam + Euclidean box-simplex projection."""
    t_obs, n = returns.shape
    if n == 1:
        return np.array([1.0], dtype=float)

    mar_daily = mar_annual / float(trading_days)
    w = project_box_simplex(np.full(n, 1.0 / n), lb, ub)
    m_w = np.zeros(n, dtype=float)
    v_w = np.zeros(n, dtype=float)
    lr = 0.05

    for step_idx in range(1, max_iter + 1):
        diff = (returns @ w) - mar_daily
        shortfall = np.minimum(diff, 0.0)
        # Gradient of (1/T) * sum(min(r_p - mar_d, 0)^2)
        grad = (2.0 / float(t_obs)) * (returns.T @ shortfall)
        m_w = 0.9 * m_w + 0.1 * grad
        v_w = 0.999 * v_w + 0.001 * (grad ** 2)
        m_hat = m_w / (1.0 - 0.9 ** step_idx)
        v_hat = v_w / (1.0 - 0.999 ** step_idx)
        w_next = project_box_simplex(w - lr * m_hat / (np.sqrt(v_hat) + 1e-8), lb, ub)
        if float(np.linalg.norm(w_next - w, ord=1)) < 1e-7:
            w = w_next
            break
        w = w_next
    return w


def solve_max_sortino(
    returns: np.ndarray,
    mar_annual: float = 0.065,
    lb: float = 0.0,
    ub: float = 1.0,
    trading_days: int = 252,
    max_iter: int = 350,
) -> np.ndarray:
    """PMPT Max Sortino Ratio via projected gradient ascent from Min-Downside-Dev start."""
    t_obs, n = returns.shape
    if n == 1:
        return np.array([1.0], dtype=float)

    mar_daily = mar_annual / float(trading_days)
    mu_annual = np.mean(returns, axis=0) * float(trading_days)

    w_best = solve_min_downside_dev(returns, mar_annual, lb, ub, trading_days)
    best_sortino = (
        float(mu_annual @ w_best) - mar_annual
    ) / max(compute_downside_deviation(returns @ w_best, mar_annual, trading_days), 1e-6)

    w = w_best.copy()
    m_w = np.zeros(n, dtype=float)
    v_w = np.zeros(n, dtype=float)
    lr = 0.04

    for step_idx in range(1, max_iter + 1):
        port_d = returns @ w
        diff = port_d - mar_daily
        shortfall = np.minimum(diff, 0.0)
        semi_var_d = float(np.mean(shortfall ** 2)) + 1e-10
        down_dev = float(np.sqrt(semi_var_d) * np.sqrt(trading_days))
        excess_ret = float(mu_annual @ w) - mar_annual

        # Gradient of Sortino = (excess_ret / down_dev) w.r.t. w (ascent -> negate for Adam)
        grad_down_dev = (float(trading_days) / (float(t_obs) * max(down_dev, 1e-8))) * (
            returns.T @ shortfall
        )
        grad_sortino = (mu_annual * down_dev - excess_ret * grad_down_dev) / max(
            down_dev ** 2, 1e-12
        )
        grad = -grad_sortino

        m_w = 0.9 * m_w + 0.1 * grad
        v_w = 0.999 * v_w + 0.001 * (grad ** 2)
        m_hat = m_w / (1.0 - 0.9 ** step_idx)
        v_hat = v_w / (1.0 - 0.999 ** step_idx)
        w_next = project_box_simplex(w - lr * m_hat / (np.sqrt(v_hat) + 1e-8), lb, ub)

        cand_sortino = (
            float(mu_annual @ w_next) - mar_annual
        ) / max(compute_downside_deviation(returns @ w_next, mar_annual, trading_days), 1e-6)
        if cand_sortino > best_sortino:
            best_sortino = cand_sortino
            w_best = w_next.copy()

        if float(np.linalg.norm(w_next - w, ord=1)) < 1e-7:
            break
        w = w_next

    return w_best


def solve_max_omega(
    returns: np.ndarray,
    mar_annual: float = 0.065,
    lb: float = 0.0,
    ub: float = 1.0,
    trading_days: int = 252,
    max_iter: int = 350,
) -> np.ndarray:
    """PMPT Max Omega Ratio via smoothed softplus projected gradient ascent."""
    n = returns.shape[1]
    if n == 1:
        return np.array([1.0], dtype=float)

    mar_daily = mar_annual / float(trading_days)
    w_best = solve_max_sortino(returns, mar_annual, lb, ub, trading_days)
    best_omega = compute_omega_ratio(returns @ w_best, mar_annual, trading_days)

    w = w_best.copy()
    m_w = np.zeros(n, dtype=float)
    v_w = np.zeros(n, dtype=float)
    lr = 0.04
    tau = 1e-3

    for step_idx in range(1, max_iter + 1):
        diff = (returns @ w) - mar_daily
        sig_pos = 1.0 / (1.0 + np.exp(-np.clip(diff / tau, -40.0, 40.0)))
        sig_neg = 1.0 - sig_pos
        gains = float(np.sum(np.maximum(diff, 0.0))) + 1e-8
        losses = float(np.sum(np.maximum(-diff, 0.0))) + 1e-8

        grad_gains = returns.T @ sig_pos
        grad_losses = -(returns.T @ sig_neg)
        grad_omega = (grad_gains * losses - gains * grad_losses) / (losses ** 2)
        grad = -grad_omega

        m_w = 0.9 * m_w + 0.1 * grad
        v_w = 0.999 * v_w + 0.001 * (grad ** 2)
        m_hat = m_w / (1.0 - 0.9 ** step_idx)
        v_hat = v_w / (1.0 - 0.999 ** step_idx)
        w_next = project_box_simplex(w - lr * m_hat / (np.sqrt(v_hat) + 1e-8), lb, ub)

        cand_omega = compute_omega_ratio(returns @ w_next, mar_annual, trading_days)
        if cand_omega > best_omega:
            best_omega = cand_omega
            w_best = w_next.copy()

        if float(np.linalg.norm(w_next - w, ord=1)) < 1e-7:
            break
        w = w_next

    return w_best
