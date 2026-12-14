"""Portfolio roles and confirmed preferences. No free text is interpreted here."""
from collections import Counter

# Shared allowlist for intake validation, Gemini suggestions and saved explanations.
PREFERENCES = {
    "marketPreference": {
        "us_only": "US-only exposure across all ETF holdings",
        "us_stocks": "US companies only for the stock allocation",
        "ex_us_stocks": "Stocks outside the US only",
        "developed_stocks": "US and other developed-market stocks only",
    },
    "bondPreference": {"treasuries": "US Treasuries only for the bond allocation"},
}

CORE = {
    "us_equity": "US stocks", "intl_developed_equity": "Developed markets",
    "em_equity": "Emerging markets", "global_equity": "Global stocks",
    "aggregate_bonds": "Aggregate bonds", "treasuries": "Treasuries",
    "inflation_linked": "Inflation-linked bonds", "corporate_bonds": "Corporate bonds",
    "cash": "Cash-like funds",
}
CONDITIONAL = {
    "sukuk": ("Sukuk", "Reserved for Sharia-only portfolios."),
    "high_yield": ("High yield", "Requires a specific higher-risk credit preference."),
    "em_bonds": ("Emerging market bonds", "Requires an emerging debt preference."),
    "sector_equity": ("Sector stocks", "Requires a confirmed sector preference."),
    "real_estate": ("Real estate", "Requires a dedicated property preference."),
    "gold": ("Gold", "Requires a dedicated gold preference."),
    "commodities": ("Commodities", "Requires a dedicated commodity preference."),
    "crypto": ("Crypto", "Requires explicit interest and a digital asset suitability check."),
}
UNSUPPORTED = {
    "municipal_bonds": ("Municipal bonds", "The questionnaire lacks tax information."),
    "multi_asset": ("Multi-asset funds", "The catalogue lacks underlying weights needed to avoid double counting."),
    "alternatives": ("Alternatives", "The strategies lack comparable exposure data."),
}
# Only Sharia has a dedicated positive preference in the current intake.
INACTIVE = {k: reason for k, (_, reason) in {**CONDITIONAL, **UNSUPPORTED}.items() if k != "sukuk"}


def bond_groups(pool, bonds, exclusions):
    """A broad core and a distinct complement. Never fill missing roles with duplicates."""
    if "sharia_only" in exclusions:
        return [(bonds * 100, pool["sukuk"])]
    core = pool["aggregate_bonds"]
    complement = pool["treasuries"] + pool["inflation_linked"] + pool["corporate_bonds"]
    if core and complement:
        return [(bonds * 50, core), (bonds * 50, complement)]
    return [(bonds * 100, core or complement)]


def decisions(catalog, exclusions, groups, weights, cash):
    candidates = Counter(f["sleeve"] for _, funds in groups for f in funds)
    selected = Counter(catalog[t]["sleeve"] for t in weights)
    totals = Counter(f["sleeve"] for f in catalog.values())
    rows = []
    for key, total in sorted(totals.items()):
        if key in CORE:
            label, policy, reason = CORE[key], "Core", "No eligible match for this role."
        elif key in CONDITIONAL:
            label, reason = CONDITIONAL[key]
            policy = "Conditional"
        else:
            label, reason = UNSUPPORTED.get(key, (key, "No supported investment role."))
            policy = "Unsupported"
        if selected[key]:
            reason = ", ".join(sorted(t for t in weights if catalog[t]["sleeve"] == key))
        elif candidates[key]:
            reason = "Considered but not selected for this mix."
        elif key == "crypto" and "no_crypto" in exclusions:
            reason = "Excluded by your no-crypto preference."
        elif key == "global_equity":
            reason = "Reserved for gaps in regional stock coverage."
        elif key == "cash" and not cash:
            reason = "This profile has no cash target."
        rows.append(dict(key=key, label=label, policy=policy, total=total,
                         candidates=candidates[key], selected=selected[key], reason=reason))
    return sorted(rows, key=lambda r: (not r["selected"], not r["candidates"], r["policy"], r["label"]))
