# Risk scoring decisions

The scorer measures **financial capacity** and **willingness to take risk** separately. The lower profile governs the result so the allocation respects both. ESMA’s suitability framework informed that principle. The weights, bands, caps, and allocations are design choices for this assessment. [ESMA Article 25](https://www.esma.europa.eu/publications-and-data/interactive-single-rulebook/mifid-ii/article-25-assessment-suitability-and)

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

Allocation v3.4 keeps the targets above. It screens every catalogue sleeve for a supported role and applies all customer restrictions. The equity budget follows the 31 August 2026 FTSE Global All Cap regional weights, with 61.91% US, 28.09% developed outside the US and 10% emerging. A combined international or global fund can cover missing regions. The cash target stays in the chosen currency if there is no eligible Treasury bill ETF. An unfillable stock or bond allocation prevents a recommendation. [Regional benchmark](https://www.vanguard.co.uk/professional/product/fund/equity/8618/ftse-global-all-cap-index-fund-gbp-inc?aaaa=2269b450-1c7e-11ec-9621-0242ac130002) · [Portfolio rules](../backend/assessments/portfolio.py)

Note preferences are separate from scoring. The [review](../backend/assessments/note_review.py) validates exact evidence and [allowed choices](../backend/assessments/sleeves.py). The form asks the customer to confirm before the [allocator](../backend/assessments/portfolio.py) filters by region, redistributes the equity target over the remaining supported regions, or restricts bonds to US Treasuries. US-only applies to each ETF’s catalogue region. Direct cash retains the base currency. Incompatible restrictions produce no portfolio. Gemini never provides tickers or weights.

### Why this many holdings?

The [sleeve policy](../backend/assessments/sleeves.py) classifies all 20 catalogue categories. Nine are core, eight require specific circumstances and three lack enough data. Only sukuk currently has a positive structured trigger among the eight. Seven specialist categories stay inactive until preference and suitability checks exist. No crypto explicitly rules out digital assets. Unrestricted results can therefore match no-crypto results. The result saves counts, selected tickers and reasons for each category.

Where possible, split the fixed-income budget equally between a broad aggregate bond role and a separate Treasury, inflation-linked or corporate bond role. The half limit is a product choice to stop one role taking the entire budget. Two equally funded roles are the simplest way to meet that limit. Underlying securities can overlap. Fewer feasible portfolios can raise minimum volatility, which is the cost of enforcing this diversification rule. Sharia-only has one eligible sukuk role.

All 57 US funds can compete across sizes and styles, including minimum volatility. Apply the same customer flags to every candidate. Single-country or sector funds cannot replace an entire region. The aggregate bond role includes core-plus and USD-hedged international funds. All Treasury and corporate maturities can compete in the second role. Cash-like funds must be ultrashort Treasury strategies. These are catalogue-specific policies. The unrestricted Balanced example admits 118 funds, with 57 × 9 × 8 × 10 × 30 × 4 = 4,924,800 one-per-role combinations evaluated in batches. Aggressive has no cash role. No instrument carries both ESG and Sharia flags, so that combination gets an explanation without relaxing the restrictions.

### Choosing funds

The [optimiser](../backend/assessments/optimisation.py) minimises portfolio variance wᵀΣw with nonnegative weights and exact role totals. The covariance matrix uses Ledoit–Wolf shrinkage estimated on standardised daily returns. Direct cash has zero modelled return and volatility. No reference portfolio sets a limit.

The equity allocation sets a fee priority p = (equity − 20) / (90 − 20), using the configured lowest and highest stock percentages. First solve for minimum variance with no fee cap and measure its weighted fee D. Compute C, the lowest feasible weighted fee, by choosing the cheapest fund per role. Then minimise variance subject to a weighted annual fee ceiling C + (1 − p)(D − C). Conservative allows the full fee premium for lower volatility. Aggressive requires the lowest fees and minimises volatility within those choices. Intermediate profiles interpolate. This is a product assumption about willingness to pay for defensive positioning. Risk tolerance alone does not establish a customer’s fee preferences. Even small fee savings can lead to higher volatility. No ETF names, past returns or overlap scores enter the profile rule.

Prefer one fund per role within the fee limit when volatility is within σ_min / √(2(T − 1)) of the fee-constrained minimum, allowing for rounding to basis points. T counts shared daily observations. This approximates one standard error for fixed weights under independent normal returns. We use it as a simplicity heuristic. Optimised weights and changing markets make it unsuitable as a confidence bound. Among qualifying simple mixes choose the lowest weighted fee, then lowest volatility. If none qualify or there are more than ten million combinations, start from the minimum-variance solution and try dropping small positions and refitting within that range. This can retain extra funds.

For the bundled Growth example, the fee ceiling is 0.05775% and the constrained minimum volatility is 8.61%. The seven-fund portfolio at 8.68% includes HDV and VB. The single-fund risk comparison ignores fees, so the result can show an increase in volatility for a split that helps meet the fee constraint. Sharia-only Growth reaches 15.50% with three funds and direct cash. Constraints can raise risk even at identical asset weights. Volatility cannot bound losses.

Report 252 times the mean daily portfolio return after selection. Historical covariance still involves estimation risk. Run `python manage.py check_holdout` from the backend to fit the first 348 observations and evaluate the last 252 at constant weights without trading costs. Growth training volatility was 8.92%, holdout volatility 8.19% and compounded holdout return 13.74%. The shorter training window selected HDV and VIG for Growth. The number of holdings depends on the sample. This single time split has been inspected during development and cannot validate future performance. [Estimation error](https://docs.mosek.com/portfolio-cookbook/estimationerror.html)

The bundled [risk matrix](../backend/assessments/data/risk.npz) uses Yahoo Finance adjusted daily closes for 232 symbols, with 600 common USD return dates from 24 July 2024 through 11 December 2026. Its dates are independent of the individual price cards. The existing yfinance worker updates the risk file after a complete refresh with at least 504 aligned returns. Partial downloads still update individual prices. [Risk estimation](../backend/assessments/risk.py)

## Market data and sources

Holdings use the recent on-disk Yahoo Finance cache where available and fall back to the bundled snapshot per fund. Django saves the original answers, score breakdown, caps, rule versions, portfolio, and market observations. Reopening a result reads those saved values. [Market-data code](../backend/assessments/market_data.py) · [Submission and result handlers](../backend/assessments/views.py)
