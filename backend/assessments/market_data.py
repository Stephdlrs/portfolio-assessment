import json
import math
from datetime import date, timedelta
from functools import cache
from pathlib import Path
from tempfile import NamedTemporaryFile

from django.conf import settings


DATA_DIR = Path(__file__).with_name("data")
CACHE_MAX_AGE = timedelta(days=4)


@cache
def load_universe():
    document = json.loads((DATA_DIR / "universe.json").read_text())
    return document["as_of"], {row["ticker"]: row for row in document["instruments"]}


@cache
def load_bond_comparison():
    return json.loads((DATA_DIR / "bond_comparison.json").read_text())


@cache
def load_snapshot():
    document = json.loads((DATA_DIR / "snapshot.json").read_text())
    return {row["ticker"]: {**row, "source": "bundled_snapshot"} for row in document["prices"]}


def load_market_data():
    snapshot = load_snapshot()
    try:
        cached = json.loads(settings.MARKET_DATA_CACHE.read_text())
        age = date.today() - date.fromisoformat(cached["as_of"])
        if not timedelta(0) <= age <= CACHE_MAX_AGE:
            return snapshot
        live = {
            ticker: {**row, "source": "yfinance"}
            for ticker, row in cached["prices"].items()
            if ticker in snapshot and row["last_close_date"] >= snapshot[ticker]["last_close_date"]
        }
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return snapshot
    return {**snapshot, **live}


def calculate_metrics(close, adjusted):
    import pandas as pd

    prices = pd.DataFrame({"close": close, "adjusted": adjusted}).dropna().sort_index()
    prices = prices[prices["close"].between(0, math.inf, inclusive="neither")
                    & prices["adjusted"].between(0, math.inf, inclusive="neither")]
    if prices.empty:
        return None

    adjusted = prices["adjusted"]
    last = adjusted.index[-1]
    one_year_ago = last - pd.DateOffset(years=1)
    three_years_ago = last - pd.DateOffset(years=3)

    def period_return(cutoff, years):
        history = adjusted.loc[:cutoff]
        if history.empty:
            return None
        change = (adjusted.iloc[-1] / history.iloc[-1]) ** (1 / years) - 1
        return round(float(change) * 100, 2)

    daily_returns = adjusted.pct_change().loc[one_year_ago:].dropna()
    volatility = daily_returns.std() * math.sqrt(252) * 100 if len(daily_returns) >= 60 else None
    three_year_prices = adjusted.loc[three_years_ago:]
    drawdown = (three_year_prices / three_year_prices.cummax() - 1).min() * 100

    return {
        "last_close": round(float(prices["close"].iloc[-1]), 4),
        "last_close_date": last.date().isoformat(),
        "return_1y_pct": period_return(one_year_ago, 1),
        "return_3y_annualised_pct": period_return(three_years_ago, 3),
        "volatility_1y_pct": round(float(volatility), 2) if volatility is not None else None,
        "max_drawdown_3y_pct": round(float(drawdown), 2) if len(three_year_prices) > 1 else None,
    }


def refresh_market_data(tickers, session_date):
    import yfinance as yf

    today = date.today()
    session = session_date.isoformat()
    history = yf.download(
        tickers, start=(session_date - timedelta(days=1110)).isoformat(),
        end=(session_date + timedelta(days=1)).isoformat(),
        interval="1d", auto_adjust=False, multi_level_index=True, threads=4, progress=False, timeout=7,
    )
    if history is None or history.empty:
        return 0

    prices = {}
    for ticker in tickers:
        if ("Close", ticker) in history and ("Adj Close", ticker) in history:
            metrics = calculate_metrics(history["Close", ticker], history["Adj Close", ticker])
            if metrics and metrics["last_close_date"] == session:
                prices[ticker] = {"ticker": ticker, **metrics}
    if not prices:
        return 0

    from .risk import write_risk_snapshot

    path = settings.MARKET_DATA_CACHE
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as temporary:
        temporary_path = Path(temporary.name)
        try:
            json.dump({"as_of": today.isoformat(), "prices": prices}, temporary, allow_nan=False)
            temporary.close()
            temporary_path.replace(path)
        finally:
            temporary_path.unlink(missing_ok=True)
    if len(prices) == len(tickers):
        write_risk_snapshot(history["Adj Close"][sorted(prices)], path.with_suffix(".risk.npz"))
    return len(prices)
