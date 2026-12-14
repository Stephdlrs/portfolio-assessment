import json
from io import BytesIO
from unittest.mock import patch
from uuid import uuid4

from django.test import TestCase, override_settings

from .models import Assessment
from .tests import HIGH_RISK_ANSWERS


@override_settings(GEMINI_API_KEY="test-key")
@patch("assessments.note_review.urlopen")
class NoteReviewTests(TestCase):
    url = "/api/assessments/note-review/"
    note = "I’ll need half this investment next year for a house deposit."

    def review(self):
        answers = {**HIGH_RISK_ANSWERS, "additionalCircumstances": self.note}
        return self.client.post(self.url, {"answers": answers}, content_type="application/json")

    def submit(self, **changes):
        answers = {**HIGH_RISK_ANSWERS, "additionalCircumstances": self.note, **changes}
        response = self.client.post("/api/assessments/", {
            "submissionId": str(uuid4()), "answers": answers,
        }, content_type="application/json")
        self.assertEqual(response.status_code, 201)
        return Assessment.objects.get(pk=response.json()["id"])

    @override_settings(GEMINI_API_KEY="")
    def test_without_key_the_note_is_saved_without_a_check(self, provider):
        self.assertEqual(self.client.get(self.url).json(), {"enabled": False})
        self.assertEqual(self.review().json(), {"suggestions": []})
        saved = self.submit()
        self.assertEqual(saved.answers["additionalCircumstances"], self.note)
        self.assertEqual(saved.result["profile"], "Aggressive")
        provider.assert_not_called()

    def test_only_the_confirmed_answer_changes_scoring(self, provider):
        suggestion = {"field": "withdrawalExpectation", "proposedValue": "yes", "evidence": self.note}
        choice = {"finish_reason": "stop", "message": {"content": json.dumps({"suggestions": [suggestion]})}}
        provider.return_value = BytesIO(json.dumps({"choices": [choice]}).encode())
        self.assertEqual(self.client.get(self.url).json(), {"enabled": True})
        self.assertEqual(self.review().json(), {"suggestions": [suggestion]})
        self.assertFalse(Assessment.objects.exists())
        kept = self.submit()
        changed = self.submit(withdrawalExpectation="yes")
        self.assertEqual(kept.result["profile"], "Aggressive")
        self.assertEqual(changed.result["profile"], "Moderately conservative")
        self.assertEqual(changed.answers["additionalCircumstances"], self.note)
        request = provider.call_args.args[0]
        self.assertEqual(request.get_header("Authorization"), "Bearer test-key")
        sent = json.loads(json.loads(request.data)["messages"][1]["content"])
        self.assertNotIn("birthYear", sent["answers"])
        self.assertNotIn("initialInvestment", sent["answers"])
        self.assertEqual(provider.call_count, 1)

    def test_invalid_suggestion_and_timeout_leave_submission_available(self, provider):
        for field, value, evidence in [
            ("withdrawalExpectation", "yes", "Invented quote"),
            ("withdrawalExpectation", "maybe", self.note),
            ("birthYear", "1980", self.note),
            ("withdrawalExpectation", "no", self.note),
        ]:
            with self.subTest(field=field, value=value, evidence=evidence):
                suggestion = {"field": field, "proposedValue": value, "evidence": evidence}
                choice = {"finish_reason": "stop", "message": {"content": json.dumps({"suggestions": [suggestion]})}}
                provider.return_value = BytesIO(json.dumps({"choices": [choice]}).encode())
                self.assertEqual(self.review().status_code, 503)
        provider.side_effect = TimeoutError
        self.assertEqual(self.review().status_code, 503)
        self.assertEqual(self.submit().answers["additionalCircumstances"], self.note)

    def test_only_confirmed_us_preference_changes_portfolio(self, provider):
        from .market_data import load_universe
        self.note = "I only want US-based ETFs."
        suggestion = {"field": "marketPreference", "proposedValue": "us_only", "evidence": self.note}
        choice = {"finish_reason": "stop", "message": {"content": json.dumps({"suggestions": [suggestion]})}}
        provider.return_value = BytesIO(json.dumps({"choices": [choice]}).encode())
        item, = self.review().json()["suggestions"]
        self.assertIn("US-only exposure", item["description"])
        kept = self.submit()
        changed = self.submit(marketPreference=item["proposedValue"])
        self.assertEqual(kept.result["profile"], changed.result["profile"])
        self.assertNotIn("notePreference", kept.result["portfolio"])
        portfolio = changed.result["portfolio"]
        self.assertIn("US-only", portfolio["notePreference"])
        _, catalog = load_universe()
        self.assertTrue(all(catalog[t]["region"] == "us" for t in portfolio["coverage"]["candidateTickers"]))
        self.assertEqual(portfolio["unallocatedWeight"], 0)
        self.assertEqual(provider.call_count, 1)

    def test_restricted_roles_and_conflicts(self, provider):
        from .market_data import load_universe
        _, catalog = load_universe()
        self.note = "Only developed-market stocks and only US Treasuries for bonds."
        saved = self.submit(marketPreference="developed_stocks", bondPreference="treasuries")
        stocks, bonds, _ = saved.result["portfolio"]["sleeves"]
        self.assertTrue(all(catalog[h["ticker"]]["region"] in {"us", "developed_ex_us"}
                            for h in stocks["holdings"]))
        self.assertTrue(all(catalog[h["ticker"]]["sleeve"] == "treasuries" for h in bonds["holdings"]))
        self.assertEqual(sum(h["weight"] for h in bonds["holdings"]), 10)
        conflict = self.submit(exclusions=["sharia_only"], bondPreference="treasuries")
        self.assertFalse(conflict.result["portfolio"]["sleeves"])
        self.assertIn("restrictions", conflict.result["portfolio"]["unavailableReason"])
        provider.assert_not_called()

    def test_equity_only_preferences_preserve_targets(self, provider):
        from .market_data import load_universe
        _, catalog = load_universe()
        for preference, regions in (("us_stocks", {"us"}), ("ex_us_stocks", {"developed_ex_us", "emerging"})):
            self.note = "Only US stocks" if preference == "us_stocks" else "Avoid US stocks"
            result = self.submit(marketPreference=preference).result["portfolio"]
            stocks = result["sleeves"][0]["holdings"]
            self.assertEqual({catalog[h["ticker"]]["region"] for h in stocks}, regions)
            self.assertAlmostEqual(sum(h["weight"] for h in stocks), 90)

    def test_unknown_or_noteless_preference_is_rejected(self, provider):
        for value, text in (("VTI", "VTI only"), ("us_only", "")):
            response = self.client.post("/api/assessments/", {
                "submissionId": str(uuid4()), "answers": {**HIGH_RISK_ANSWERS,
                    "additionalCircumstances": text, "marketPreference": value},
            }, content_type="application/json")
            self.assertEqual(response.status_code, 422)
        provider.assert_not_called()

    def test_exact_us_request_when_model_returns_no_change(self, provider):
        for note, expected in [
            ("I only want to invest in US-based ETFs.", ["us_only"]),
            ("I do not want only US-based ETFs.", []),
            ("Only US ETFs if the fees are zero.", []),
        ]:
            self.note = note
            choice = {"finish_reason": "stop", "message": {"content": '{"suggestions":[]}'}}
            provider.return_value = BytesIO(json.dumps({"choices": [choice]}).encode())
            self.assertEqual([s["proposedValue"] for s in self.review().json()["suggestions"]], expected)
