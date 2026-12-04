# Risk scoring decisions

The scorer measures **financial capacity** and **willingness to take risk** separately. The lower profile governs the result so the allocation respects both. ESMA’s suitability framework informed that principle. The weights, bands, caps, and allocations are design choices for the take-home and would need calibration before production use. [ESMA Article 25](https://www.esma.europa.eu/publications-and-data/interactive-single-rulebook/mifid-ii/article-25-assessment-suitability-and)

## How an answer becomes a profile

Each scored answer earns 0–3 points before weighting. Each dimension has a maximum of 30. Horizon and cash reserves carry the most weight on capacity because they indicate how long a customer can ride out losses. Stated loss limits and reactions to a drop carry the most weight on tolerance because they ask directly about downside. [Scoring code](../backend/assessments/scoring.py)

| Capacity factor | Weight | Tolerance factor | Weight |
|---|---:|---|---:|
| Investment horizon | 4 | Reaction to a 20% drop | 3 |
| Emergency fund | 3 | Maximum acceptable one-year loss | 3 |
| Share of liquid net worth | 2 | Primary goal | 2 |
| Income stability | 1 | Historical portfolio preference | 1 |
| | | Investment experience | 1 |

| Profile | Score before caps | Stocks / fixed income / cash-like |
|---|---:|---:|
| Conservative | 0–5 | 20% / 65% / 15% |
| Moderately conservative | 6–11 | 35% / 55% / 10% |
| Balanced | 12–17 | 60% / 35% / 5% |
| Growth | 18–23 | 75% / 20% / 5% |
| Aggressive | 24–30 | 90% / 10% / 0% |

Apply the strictest cap within each dimension, then take the lower profile.

- **Capacity:** A horizon under two years caps the profile at Conservative. An expected withdrawal of more than 25% within three years caps it at Moderately conservative.
- **Tolerance:** Capital preservation, a 0% loss limit, or selling everything after a 20% drop caps the profile at Conservative. A 5% loss limit caps it at Moderately conservative.

A customer with Aggressive capacity who would sell everything after a 20% drop receives Conservative. A customer who accepts zero loss receives a profile but no eligible ETF allocation. [Scoring tests](../backend/assessments/tests.py) · [Portfolio rules](../backend/assessments/portfolio.py)

Gemini can flag apparent conflicts in optional notes. The customer chooses which proposed edits to apply, and the scorer reads the final structured answers. ESMA’s guidance identifies asking customers to reconsider potentially inconsistent answers as a useful questionnaire practice. [ESMA suitability guidelines, paragraph 32](https://www.esma.europa.eu/sites/default/files/2023-04/ESMA35-43-3172_Guidelines_on_certain_aspects_of_the_MiFID_II_suitability_requirements.pdf#page=12)

## How the portfolio follows

The profile sets the target weights. The picker filters the ETF catalog by role and customer preferences, then compares fees. For core bonds it first prefers the target benchmark, then uses fees and comparable tracking and spread observations. If no eligible cash-like ETF exists, the cash target stays in the selected currency. Ineligible stock or bond sleeves remain unallocated. [Portfolio rules](../backend/assessments/portfolio.py) · [Dated bond comparisons](../backend/assessments/data/bond_comparison.json)

## Market data and sources

Holdings use the recent on-disk Yahoo Finance cache where available and fall back to the bundled snapshot per fund. Django saves the original answers, score breakdown, caps, rule versions, portfolio, and market observations. Reopening a result reads those saved values. [Market-data code](../backend/assessments/market_data.py) · [Submission and result handlers](../backend/assessments/views.py)
