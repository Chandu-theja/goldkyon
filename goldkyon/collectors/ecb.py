"""USD/INR from the European Central Bank's daily reference rates, via frankfurter.dev (free, no key).

Used only to fill the days after FRED's last USD/INR reading: FRED's DEXINUS series is published
about a week late, and without this the latest weekdays had no rupee rate at all.
ECB reference rates are set at 14:15 CET each working day.
"""
import datetime as dt

from ..net import fetch_json

BASE = "https://api.frankfurter.dev/v1"


def usd_inr(since: str) -> list[dict]:
    """[{date, value}] for every ECB working day from `since` (ISO date) to today, oldest first."""
    d = fetch_json(f"{BASE}/{since}..?base=USD&symbols=INR")
    rows = [{"date": day, "value": float(v["INR"])} for day, v in d.get("rates", {}).items() if v.get("INR")]
    return sorted(rows, key=lambda r: r["date"])


def since_for(last_fred_date: str | None, days: int = 30) -> str:
    if last_fred_date:
        return (dt.date.fromisoformat(last_fred_date) + dt.timedelta(days=1)).isoformat()
    return (dt.date.today() - dt.timedelta(days=days)).isoformat()
