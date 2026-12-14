import json
from datetime import date, datetime, timedelta
from decimal import Decimal
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

import numpy as np
import pandas as pd
from django.test import SimpleTestCase, TestCase, override_settings

from .market_data import (
    calculate_metrics, load_market_data, load_snapshot, load_universe, refresh_market_data,
)
from .market_schedule import claim_scheduled_refresh, latest_closed_session
from .models import Assessment
from .optimisation import optimise
from .portfolio import OUTSIDE_MANDATE, TARGETS, eligible, fee_priority, portfolio_role, recommend_portfolio
from .risk import RiskSnapshot, load_risk, write_risk_snapshot
from .tests import HIGH_RISK_ANSWERS


class PortfolioTests(SimpleTestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.enterContext(override_settings(MARKET_DATA_CACHE=Path(directory.name) / "prices.json"))

    def test_profiles_and_every_exclusion_combination(self):
        _, catalog = load_universe()
        flags = ["no_crypto", "sharia_only", "esg"]
        for size in range(4):
            for exclusions in combinations(flags, size):
                for profile, weights in TARGETS.items():
                    with self.subTest(profile=profile, exclusions=exclusions):
                        answers = {**HIGH_RISK_ANSWERS, "exclusions": list(exclusions)}
                        portfolio = recommend_portfolio(profile, answers)
                        sleeves = portfolio["sleeves"]
                        if {"esg", "sharia_only"}.issubset(exclusions):
                            self.assertFalse(sleeves)
                            self.assertIn("both", portfolio["unavailableReason"])
                            continue
                        self.assertEqual(tuple(s["targetWeight"] for s in sleeves), weights)
                        invested = sum(Decimal(h["amount"]) for s in sleeves for h in s["holdings"])
                        cash = Decimal(sleeves[2].get("cashHeld", {}).get("amount", "0"))
                        self.assertEqual(invested + cash, Decimal(answers["initialInvestment"]))
                        seen = set()
                        for sleeve in sleeves:
                            total = sleeve["unallocatedWeight"] + sleeve.get("cashHeld", {}).get("weight", 0)
                            for holding in sleeve["holdings"]:
                                ticker = holding["ticker"]
                                self.assertNotIn(ticker, seen)
                                seen.add(ticker)
                                self.assertGreater(holding["weight"], 0)
                                self.assertTrue(eligible(catalog[ticker], exclusions))
                                total += holding["weight"]
                            self.assertAlmostEqual(total, sleeve["targetWeight"])
                        self.assertEqual(portfolio["unallocatedWeight"], 0)
                        risk = portfolio["risk"]
                        policy = risk["selectionPolicy"]
                        self.assertAlmostEqual(policy["feePriority"], fee_priority(profile))
                        self.assertLessEqual(risk["fee"], policy["feeLimit"] + 1e-8)
                        self.assertLessEqual(policy["lowestFee"], risk["fee"] + 1e-8)
                        self.assertGreaterEqual(risk["minimum"], policy["minimumBeforeFees"] - 1e-5)
                        self.assertLessEqual(risk["volatility"], risk["minimum"] + risk["allowance"] + 2e-6)
                        self.assertGreaterEqual(risk["volatility"], risk["minimum"] - 1e-6)
                        self.assertGreaterEqual(risk["weightedVolatility"], risk["volatility"])
                        self.assertGreaterEqual(len(sleeves[0]["holdings"]), 2)

    def test_bundled_market_produces_different_equity_choices(self):
        growth = recommend_portfolio("Growth", HIGH_RISK_ANSWERS)
        conservative = recommend_portfolio("Conservative", HIGH_RISK_ANSWERS)
        self.assertIn("Replacing", growth["sleeves"][0]["holdings"][0]["reason"])
        self.assertEqual(growth["risk"]["objective"], "diversified")
        self.assertEqual(conservative["risk"]["objective"], "diversified")
        self.assertGreater(growth["risk"]["volatility"], conservative["risk"]["volatility"])
        self.assertNotEqual({h["ticker"] for h in growth["sleeves"][0]["holdings"]},
                                {h["ticker"] for h in conservative["sleeves"][0]["holdings"]})
        totals = {}
        for fund in growth["sleeves"][0]["holdings"]:
            totals[fund["role"]] = totals.get(fund["role"], 0) + round(fund["weight"] * 100)
        self.assertEqual(sorted(totals.values()), [750, 2107, 4643])

    def test_catalog_coverage_and_degraded_mode(self):
        _, catalog = load_universe()
        active = {f["sleeve"] for f in catalog.values() if portfolio_role(f)}
        self.assertEqual(active | OUTSIDE_MANDATE.keys(), {f["sleeve"] for f in catalog.values()})
        with patch("assessments.portfolio.load_risk", return_value=None):
            result = recommend_portfolio("Growth", HIGH_RISK_ANSWERS)
        self.assertIn("history", result["unavailableReason"])
        self.assertNotIn("risk", result)
        self.assertFalse(result["sleeves"])
        self.assertEqual(result["unallocatedWeight"], 100)

    def test_decisions_explain_the_entire_universe_and_reconcile_with_solver(self):
        for exclusions in ([], ["no_crypto"], ["esg"]):
            result = recommend_portfolio("Growth", {**HIGH_RISK_ANSWERS, "exclusions": exclusions})
            rows = result["coverage"]["decisions"]
            self.assertEqual(len({r["key"] for r in rows}), 20)
            self.assertEqual(sum(r["total"] for r in rows), 232)
            self.assertEqual(sum(r["candidates"] for r in rows), result["risk"]["candidates"])
            self.assertEqual(sum(r["selected"] for r in rows), sum(len(s["holdings"]) for s in result["sleeves"]))
            self.assertTrue(all(r["reason"] and r["selected"] <= r["candidates"] <= r["total"] for r in rows))
            if "no_crypto" in exclusions:
                self.assertIn("Excluded", next(r["reason"] for r in rows if r["key"] == "crypto"))

    def test_bond_roles_cannot_collapse_into_one_fund(self):
        _, catalog = load_universe()
        for profile, (_, target, cash) in TARGETS.items():
            result = recommend_portfolio(profile, HIGH_RISK_ANSWERS)
            _, bonds, bills = result["sleeves"]
            core = sum(h["weight"] for h in bonds["holdings"]
                       if catalog[h["ticker"]]["sleeve"] == "aggregate_bonds")
            self.assertAlmostEqual(core, target / 2)
            self.assertTrue(all(h["weight"] <= target / 2 for h in bonds["holdings"]))
            self.assertEqual(len(bills["holdings"]), int(cash > 0))

    def synthetic(self, rho, returns=(0.10, 0.20), second=0.2):
        cov = np.diag([0.15**2, second**2])
        cov[0, 1] = cov[1, 0] = rho * 0.15 * second
        snapshot = RiskSnapshot(("A", "B"), cov, 0, "2024-01-01", "2026-01-01",
                                600, "test", np.array(returns))
        return optimise(snapshot, [(10000, (("A", 0.04), ("B", 0.03)))])

    def test_same_allocation_changes_selection_only_by_fee_priority(self):
        # Identical opportunity set and amounts isolate the policy from the asset mix.
        snapshot = RiskSnapshot(("A", "B"), np.array([[.01, .018], [.018, .04]]),
                                0, "2024-01-01", "2026-01-01", 600, "test", np.zeros(2))
        groups = [(10000, (("A", 0.20), ("B", 0.02)))]
        defensive = optimise(snapshot, groups, fee_priority("Conservative"))
        aggressive = optimise(snapshot, groups, fee_priority("Aggressive"))
        self.assertEqual(defensive[0], {"A": 10000})
        self.assertEqual(aggressive[0], {"B": 10000})
        self.assertLess(defensive[1]["volatility"], aggressive[1]["volatility"])
        self.assertGreater(defensive[1]["fee"], aggressive[1]["fee"])
        self.assertEqual(defensive, optimise(snapshot, groups, 0))
        with self.assertRaises(ValueError):
            optimise(snapshot, groups, 1.01)

    def test_unrestricted_profile_overlap_on_bundled_data(self):
        choices = []
        for name in TARGETS:
            result = recommend_portfolio(name, HIGH_RISK_ANSWERS)
            choices.append(frozenset(h["ticker"] for s in result["sleeves"] for h in s["holdings"]))
        self.assertEqual(len(set(choices)), 5)
        self.assertLess(len(frozenset.intersection(*choices)), 5)

    def test_covariance_can_justify_a_split_without_a_reference_fund(self):
        weights, risk = self.synthetic(0)
        self.assertEqual(weights, {"A": 6400, "B": 3600})
        self.assertAlmostEqual(risk["volatility"], 12)
        self.assertEqual(self.synthetic(0.9)[0], {"A": 10000})

    def test_fees_choose_between_similar_mixes_and_past_returns_do_not(self):
        for returns in [(0.8, -0.5), (-0.5, 0.8)]:
            self.assertEqual(self.synthetic(0.99, returns, 0.15)[0], {"B": 10000})

    def test_selection_explains_cost_and_risk_without_showing_swap_details(self):
        result = recommend_portfolio("Balanced", HIGH_RISK_ANSWERS)
        stocks = {h["ticker"]: h["selectionSummary"] for h in result["sleeves"][0]["holdings"]}
        self.assertTrue(all(stocks.values()))
        self.assertTrue(all("Replacing" not in reason for reason in stocks.values()))

    def test_all_us_styles_reach_the_solver_and_restrictions_still_apply(self):
        _, catalog = load_universe()
        us = {t for t, f in catalog.items() if f["sleeve"] == "us_equity"}
        self.assertEqual(len(us), 57)
        for profile in TARGETS:
            for flags in ([], ["esg"], ["sharia_only"]):
                result = recommend_portfolio(profile, dict(HIGH_RISK_ANSWERS, exclusions=flags))
                tickers = result["coverage"]["candidateTickers"]
                self.assertEqual(len(set(tickers)), result["risk"]["candidates"])
                self.assertEqual(us.intersection(tickers), {t for t in us if eligible(catalog[t], flags)})
                self.assertTrue(all(eligible(catalog[t], flags) for t in tickers))

    def test_split_effects_compare_with_raw_and_adjusted_single_fund(self):
        _, risk = self.synthetic(0)
        effect, = risk["splitEffects"]
        self.assertEqual(effect["tickers"], ["A", "B"])
        for key in ("raw", "adjusted"):
            self.assertEqual(effect[key]["single"], "A")
            self.assertAlmostEqual(effect[key]["reductionPP"], 3)
        self.assertEqual(self.synthetic(0.9)[1]["splitEffects"], [])

    def test_sharia_growth_keeps_allocation_without_external_cap(self):
        result = recommend_portfolio("Growth", {**HIGH_RISK_ANSWERS, "exclusions": ["sharia_only"]})
        self.assertNotIn("limit", result["risk"])
        self.assertEqual(result["sleeves"][2]["cashHeld"]["weight"], 5)
        self.assertEqual(result["unallocatedWeight"], 0)

    def test_growth_metrics_recompute_from_aligned_daily_returns(self):
        from .risk import BUNDLED_RISK
        result = recommend_portfolio("Growth", HIGH_RISK_ANSWERS)
        risk = result["risk"]
        weights = {h["ticker"]: h["weight"] / 100 for s in result["sleeves"] for h in s["holdings"]}
        with np.load(BUNDLED_RISK, allow_pickle=False) as data:
            daily = data["daily"]
            w = np.array([weights.get(t, 0) for t in data["tickers"]])
            cov = np.cov(daily.T) * 252
            cov = (1 - data["shrinkage"]) * cov + data["shrinkage"] * np.diag(cov.diagonal())
            self.assertAlmostEqual(risk["return"], (daily @ w).mean() * 25200, places=5)
            self.assertAlmostEqual(risk["volatility"], 100 * np.sqrt(w @ cov @ w), places=5)

    def test_holdout_runs_without_saving_or_refreshing(self):
        from io import StringIO
        from django.core.management import call_command
        out = StringIO()
        call_command("check_holdout", stdout=out)
        self.assertIn("Growth — training volatility", out.getvalue())

    def test_esg_and_combined_preferences(self):
        esg = recommend_portfolio("Balanced", {**HIGH_RISK_ANSWERS, "exclusions": ["esg"], "initialInvestment": "5000"})
        self.assertEqual([fund["ticker"] for row in esg["sleeves"] for fund in row["holdings"]], ["EFIV", "ESGD", "ESGE", "EAGG", "SUSB"])
        self.assertEqual(esg["sleeves"][2]["cashHeld"]["amount"], "250")
        self.assertEqual(esg["unallocatedWeight"], 0)
        incompatible = recommend_portfolio("Balanced", {**HIGH_RISK_ANSWERS, "exclusions": ["esg", "sharia_only"]})
        self.assertEqual(incompatible["unallocatedWeight"], 100)
        self.assertIsNotNone(incompatible["unavailableReason"])

    def test_zero_loss_does_not_propose_an_etf(self):
        portfolio = recommend_portfolio("Conservative", {**HIGH_RISK_ANSWERS, "maximumAcceptableLoss": "zero"})
        self.assertEqual(portfolio["sleeves"], [])
        self.assertEqual(portfolio["unallocatedWeight"], 100)
        self.assertIn("can lose value", portfolio["unavailableReason"])


class MarketDataTests(SimpleTestCase):
    def test_risk_snapshot_requires_aligned_history_and_handles_corruption(self):
        dates = pd.bdate_range("2027-01-01", periods=550)
        history = pd.DataFrame({"A": np.arange(1, 551), "B": np.arange(3, 553)}, index=dates)
        with TemporaryDirectory() as directory:
            target = Path(directory) / "market-data.risk.npz"
            self.assertFalse(write_risk_snapshot(history.head(400), target))
            self.assertTrue(write_risk_snapshot(history, target))
            with override_settings(MARKET_DATA_CACHE=target.with_name("market-data.json")):
                with patch("assessments.risk.BUNDLED_RISK", target.with_name("absent.npz")):
                    self.assertEqual(load_risk().observations, 549)
                target.write_bytes(b"corrupt")
                self.assertEqual(load_risk().source, "bundled")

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
        first = portfolio["sleeves"][0]["holdings"][0]
        self.assertEqual(first["market"], load_snapshot()[first["ticker"]])
        self.assertIn("Replacing", portfolio["sleeves"][1]["holdings"][0]["reason"])
        with patch("assessments.views.recommend_portfolio", side_effect=AssertionError("Unexpected recomputation")):
            reopened = self.client.get(f"/api/assessments/{saved.id}/")
        self.assertEqual(reopened.json()["result"]["portfolio"], portfolio)

    def test_stage_two_record_is_still_readable(self):
        saved = Assessment.objects.create(submission_id=uuid4(), answers=HIGH_RISK_ANSWERS, result={"profile": "Growth"})
        reopened = self.client.get(f"/api/assessments/{saved.id}/")
        self.assertEqual(reopened.status_code, 200)
        self.assertEqual(reopened.json()["result"], {"profile": "Growth"})
