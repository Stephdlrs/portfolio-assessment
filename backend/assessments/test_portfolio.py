import json
from copy import deepcopy
from datetime import date, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

import pandas as pd
from django.test import SimpleTestCase, TestCase, override_settings

from .market_data import calculate_metrics, load_bond_comparison, load_market_data, load_snapshot, refresh_market_data
from .market_schedule import claim_scheduled_refresh, latest_closed_session
from .models import Assessment
from .portfolio import TARGETS, recommend_portfolio
from .tests import HIGH_RISK_ANSWERS


class PortfolioTests(SimpleTestCase):
    def test_profiles_have_a_complete_target_with_core_etfs(self):
        for profile, weights in TARGETS.items():
            with self.subTest(profile=profile):
                portfolio = recommend_portfolio(profile, HIGH_RISK_ANSWERS)
                self.assertEqual(tuple(row["targetWeight"] for row in portfolio["sleeves"]), weights)
                holdings = [holding for row in portfolio["sleeves"] for holding in row["holdings"]]
                self.assertEqual([holding["ticker"] for holding in holdings], ["VT", "AGG", "SGOV"] if weights[2] else ["VT", "AGG"])
                self.assertEqual(sum(holding["weight"] for holding in holdings), 100)
                self.assertEqual(portfolio["unallocatedWeight"], 0)

    def test_global_equity_uses_an_alternative_from_the_catalog(self):
        from .market_data import load_universe

        catalog_date, catalog = load_universe()
        alternatives = {ticker: fund for ticker, fund in catalog.items() if ticker != "VT"}
        with patch("assessments.portfolio.load_universe", return_value=(catalog_date, alternatives)):
            portfolio = recommend_portfolio("Balanced", HIGH_RISK_ANSWERS)
        self.assertEqual(portfolio["sleeves"][0]["holdings"][0]["ticker"], "ACWI")

    def test_core_bond_explains_benchmark_and_tracking_decisions_at_equal_fees(self):
        portfolio = recommend_portfolio("Balanced", HIGH_RISK_ANSWERS)
        bond = portfolio["sleeves"][1]["holdings"][0]
        benchmark, tracking, spab = bond["selectionReasons"]
        self.assertIn("SPAB", spab)
        self.assertEqual(bond["ticker"], "AGG")
        self.assertIn("BND uses Bloomberg U.S. Aggregate Float Adjusted Index", benchmark)
        self.assertIn("more closely than SCHZ", tracking)
        self.assertIn("1 vs 4 basis points", tracking)

    def test_core_bond_can_pick_a_different_fund_and_skips_mismatched_spread_dates(self):
        comparison = deepcopy(load_bond_comparison())
        comparison["SCHZ"]["tracking"]["nav_return_pct"] = 4.06
        comparison["SCHZ"]["spread"]["bps"] = 1
        comparison["AGG"]["spread"]["bps"] = 2
        with patch("assessments.portfolio.load_bond_comparison", return_value=comparison):
            portfolio = recommend_portfolio("Balanced", HIGH_RISK_ANSWERS)
            bond = portfolio["sleeves"][1]["holdings"][0]
            self.assertEqual(bond["ticker"], "SCHZ")
            self.assertTrue(any("narrower 30-day median bid–ask spread" in reason for reason in bond["selectionReasons"]))

            comparison["SCHZ"]["spread"]["as_of"] = "2026-11-27"
            portfolio = recommend_portfolio("Balanced", HIGH_RISK_ANSWERS)
            bond = portfolio["sleeves"][1]["holdings"][0]
            self.assertEqual(bond["ticker"], "AGG")
            self.assertTrue(any("Ticker order" in reason for reason in bond["selectionReasons"]))

    def test_sharia_preserves_the_targets_without_filling_cash_with_an_ineligible_etf(self):
        portfolio = recommend_portfolio("Balanced", {**HIGH_RISK_ANSWERS, "exclusions": ["no_crypto", "sharia_only"]})
        holdings = {fund["ticker"]: fund["weight"] for sleeve in portfolio["sleeves"] for fund in sleeve["holdings"]}
        self.assertEqual(holdings, {"SPUS": 36, "SPWO": 24, "SPSK": 35})
        self.assertEqual(portfolio["sleeves"][2]["cashHeld"]["weight"], 5)
        self.assertEqual(portfolio["sleeves"][2]["unallocatedWeight"], 0)
        self.assertEqual(portfolio["unallocatedWeight"], 0)

    def test_esg_and_combined_preferences(self):
        esg = recommend_portfolio("Balanced", {**HIGH_RISK_ANSWERS, "exclusions": ["esg"], "initialInvestment": "5000"})
        self.assertEqual([fund["ticker"] for row in esg["sleeves"] for fund in row["holdings"]], ["ESGV", "VSGX", "EAGG"])
        self.assertEqual(esg["sleeves"][2]["cashHeld"]["amount"], "250")
        self.assertEqual(esg["unallocatedWeight"], 0)
        incompatible = recommend_portfolio("Balanced", {**HIGH_RISK_ANSWERS, "exclusions": ["esg", "sharia_only"]})
        self.assertEqual(incompatible["unallocatedWeight"], 95)
        self.assertIsNone(incompatible["unavailableReason"])

    def test_zero_loss_does_not_propose_an_etf(self):
        portfolio = recommend_portfolio("Conservative", {**HIGH_RISK_ANSWERS, "maximumAcceptableLoss": "zero"})
        self.assertEqual(portfolio["sleeves"], [])
        self.assertEqual(portfolio["unallocatedWeight"], 100)
        self.assertIn("can lose value", portfolio["unavailableReason"])


class MarketDataTests(SimpleTestCase):
    def test_adjusted_prices_drive_returns_and_drawdown(self):
        adjusted = pd.Series([100, 125, 100, 200], index=pd.to_datetime(["2023-11-30", "2025-11-30", "2026-05-29", "2026-11-30"]))
        metrics = calculate_metrics(adjusted * 1.5, adjusted)
        self.assertEqual(metrics["last_close"], 300)
        self.assertEqual(metrics["return_1y_pct"], 60)
        self.assertEqual(metrics["return_3y_annualised_pct"], 25.99)
        self.assertEqual(metrics["max_drawdown_3y_pct"], -20)
        self.assertIsNone(metrics["volatility_1y_pct"])

    def test_refresh_cache_can_fill_one_ticker_and_keep_snapshot_for_others(self):
        today = date(2026, 12, 1)
        index = pd.bdate_range(end=today - timedelta(days=1), periods=800)
        closes = pd.Series(range(100, 900), index=index)
        history = pd.DataFrame({("Close", "VT"): closes, ("Adj Close", "VT"): closes})
        with (TemporaryDirectory() as directory,
              override_settings(MARKET_DATA_CACHE=Path(directory) / "prices.json"),
              patch("assessments.market_data.date", wraps=date) as clock):
            clock.today.return_value = today
            self.assertEqual(load_market_data()["VT"]["source"], "bundled_snapshot")
            with patch("yfinance.download", return_value=history) as download:
                self.assertEqual(refresh_market_data(["VT", "AGG"], today - timedelta(days=1)), 1)
                self.assertEqual(download.call_args.kwargs["end"], today.isoformat())
            market = load_market_data()
            self.assertEqual(market["VT"]["source"], "yfinance")
            self.assertEqual(market["VT"]["last_close"], 899)
            self.assertGreater(market["VT"]["volatility_1y_pct"], 0)
            self.assertEqual(market["AGG"], load_snapshot()["AGG"])
            with patch("yfinance.download", return_value=history):
                self.assertEqual(refresh_market_data(["VT", "AGG"], today), 0)
            self.assertEqual(load_market_data(), market)


class MarketScheduleTests(SimpleTestCase):
    def test_latest_session_respects_dst_holidays_and_early_closes(self):
        cases = {
            "2026-07-06T20:59:00+00:00": date(2026, 7, 2),
            "2026-07-06T21:00:00+00:00": date(2026, 7, 6),
            "2026-11-26T23:00:00+00:00": date(2026, 11, 25),
            "2026-11-27T18:59:00+00:00": date(2026, 11, 25),
            "2026-11-27T19:00:00+00:00": date(2026, 11, 27),
            "2026-11-29T22:00:00+00:00": date(2026, 11, 27),
            "2026-11-30T21:59:00+00:00": date(2026, 11, 27),
            "2026-11-30T22:00:00+00:00": date(2026, 11, 30),
        }
        for timestamp, expected in cases.items():
            with self.subTest(timestamp=timestamp):
                self.assertEqual(latest_closed_session(datetime.fromisoformat(timestamp)), expected)

    def test_schedule_claim_survives_a_restart_without_a_price_cache(self):
        with TemporaryDirectory() as directory:
            prices = Path(directory) / "prices.json"
            with override_settings(MARKET_DATA_CACHE=prices):
                session = date(2026, 11, 27)
                self.assertTrue(claim_scheduled_refresh(session))
                self.assertFalse(prices.exists())
                self.assertFalse(claim_scheduled_refresh(session))
                self.assertTrue(claim_scheduled_refresh(date(2026, 11, 30)))
                self.assertFalse(claim_scheduled_refresh(session))


class PortfolioRecordTests(TestCase):
    def test_capital_preservation_caps_an_otherwise_aggressive_portfolio(self):
        answers = {**HIGH_RISK_ANSWERS, "primaryGoal": "capital_preservation"}
        response = self.client.post("/api/assessments/", {
            "submissionId": str(uuid4()), "answers": answers,
        }, content_type="application/json")
        self.assertEqual(response.status_code, 201)
        result = Assessment.objects.get(pk=response.json()["id"]).result
        self.assertEqual(result["capacity"]["profile"], "Aggressive")
        self.assertEqual(result["tolerance"]["score"], 24)
        self.assertEqual(result["tolerance"]["rawProfile"], "Aggressive")
        self.assertEqual(result["tolerance"]["profile"], "Conservative")
        self.assertEqual([cap["field"] for cap in result["tolerance"]["caps"]], ["primaryGoal"])
        self.assertEqual(result["profile"], "Conservative")
        weights = {s["key"]: s["targetWeight"] for s in result["portfolio"]["sleeves"]}
        self.assertEqual(weights, {"equity": 20, "fixed_income": 65, "cash_like": 15})

    def test_assessment_saves_market_data_and_reopens_without_rebuilding_portfolio(self):
        with TemporaryDirectory() as directory, override_settings(MARKET_DATA_CACHE=Path(directory) / "prices.json"):
            payload = json.dumps({"submissionId": str(uuid4()), "answers": HIGH_RISK_ANSWERS})
            submitted = self.client.post("/api/assessments/", payload, content_type="application/json")
        self.assertEqual(submitted.status_code, 201)
        saved = Assessment.objects.get(pk=submitted.json()["id"])
        portfolio = saved.result["portfolio"]
        self.assertEqual(portfolio["sleeves"][0]["holdings"][0]["market"], load_snapshot()["VT"])
        self.assertEqual(len(portfolio["sleeves"][1]["holdings"][0]["selectionReasons"]), 3)
        with patch("assessments.views.recommend_portfolio", side_effect=AssertionError("Unexpected recomputation")):
            reopened = self.client.get(f"/api/assessments/{saved.id}/")
        self.assertEqual(reopened.json()["result"]["portfolio"], portfolio)

    def test_stage_two_record_is_still_readable(self):
        saved = Assessment.objects.create(submission_id=uuid4(), answers=HIGH_RISK_ANSWERS, result={"profile": "Growth"})
        reopened = self.client.get(f"/api/assessments/{saved.id}/")
        self.assertEqual(reopened.status_code, 200)
        self.assertEqual(reopened.json()["result"], {"profile": "Growth"})
