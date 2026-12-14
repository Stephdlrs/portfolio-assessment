"""Offline diagnostic. No downloads, submissions or changes to saved results."""
import numpy as np
import pandas as pd
from django.core.management.base import BaseCommand

from assessments.portfolio import TARGETS, recommend_portfolio
from assessments.risk import BUNDLED_RISK, estimate


class Command(BaseCommand):
    help = "Fit on earlier bundled returns and evaluate fixed weights on the last 252 daily observations."

    def handle(self, *args, **options):
        with np.load(BUNDLED_RISK, allow_pickle=False) as data:
            returns = pd.DataFrame(data["daily"], columns=data["tickers"], index=pd.to_datetime(data["dates"]))
        train, test = returns.iloc[:-252], returns.iloc[-252:]
        snapshot = estimate(train, "training")
        self.stdout.write(f"Fit {snapshot.start} to {snapshot.end}. Holdout {test.index[0].date()} to {test.index[-1].date()}.")
        answers = {"exclusions": [], "maximumAcceptableLoss": "minus_30_or_more", "baseCurrency": "USD", "initialInvestment": "100000"}
        for profile in TARGETS:
            result = recommend_portfolio(profile, answers, risk_loader=lambda: snapshot)
            if result["unavailableReason"]:
                self.stdout.write(f'{profile} — {result["unavailableReason"]}')
                continue
            weights = pd.Series({h["ticker"]: h["weight"] / 100 for s in result["sleeves"] for h in s["holdings"]})
            daily = test[weights.index] @ weights
            self.stdout.write(
                f'{profile} — training volatility {result["risk"]["volatility"]:.2f}%, '
                f'holdout volatility {daily.std() * np.sqrt(252):.2%}, compounded return {(1 + daily).prod() - 1:.2%}'
            )
            for split in result["risk"]["splitEffects"]:
                # Pick the comparator on training dates only, then freeze both mixes.
                single = split["adjusted"]["single"]
                alternative = weights.drop(split["tickers"])
                alternative.loc[single] = weights.loc[split["tickers"]].sum()
                comparison = test[alternative.index] @ alternative
                reduction = (comparison.std() - daily.std()) * np.sqrt(252) * 100
                self.stdout.write(
                    f'  {", ".join(split["tickers"])} vs {single} — '
                    f'holdout volatility reduction {reduction:+.3f} pp'
                )
