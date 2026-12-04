import json
from datetime import date
from unittest.mock import patch
from uuid import uuid4

from django.db import DatabaseError, transaction
from django.test import SimpleTestCase, TestCase, override_settings

from .models import Assessment
from .scoring import Profile, assess, profile_for_score


HIGH_RISK_ANSWERS = {
    "birthYear": "1985",
    "investmentHorizon": "10_plus",
    "initialInvestment": "10000.50",
    "monthlyContribution": "0",
    "emergencyFund": "6_plus",
    "incomeStability": "salaried",
    "shareOfLiquidNetWorth": "under_10",
    "withdrawalExpectation": "no",
    "primaryGoal": "aggressive_growth",
    "investmentExperience": "derivatives_or_leverage",
    "reactionToDrop": "buy_more",
    "maximumAcceptableLoss": "minus_30_or_more",
    "portfolioPreference": "C",
    "baseCurrency": "USD",
    "exclusions": ["none"],
}


class AssessmentHistoryTests(TestCase):
    @override_settings(LOCAL_ASSESSMENT_HISTORY=True)
    def test_history_includes_existing_results_newest_first_with_summary_fields_only(self):
        older = Assessment.objects.create(
            submission_id=uuid4(), answers=HIGH_RISK_ANSWERS, result={"profile": "Balanced"},
        )
        newer = Assessment.objects.create(
            submission_id=uuid4(), answers=HIGH_RISK_ANSWERS,
            result={"profile": "Growth", "portfolio": {"sleeves": []}},
        )

        response = self.client.get("/api/assessments/history/")

        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response.headers["Cache-Control"])
        entries = response.json()["assessments"]
        self.assertEqual([entry["id"] for entry in entries], [str(newer.id), str(older.id)])
        self.assertEqual([entry["profile"] for entry in entries], ["Growth", "Balanced"])
        self.assertTrue(all(set(entry) == {"id", "createdAt", "profile"} for entry in entries))

    @override_settings(LOCAL_ASSESSMENT_HISTORY=False)
    def test_history_is_unavailable_when_local_listing_is_disabled(self):
        self.assertEqual(self.client.get("/api/assessments/history/").status_code, 404)


class ScoringTests(SimpleTestCase):
    def test_profile_band_boundaries(self):
        for lower, upper, profile in (
            (0, 5, Profile.CONSERVATIVE),
            (6, 11, Profile.MODERATELY_CONSERVATIVE),
            (12, 17, Profile.BALANCED),
            (18, 23, Profile.GROWTH),
            (24, 30, Profile.AGGRESSIVE),
        ):
            with self.subTest(profile=profile):
                self.assertEqual(profile_for_score(lower), profile)
                self.assertEqual(profile_for_score(upper), profile)

    def test_high_capacity_and_high_tolerance_can_reach_aggressive(self):
        result = assess(HIGH_RISK_ANSWERS)
        for dimension in ("capacity", "tolerance"):
            self.assertEqual(result[dimension]["score"], 30)
            self.assertEqual(result[dimension]["rawProfile"], "Aggressive")
            self.assertEqual(result[dimension]["caps"], [])
        self.assertEqual(result["profile"], "Aggressive")
        self.assertIn("same risk level", result["explanation"])

    def test_each_cap_can_override_an_otherwise_high_score(self):
        for dimension, field, answer, score, raw_profile, capped_profile in (
            ("capacity", "investmentHorizon", "under_2", 18, "Growth", "Conservative"),
            ("capacity", "withdrawalExpectation", "yes", 30, "Aggressive", "Moderately conservative"),
            ("tolerance", "maximumAcceptableLoss", "zero", 21, "Growth", "Conservative"),
            ("tolerance", "maximumAcceptableLoss", "minus_5", 24, "Aggressive", "Moderately conservative"),
            ("tolerance", "reactionToDrop", "sell_everything", 21, "Growth", "Conservative"),
        ):
            with self.subTest(field=field, answer=answer):
                result = assess({**HIGH_RISK_ANSWERS, field: answer})
                self.assertEqual(result[dimension]["score"], score)
                self.assertEqual(result[dimension]["rawProfile"], raw_profile)
                self.assertEqual(result[dimension]["profile"], capped_profile)
                self.assertEqual(result[dimension]["caps"][0]["field"], field)
                self.assertEqual(result["profile"], capped_profile)

    def test_interview_case_high_capacity_does_not_override_sell_everything(self):
        result = assess({**HIGH_RISK_ANSWERS, "reactionToDrop": "sell_everything"})
        self.assertEqual(result["capacity"]["profile"], "Aggressive")
        self.assertEqual(result["tolerance"]["profile"], "Conservative")
        self.assertIn("Your comfort with losses set the final profile", result["explanation"])
        self.assertIn("sell everything", result["tolerance"]["caps"][0]["reason"])

    def test_capacity_can_decide_the_outcome_without_a_cap(self):
        result = assess({
            **HIGH_RISK_ANSWERS,
            "investmentHorizon": "5_to_10",
            "emergencyFund": "none",
            "shareOfLiquidNetWorth": "10_to_25",
            "incomeStability": "variable",
        })
        self.assertEqual(result["capacity"]["score"], 14)
        self.assertEqual(result["capacity"]["caps"], [])
        self.assertEqual(result["tolerance"]["score"], 30)
        self.assertEqual(result["profile"], "Balanced")
        self.assertIn("finances set the final profile", result["explanation"])

    def test_multiple_caps_take_the_strictest_limit(self):
        result = assess({
            **HIGH_RISK_ANSWERS,
            "investmentHorizon": "under_2",
            "withdrawalExpectation": "yes",
            "maximumAcceptableLoss": "minus_5",
            "reactionToDrop": "sell_everything",
        })
        for dimension in ("capacity", "tolerance"):
            self.assertEqual(result[dimension]["profile"], "Conservative")
            self.assertCountEqual(
                [cap["profile"] for cap in result[dimension]["caps"]],
                ["Conservative", "Moderately conservative"],
            )
        self.assertEqual(result["profile"], "Conservative")

    def test_cap_cannot_raise_a_low_raw_profile(self):
        result = assess({
            **HIGH_RISK_ANSWERS,
            "investmentHorizon": "2_to_5",
            "emergencyFund": "none",
            "shareOfLiquidNetWorth": "over_50",
            "incomeStability": "no_earned_income",
            "withdrawalExpectation": "yes",
        })
        self.assertEqual(result["capacity"]["score"], 5)
        self.assertEqual(result["profile"], "Conservative")

    def test_breakdown_explains_the_weighted_points(self):
        result = assess({**HIGH_RISK_ANSWERS, "portfolioPreference": "B"})
        portfolio = next(row for row in result["tolerance"]["breakdown"] if row["field"] == "portfolioPreference")
        self.assertEqual((portfolio["points"], portfolio["weight"], portfolio["awarded"]), (1, 1, 1))
        self.assertEqual(result["tolerance"]["score"], 28)
        for dimension in ("capacity", "tolerance"):
            breakdown = result[dimension]["breakdown"]
            self.assertEqual(sum(row["awarded"] for row in breakdown), result[dimension]["score"])
            self.assertEqual(sum(row["available"] for row in breakdown), 30)

    def test_unscored_fields_do_not_change_result(self):
        changed = {
            **HIGH_RISK_ANSWERS,
            "birthYear": "1970",
            "initialInvestment": "200000",
            "monthlyContribution": "300",
            "baseCurrency": "EUR",
            "exclusions": ["sharia_only", "no_crypto"],
            "additionalCircumstances": "A note to consider later.",
        }
        self.assertEqual(assess(changed), assess(HIGH_RISK_ANSWERS))


class AssessmentApiTests(TestCase):
    def setUp(self):
        self.submission_id = uuid4()

    def submit(self, answers):
        return self.client.post("/api/assessments/", {
            "submissionId": str(self.submission_id), "answers": answers,
        }, content_type="application/json")

    def test_save_and_reopen_exact_result_without_rescoring(self):
        answers = {**HIGH_RISK_ANSWERS, "reactionToDrop": "sell_everything"}
        response = self.submit(answers)
        self.assertEqual(response.status_code, 201)
        assessment = Assessment.objects.get(pk=response.json()["id"])
        self.assertEqual(assessment.answers["birthYear"], 1985)
        self.assertEqual(assessment.answers["initialInvestment"], "10000.50")
        self.assertEqual(assessment.answers["monthlyContribution"], "0")
        self.assertEqual(assessment.answers["additionalCircumstances"], "")
        self.assertEqual(assessment.result["scoringVersion"], "1.1")

        with patch("assessments.views.assess", side_effect=AssertionError("Unexpected recalculation")):
            saved = self.client.get(f"/api/assessments/{assessment.id}/")
            repeat = self.submit(answers)

        self.assertEqual(saved.status_code, 200)
        self.assertIn("no-store", saved.headers["Cache-Control"])
        self.assertEqual(saved.json()["result"], assessment.result)
        self.assertNotIn("answers", saved.json())
        self.assertEqual(repeat.status_code, 200)
        self.assertEqual(repeat.json(), response.json())
        self.assertEqual(Assessment.objects.count(), 1)

    def test_changed_answers_require_a_new_submission(self):
        original = self.submit(HIGH_RISK_ANSWERS).json()["id"]
        changed = {**HIGH_RISK_ANSWERS, "withdrawalExpectation": "yes"}
        self.assertEqual(self.submit(changed).status_code, 409)
        self.submission_id = uuid4()
        self.assertEqual(self.submit(changed).status_code, 201)
        self.assertEqual(Assessment.objects.get(pk=original).result["profile"], "Aggressive")
        self.assertEqual(Assessment.objects.count(), 2)

    def test_invalid_answers_return_field_errors_and_save_nothing(self):
        invalid = {
            **HIGH_RISK_ANSWERS,
            "birthYear": str(date.today().year + 1),
            "initialInvestment": "0",
            "monthlyContribution": "-1",
            "portfolioPreference": "D",
            "exclusions": ["none", "esg"],
        }
        del invalid["emergencyFund"]
        response = self.submit(invalid)
        self.assertEqual(response.status_code, 422)
        self.assertEqual(set(response.json()["fields"]), {
            "birthYear", "initialInvestment", "monthlyContribution", "portfolioPreference", "exclusions", "emergencyFund",
        })
        self.assertFalse(Assessment.objects.exists())

    def test_malformed_submission_and_unknown_receipt(self):
        invalid = self.client.post("/api/assessments/", data="{", content_type="application/json")
        invalid_id = self.client.post("/api/assessments/", json.dumps({"answers": {}}), content_type="application/json")
        self.assertEqual(invalid.status_code, 400)
        self.assertEqual(invalid_id.status_code, 400)
        self.assertEqual(self.client.get(f"/api/assessments/{uuid4()}/").status_code, 404)

    def test_completed_record_cannot_be_updated_or_deleted(self):
        assessment_id = self.submit(HIGH_RISK_ANSWERS).json()["id"]
        saved = Assessment.objects.filter(pk=assessment_id)
        with self.assertRaisesMessage(DatabaseError, "Completed assessments are immutable"), transaction.atomic():
            saved.update(result={})
        with self.assertRaisesMessage(DatabaseError, "Completed assessments are immutable"), transaction.atomic():
            saved.delete()
        self.assertEqual(saved.get().result["profile"], "Aggressive")
