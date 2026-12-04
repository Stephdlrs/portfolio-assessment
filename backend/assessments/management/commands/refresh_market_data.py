from datetime import UTC, datetime, timedelta
from time import sleep

from django.core.management.base import BaseCommand

from assessments.market_data import load_universe, refresh_market_data
from assessments.market_schedule import claim_scheduled_refresh, latest_closed_session


class Command(BaseCommand):
    help = "Refresh the local market-data cache for all catalog ETFs."

    def add_arguments(self, parser):
        parser.add_argument("--watch", action="store_true", help="Refresh once per NYSE trading session after the close.")

    def handle(self, *args, watch, **options):
        _, catalog = load_universe()
        tickers = sorted(catalog)
        if not watch:
            session = latest_closed_session(datetime.now(UTC), delay=timedelta(0))
            self.refresh(tickers, session)
            return

        self.stdout.write("Waiting for NYSE closes. The scheduled refresh runs an hour after each close.")
        last_seen_session = None
        while True:
            session = latest_closed_session(datetime.now(UTC))
            if session != last_seen_session and claim_scheduled_refresh(session):
                try:
                    self.refresh(tickers, session)
                except Exception as error:
                    self.stderr.write(f"Market refresh for {session} failed: {error}")
            last_seen_session = session
            sleep(60)

    def refresh(self, tickers, session):
        count = refresh_market_data(tickers, session)
        if count:
            self.stdout.write(self.style.SUCCESS(f"Refreshed {count} of {len(tickers)} candidate ETFs for {session}."))
        else:
            self.stderr.write(f"Yahoo Finance returned no prices for {session}. The existing cache and bundled snapshot remain available.")
