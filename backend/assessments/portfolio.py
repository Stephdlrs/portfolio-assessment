from datetime import date
from decimal import Decimal

from .market_data import load_bond_comparison, load_market_data, load_universe


ALLOCATION_VERSION = "1.3"
CORE_BOND_BENCHMARK = "Bloomberg U.S. Aggregate Bond Index"
TARGETS = {
    "Conservative": (20, 65, 15),
    "Moderately conservative": (35, 55, 10),
    "Balanced": (60, 35, 5),
    "Growth": (75, 20, 5),
    "Aggressive": (90, 10, 0),
}

ROLE_REASONS = {
    "global_equity": "Spreads the stock portion across companies in the U.S. and overseas.",
    "us_equity": "Provides the U.S. portion of your stock exposure.",
    "international_equity": "Provides the portion of your stock exposure outside the U.S.",
    "core_bonds": "Spreads the bond portion across a broad mix of U.S. bonds.",
    "sukuk": "Provides exposure to sukuk, which fill the fixed income role under your Sharia preference.",
    "cash_like": "Holds very short-term U.S. Treasury bills for the cash-like portion. Its price can still move.",
}


def portfolio_role(fund):
    sleeve, category = fund["sleeve"], fund["category"]
    if sleeve == "global_equity":
        if category == "Global Large-Stock Blend" and fund["region"] == "global":
            return "global_equity"
        if fund["region"] == "global_ex_us" and category in {"Foreign Large Blend", "Foreign Large Growth"}:
            return "international_equity"
    if sleeve == "us_equity" and (category == "Large Blend" or fund["sharia_compliant"]):
        return "us_equity"
    if sleeve == "aggregate_bonds" and category == "Intermediate Core Bond":
        return "core_bonds"
    if sleeve == "sukuk":
        return "sukuk"
    if sleeve == "cash" and category == "Ultrashort Bond":
        name = fund["name"].lower()
        if ("treasury" in name or "t-bill" in name) and "3 month" in name:
            return "cash_like"
    return None


def eligible(instrument, exclusions):
    return (
        ("no_crypto" not in exclusions or not instrument["crypto"])
        and ("sharia_only" not in exclusions or instrument["sharia_compliant"])
        and ("esg" not in exclusions or instrument["esg"])
    )


def expense_order(instrument):
    fee = instrument["expense_ratio_pct"]
    return (float("inf") if fee is None else fee, instrument["ticker"])


def select_core_bond(candidates):
    if not candidates:
        return None, []

    comparison = load_bond_comparison()
    funds = {fund["ticker"]: fund for fund in candidates}
    benchmarks = {ticker: comparison.get(ticker, {}).get("benchmark") for ticker in funds}
    exact_matches = [ticker for ticker, benchmark in benchmarks.items() if benchmark == CORE_BOND_BENCHMARK]
    contenders = exact_matches or list(funds)
    lowest_fee = min(expense_order(funds[ticker])[0] for ticker in contenders)
    fee_ties = [ticker for ticker in contenders if expense_order(funds[ticker])[0] == lowest_fee]

    def comparable_data(metric, tickers):
        rows = {ticker: comparison.get(ticker, {}).get(metric) for ticker in tickers}
        dates = {row["as_of"] for row in rows.values() if row}
        return rows if all(rows.values()) and len(dates) == 1 else {}

    def spread_reason(rows, winner, alternative):
        winner_spread = rows[winner]["bps"]
        other_spread = rows[alternative]["bps"]
        observed = date.fromisoformat(rows[winner]["as_of"]).strftime("%d %b %Y")
        return (f"{winner} also had a narrower 30-day median bid–ask spread on {observed} "
                f"({winner_spread} vs {other_spread} basis points).")

    tracking = comparable_data("tracking", fee_ties)
    tracking_gaps = {
        ticker: abs(round((row["nav_return_pct"] - row["benchmark_return_pct"]) * 100))
        for ticker, row in tracking.items()
    }
    finalists = fee_ties
    if tracking_gaps:
        smallest_gap = min(tracking_gaps.values())
        finalists = [ticker for ticker in finalists if tracking_gaps[ticker] == smallest_gap]

    spreads = comparable_data("spread", finalists)
    winner = min(finalists, key=lambda ticker: (spreads[ticker]["bps"] if spreads else 0, ticker))
    fund = funds[winner]
    reasons = []
    if fund["expense_ratio_pct"] is None:
        return fund, reasons

    for ticker, alternative in sorted(funds.items()):
        if ticker == winner or alternative["expense_ratio_pct"] != fund["expense_ratio_pct"]:
            continue
        if ticker not in contenders:
            benchmark = benchmarks[ticker] or "an unverified benchmark"
            reasons.append(f"{winner} tracks the target {CORE_BOND_BENCHMARK}. {ticker} uses {benchmark}.")
        elif ticker not in finalists:
            ended = date.fromisoformat(tracking[winner]["as_of"]).strftime("%d %b %Y")
            reason = (
                f"{winner} tracked its benchmark more closely than {ticker} over three years to "
                f"{ended} ({tracking_gaps[winner]} vs {tracking_gaps[ticker]} basis points from the index per year, "
                "using rounded issuer returns)."
            )
            pair_spreads = comparable_data("spread", (winner, ticker))
            if pair_spreads and pair_spreads[winner]["bps"] < pair_spreads[ticker]["bps"]:
                reason += f" {spread_reason(pair_spreads, winner, ticker)}"
            reasons.append(reason)
        elif spreads and spreads[winner]["bps"] < spreads[ticker]["bps"]:
            reasons.append(f"{winner} and {ticker} tied on earlier criteria. {spread_reason(spreads, winner, ticker)}")
        else:
            reasons.append(f"The available comparisons left {winner} and {ticker} tied. Ticker order decided the pick.")
    return fund, reasons


def recommend_portfolio(profile, answers):
    catalog_date, catalog = load_universe()
    exclusions = answers["exclusions"]
    result = {
        "allocationVersion": ALLOCATION_VERSION,
        "catalogDate": catalog_date,
        "baseCurrency": answers["baseCurrency"],
        "sleeves": [],
        "unallocatedWeight": 100,
        "unavailableReason": None,
    }
    if answers["maximumAcceptableLoss"] == "zero":
        result["unavailableReason"] = "The ETFs in this catalog can lose value. An ETF allocation couldn’t meet your stated loss limit."
        return result

    market_data = load_market_data()

    candidates_by_role = {role: [] for role in ROLE_REASONS}
    for fund in catalog.values():
        role = portfolio_role(fund)
        if role and eligible(fund, exclusions):
            candidates_by_role[role].append(fund)

    def select(role, weight):
        candidates = candidates_by_role[role]
        reasons = []
        if role == "core_bonds":
            fund, reasons = select_core_bond(candidates)
        else:
            fund = min(candidates, key=expense_order, default=None)
        if fund is None:
            return []
        return [{
            "ticker": fund["ticker"],
            "name": fund["name"],
            "weight": weight,
            "currency": fund["currency"],
            "expenseRatio": fund["expense_ratio_pct"],
            "reason": ROLE_REASONS[role],
            "market": market_data.get(fund["ticker"]),
            **({"selectionReasons": reasons} if reasons else {}),
        }]

    equity, bonds, cash = TARGETS[profile]
    equity_holdings = select("global_equity", equity)
    if not equity_holdings:
        # Preserve U.S. and international coverage when no global fund qualifies.
        us_equity = equity * 60 // 100
        equity_holdings = select("us_equity", us_equity) + select("international_equity", equity - us_equity)

    result["sleeves"] = [
        {"key": "equity", "label": "Stocks", "targetWeight": equity, "holdings": equity_holdings},
        {"key": "fixed_income", "label": "Fixed income", "targetWeight": bonds,
         "holdings": select("sukuk" if "sharia_only" in exclusions else "core_bonds", bonds)},
        {"key": "cash_like", "label": "Cash-like", "targetWeight": cash,
         "holdings": select("cash_like", cash) if cash else []},
    ]
    for sleeve in result["sleeves"]:
        remainder = sleeve["targetWeight"] - sum(fund["weight"] for fund in sleeve["holdings"])
        if sleeve["key"] == "cash_like" and remainder:
            sleeve["label"] = "Cash"
            sleeve["cashHeld"] = {
                "weight": remainder,
                "amount": str(Decimal(answers["initialInvestment"]) * remainder / 100),
                "reason": "No cash-like ETF in the catalog matches your selections. Keeping this portion in cash preserves your target allocation.",
            }
            remainder = 0
        sleeve["unallocatedWeight"] = remainder
    result["unallocatedWeight"] = sum(sleeve["unallocatedWeight"] for sleeve in result["sleeves"])
    if result["unallocatedWeight"] == 100:
        result["unavailableReason"] = "No ETFs in the catalog match all your selected preferences for this allocation."
    return result
