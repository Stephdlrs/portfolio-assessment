"""Aligned USD risk estimates. Store a complete matrix atomically, apart from per-fund quote updates."""

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import BadZipFile

import numpy as np
from django.conf import settings

from .market_data import DATA_DIR

BUNDLED_RISK = DATA_DIR / "risk.npz"


@dataclass(frozen=True, eq=False)
class RiskSnapshot:
    tickers: tuple
    covariance: np.ndarray
    shrinkage: float
    start: str
    end: str
    observations: int
    source: str
    annual_means: np.ndarray


def estimate(returns, source):
    """Use identical dates and adjusted prices for the objective and risk constraint."""
    from sklearn.covariance import LedoitWolf

    scale = returns.std(ddof=0).to_numpy()
    shrinkage = LedoitWolf().fit(returns.to_numpy() / scale).shrinkage_
    return RiskSnapshot(tuple(returns.columns), returns.cov().to_numpy() * 252, shrinkage,
                        str(returns.index[0].date()), str(returns.index[-1].date()), len(returns),
                        source, returns.mean().to_numpy() * 252)


def write_risk_snapshot(adjusted, path):

    prices = adjusted.sort_index().tail(757)
    returns = prices.where(np.isfinite(prices) & (prices > 0)).pct_change(fill_method=None).dropna()
    if len(returns) < 504 or returns.index[-1] != prices.index[-1] or (returns.std() == 0).any():
        return False
    snapshot = estimate(returns, "refresh")
    with NamedTemporaryFile(dir=path.parent, delete=False) as file:
        temporary = Path(file.name)
        try:
            np.savez_compressed(
                file, tickers=np.array(prices.columns, dtype=str), covariance=snapshot.covariance,
                annual_means=snapshot.annual_means, daily=returns.to_numpy(),
                dates=returns.index.strftime("%Y-%m-%d").to_numpy(dtype=str),
                start=str(returns.index[0].date()), end=str(returns.index[-1].date()),
                observations=len(returns), shrinkage=snapshot.shrinkage,
            )
            file.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)
    return True


@lru_cache(maxsize=3)
def _read(path, modified):
    with np.load(path, allow_pickle=False) as data:
        tickers = tuple(data["tickers"].tolist())
        matrix = data["covariance"]
        if (len(set(tickers)) != len(tickers) or matrix.shape != (len(tickers), len(tickers))
                or not np.isfinite(matrix).all() or not np.allclose(matrix, matrix.T)):
            raise ValueError("Invalid covariance matrix")
        shrinkage = float(data["shrinkage"])
        if not 0 <= shrinkage <= 1 or int(data["observations"]) < 504:
            raise ValueError("Invalid risk metadata")
        np.linalg.cholesky(matrix + np.eye(len(tickers)) * 1e-12)
        means = data["annual_means"]
        if means.shape != (len(tickers),) or not np.isfinite(means).all():
            raise ValueError("Invalid return estimates")
        means.flags.writeable = False
        matrix.flags.writeable = False
        return RiskSnapshot(tickers, matrix, shrinkage, str(data["start"]), str(data["end"]),
                            int(data["observations"]), "bundled" if path == BUNDLED_RISK else "refresh", means)


def load_risk():
    for path in (settings.MARKET_DATA_CACHE.with_suffix(".risk.npz"), BUNDLED_RISK):
        try:
            snapshot = _read(path, path.stat().st_mtime_ns)
            if path != BUNDLED_RISK and BUNDLED_RISK.exists():
                bundled = _read(BUNDLED_RISK, BUNDLED_RISK.stat().st_mtime_ns)
                if snapshot.end < bundled.end or not set(bundled.tickers).issubset(snapshot.tickers):
                    return bundled
            return snapshot
        except (OSError, ValueError, KeyError, EOFError, BadZipFile, np.linalg.LinAlgError):
            continue
    return None
