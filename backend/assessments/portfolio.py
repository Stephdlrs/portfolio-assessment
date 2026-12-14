from collections import defaultdict
from decimal import Decimal

from .market_data import load_market_data, load_universe
from .optimisation import optimise
from .risk import load_risk
from .sleeves import INACTIVE, PREFERENCES, bond_groups, decisions

ALLOCATION_VERSION = "3.4"
TARGETS = {
    "Conservative": (20, 65, 15),
    "Moderately conservative": (35, 55, 10),
    "Balanced": (60, 35, 5),
    "Growth": (75, 20, 5),
    "Aggressive": (90, 10, 0),
}

def fee_priority(profile):
    """Scale the equity target between the lowest and highest policy allocations."""
    equities = [mix[0] for mix in TARGETS.values()]
    return (TARGETS[profile][0] - min(equities)) / (max(equities) - min(equities))


# FTSE Global All Cap benchmark, 31 August 2026, expressed in equity basis points.
REGIONS = {"us": 6191, "developed": 2809, "emerging": 1000}
ROLES = {
    "us": "US stocks", "developed": "Developed markets outside the US",
    "emerging": "Emerging markets", "international": "Stocks outside the US",
    "global": "Global stocks", "aggregate_bonds": "Broad bonds",
    "treasuries": "US government bonds", "inflation_linked": "Inflation-linked bonds",
    "corporate_bonds": "Corporate bonds", "sukuk": "Sharia-compliant fixed income",
    "cash": "Short-term or floating-rate Treasuries",
}
OUTSIDE_MANDATE = INACTIVE


def portfolio_role(fund):
    sleeve, category = fund["sleeve"], fund["category"]
    if sleeve in OUTSIDE_MANDATE:
        return None
    if sleeve == "global_equity":
        if category == "Global Large-Stock Blend":
            return "global"
        if fund["region"] == "global_ex_us":
            return "international"
    if sleeve == "us_equity":
        return "us"
    if sleeve == "intl_developed_equity" and fund["region"] == "developed_ex_us":
        return "developed"
    if sleeve == "em_equity" and category == "Diversified Emerging Mkts":
        return "emerging"
    if sleeve == "aggregate_bonds" and category in {"Intermediate Core Bond", "Intermediate Core-Plus Bond", "Global Bond-USD Hedged"}:
        return sleeve
    if sleeve == "treasuries" and category in {"Short Government", "Intermediate Government", "Long Government"}:
        return sleeve
    if sleeve == "corporate_bonds" and category in {"Corporate Bond", "Short-Term Bond", "Long-Term Bond"}:
        return sleeve
    if sleeve in {"sukuk", "inflation_linked"}:
        return sleeve
    if sleeve == "cash" and category == "Ultrashort Bond":
        name = fund["name"].lower()
        if "treasury" in name or "t-bill" in name:
            return sleeve
    return None


def eligible(instrument, exclusions):
    return (
        ("no_crypto" not in exclusions or not instrument["crypto"])
        and ("sharia_only" not in exclusions or instrument["sharia_compliant"])
        and ("esg" not in exclusions or instrument["esg"])
    )


def equity_groups(pool, equity, preference=None):
    if preference in {"us_only", "us_stocks"}:
        return [(equity * 100, pool["us"])]
    if preference == "ex_us_stocks":
        if not (pool["developed"] and pool["emerging"]):
            return [(equity * 100, pool["international"])]
        emerging = round(equity * 100 * REGIONS["emerging"] / (REGIONS["developed"] + REGIONS["emerging"]))
        return [(equity * 100 - emerging, pool["developed"]), (emerging, pool["emerging"])]
    if preference == "developed_stocks":
        us = round(equity * 100 * REGIONS["us"] / (REGIONS["us"] + REGIONS["developed"]))
        return [(us, pool["us"]), (equity * 100 - us, pool["developed"])]

    # Exact regional coverage first, combined ex-US coverage second, global fund last.
    us = (equity * REGIONS["us"] + 50) // 100
    emerging = equity * REGIONS["emerging"] // 100
    foreign = equity * 100 - us
    if pool["us"] and pool["developed"] and pool["emerging"]:
        return [(us, pool["us"]), (foreign - emerging, pool["developed"]), (emerging, pool["emerging"])]
    if pool["us"] and pool["international"]:
        return [(us, pool["us"]), (foreign, pool["international"])]
    if pool["global"]:
        return [(equity * 100, pool["global"])]
    return [(us, pool["us"]), (foreign, pool["international"])]


def recommend_portfolio(profile, answers, *, risk_loader=None):
    catalog_date, catalog = load_universe()
    exclusions = answers["exclusions"]
    result = {
        "allocationVersion": ALLOCATION_VERSION, "catalogDate": catalog_date,
        "baseCurrency": answers["baseCurrency"], "sleeves": [],
        "unallocatedWeight": 100, "unavailableReason": None,
    }
    if answers["maximumAcceptableLoss"] == "zero":
        result["unavailableReason"] = "The ETFs in this catalog can lose value. An ETF allocation couldn’t meet your stated loss limit."
        return result

    if not any(eligible(f, exclusions) for f in catalog.values()):
        result["unavailableReason"] = (
            "No fund in this catalogue has both the ESG and Sharia-compliant flags. "
            "We kept both requirements in place." if {"sharia_only", "esg"}.issubset(exclusions)
            else "No fund in this catalogue matches all your selections."
        )
        return result

    preference = answers.get("marketPreference")
    treasuries = answers.get("bondPreference") == "treasuries"
    changes = [options[answers[field]] for field, options in PREFERENCES.items() if answers.get(field)]
    if changes:
        result["notePreference"] = ". ".join(changes) + "."

    market = load_market_data()
    pool = defaultdict(list)
    for fund in catalog.values():
        if preference == "us_only" and fund["region"] != "us":
            continue
        role = portfolio_role(fund)
        if role and eligible(fund, exclusions):
            pool[role].append(fund)
    equity, bonds, cash = TARGETS[profile]
    bond_budgets = ([(bonds * 100, pool["treasuries"])] if treasuries
                    else bond_groups(pool, bonds, exclusions))
    debt = [fund for _, funds in bond_budgets for fund in funds]
    bills = pool["cash"] if cash else []
    stocks = equity_groups(pool, equity, preference)
    groups = [*stocks, *bond_budgets]
    if cash and bills:
        groups.append((cash * 100, bills))

    snapshot = (risk_loader or load_risk)()
    weights = {}
    if snapshot and all(funds for _, funds in groups):
        measured = set(snapshot.tickers)
        candidates = []
        for target, funds in groups:
            pairs = sorted((f["ticker"], f["expense_ratio_pct"]) for f in funds
                           if f["ticker"] in measured and f["expense_ratio_pct"] is not None)
            candidates.append((target, tuple(pairs)))
        if all(pairs for _, pairs in candidates):
            try:
                weights, risk = optimise(snapshot, candidates, fee_priority(profile))
            except (ValueError, KeyError, ArithmeticError):
                result["unavailableReason"] = "We couldn’t verify the portfolio risk calculation."
                return result
            considered = [(target, [catalog[t] for t, _ in pairs]) for target, pairs in candidates]
            result["risk"] = risk.copy()
            swap_reasons = result["risk"].pop("comparisons")

    if changes and any(not funds for _, funds in groups):
        result["unavailableReason"] = (
            "Your note and exclusions leave no eligible funds for part of your allocation. "
            "We kept your restrictions in place."
        )
        return result
    if not weights:
        result["unavailableReason"] = (
            "No complete mix matches all your preferences." if any(not funds for _, funds in groups)
            else "Aligned market history is unavailable. We couldn’t estimate the risk of the mix."
        )
        return result

    result["coverage"] = {
        "equityRegions": len(stocks),
        "funds": len(catalog), "sleeves": len({f["sleeve"] for f in catalog.values()}),
        "candidateTickers": [t for _, pairs in candidates for t, _ in pairs],
        "available": {role: len(funds) for role, funds in pool.items() if funds},
        "decisions": decisions(catalog, exclusions, considered, weights, cash),
        "bondGroups": len(bond_budgets),
        "requiredGroups": len(groups),
    }

    by_ticker = dict(zip(snapshot.tickers, snapshot.annual_means))

    initial = Decimal(answers["initialInvestment"])

    def sleeve(key, label, target, funds):
        holdings = []
        for fund in funds:
            ticker = fund["ticker"]
            if ticker not in weights:
                continue
            role = portfolio_role(fund)
            holding = {
                "ticker": ticker, "name": fund["name"], "weight": weights[ticker] / 100,
                "amount": str(initial * weights[ticker] / 10000),
                "currency": fund["currency"], "expenseRatio": fund["expense_ratio_pct"],
                "historicalMean": round(float(by_ticker[ticker]) * 100, 4),
                "role": ROLES[role], "market": market.get(ticker),
                "reason": swap_reasons[ticker][0], "selectionSummary": swap_reasons[ticker][1],
            }
            if role == "us":
                holding["strategy"] = fund["category"]
            holdings.append(holding)
        allocated = sum(weights.get(f["ticker"], 0) for f in funds)
        return {"key": key, "label": label, "targetWeight": target, "holdings": holdings,
                "unallocatedWeight": (target * 100 - allocated) / 100}

    result["sleeves"] = [
        sleeve("equity", "Stocks", equity, [f for _, funds in stocks for f in funds]),
        sleeve("fixed_income", "Fixed income", bonds, debt),
        sleeve("cash_like", "Cash-like", cash, bills),
    ]
    if cash and not bills:
        result["sleeves"][2].update(label="Cash", unallocatedWeight=0, cashHeld={
            "weight": cash, "amount": str(initial * cash / 100),
            "reason": "No eligible cash-like ETF matches your selections. This portion stays in your base currency.",
        })
    result["unallocatedWeight"] = round(sum(s["unallocatedWeight"] for s in result["sleeves"]), 2)
    if result["unallocatedWeight"] == 100:
        result["unavailableReason"] = "No ETFs in the catalog match all your selected preferences for this allocation."
    return result
