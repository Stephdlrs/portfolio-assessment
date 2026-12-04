import os
from datetime import timedelta
from fcntl import LOCK_EX, flock
from functools import cache

import exchange_calendars
from django.conf import settings


PUBLISHING_DELAY = timedelta(hours=1)


@cache
def trading_calendar():
    return exchange_calendars.get_calendar("XNYS")


def latest_closed_session(now, delay=PUBLISHING_DELAY):
    calendar = trading_calendar()
    local_date = now.astimezone(calendar.tz).date()
    session = calendar.date_to_session(local_date, direction="previous")
    if now < calendar.session_close(session) + delay:
        session = calendar.previous_session(session)
    return session.date()



def claim_scheduled_refresh(session):
    path = settings.MARKET_DATA_CACHE.with_suffix(".scheduled-attempts")
    path.parent.mkdir(parents=True, exist_ok=True)
    session_label = session.isoformat()
    with path.open("a+") as attempts:
        flock(attempts, LOCK_EX)
        attempts.seek(0)
        previous_attempts = attempts.read().splitlines()
        if previous_attempts and previous_attempts[-1] >= session_label:
            return False
        attempts.write(f"{session_label}\n")
        attempts.flush()
        os.fsync(attempts.fileno())
    return True
