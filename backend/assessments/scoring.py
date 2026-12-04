from dataclasses import dataclass
from enum import IntEnum


SCORING_VERSION = "1.1"
MAX_SCORE = 30


class Profile(IntEnum):
    CONSERVATIVE = 0
    MODERATELY_CONSERVATIVE = 1
    BALANCED = 2
    GROWTH = 3
    AGGRESSIVE = 4

    @property
    def label(self):
        return self.name.replace("_", " ").capitalize()


# Inclusive upper bounds. Each dimension uses the same five bands.
BANDS = (
    (5, Profile.CONSERVATIVE),
    (11, Profile.MODERATELY_CONSERVATIVE),
    (17, Profile.BALANCED),
    (23, Profile.GROWTH),
    (MAX_SCORE, Profile.AGGRESSIVE),
)


@dataclass(frozen=True)
class Question:
    key: str
    label: str
    weight: int
    points: dict[str, int]


CAPACITY_QUESTIONS = (
    Question("investmentHorizon", "Investment horizon", 4, {
        "under_2": 0, "2_to_5": 1, "5_to_10": 2, "10_plus": 3,
    }),
    Question("emergencyFund", "Emergency fund", 3, {
        "none": 0, "under_3": 1, "3_to_6": 2, "6_plus": 3,
    }),
    Question("shareOfLiquidNetWorth", "Share of liquid net worth", 2, {
        "under_10": 3, "10_to_25": 2, "25_to_50": 1, "over_50": 0,
    }),
    Question("incomeStability", "Income stability", 1, {
        "salaried": 3, "variable": 2, "self_employed": 2, "no_earned_income": 1,
    }),
)

TOLERANCE_QUESTIONS = (
    Question("reactionToDrop", "Reaction to a 20% drop", 3, {
        "sell_everything": 0, "sell_some": 1, "hold": 2, "buy_more": 3,
    }),
    Question("maximumAcceptableLoss", "Maximum acceptable one-year loss", 3, {
        "zero": 0, "minus_5": 1, "minus_15": 2, "minus_30_or_more": 3,
    }),
    Question("primaryGoal", "Primary investment goal", 2, {
        "capital_preservation": 0, "income": 1, "balanced_growth": 2, "aggressive_growth": 3,
    }),
    Question("portfolioPreference", "Historical portfolio preference", 1, {"A": 0, "B": 1, "C": 3}),
    Question("investmentExperience", "Investment experience", 1, {
        "none": 0, "funds_only": 1, "stocks_and_etfs": 2, "derivatives_or_leverage": 3,
    }),
)


@dataclass(frozen=True)
class Cap:
    key: str
    answer: str
    profile: Profile
    reason: str


CAPACITY_CAPS = (
    Cap("investmentHorizon", "under_2", Profile.CONSERVATIVE,
        "You plan to invest for under two years, which gives you less time to ride out a downturn."),
    Cap("withdrawalExpectation", "yes", Profile.MODERATELY_CONSERVATIVE,
        "You expect to withdraw more than a quarter of this investment within three years."),
)

TOLERANCE_CAPS = (
    Cap("primaryGoal", "capital_preservation", Profile.CONSERVATIVE,
        "Preserving capital is your primary goal, so your profile is capped at Conservative. Even this portfolio can lose value."),
    Cap("maximumAcceptableLoss", "zero", Profile.CONSERVATIVE,
        "You said you could accept no loss over a year."),
    Cap("maximumAcceptableLoss", "minus_5", Profile.MODERATELY_CONSERVATIVE,
        "You said the most you could accept losing in a year was 5%."),
    Cap("reactionToDrop", "sell_everything", Profile.CONSERVATIVE,
        "You said you would sell everything if your investments fell 20% in three months."),
)


def profile_for_score(score):
    return next(profile for upper_bound, profile in BANDS if score <= upper_bound)


def score_dimension(answers, questions, caps):
    breakdown = []
    for question in questions:
        points = question.points[answers[question.key]]
        breakdown.append({
            "field": question.key,
            "label": question.label,
            "points": points,
            "weight": question.weight,
            "awarded": points * question.weight,
            "available": max(question.points.values()) * question.weight,
        })

    score = sum(item["awarded"] for item in breakdown)
    raw_profile = profile_for_score(score)
    triggered = [cap for cap in caps if answers[cap.key] == cap.answer]
    profile = min([raw_profile, *(cap.profile for cap in triggered)])
    return profile, {
        "score": score,
        "maxScore": MAX_SCORE,
        "rawProfile": raw_profile.label,
        "profile": profile.label,
        "breakdown": breakdown,
        "caps": [
            {"field": cap.key, "profile": cap.profile.label, "reason": cap.reason}
            for cap in triggered
        ],
    }


def assess(answers):
    capacity_profile, capacity = score_dimension(answers, CAPACITY_QUESTIONS, CAPACITY_CAPS)
    tolerance_profile, tolerance = score_dimension(answers, TOLERANCE_QUESTIONS, TOLERANCE_CAPS)

    if capacity_profile < tolerance_profile:
        explanation = "Your finances set the final profile because they support a lower level of risk than you feel comfortable taking."
    elif tolerance_profile < capacity_profile:
        explanation = "Your comfort with losses set the final profile because it points to a lower level of risk than your finances could support."
    else:
        explanation = "Your financial circumstances and your comfort with losses point to the same risk level."

    return {
        "scoringVersion": SCORING_VERSION,
        "profile": min(capacity_profile, tolerance_profile).label,
        "explanation": explanation,
        "capacity": capacity,
        "tolerance": tolerance,
    }
