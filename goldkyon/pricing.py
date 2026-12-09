"""The GoldKyon Indian gold rate: world spot -> rupees -> + import duty -> + GST.

    rate_24k_ex_gst (per 10g) = spot_usd_per_10g x USD/INR + duty
    duty = assessable value x total duty %, where assessable value = CBIC's fortnightly
           tariff value x USD/INR (config/tariff_value.csv, filled automatically from CBIC).
           Before the first value on file we use the market value (close, not exact).
           A value older than TARIFF_MAX_AGE_DAYS is kept but flagged "unconfirmed":
           switching to market value would invent a fake duty move on the switch day.

22K and 18K are the 24K rate times purity (0.916 / 0.750), before making charges.
This is an indicative landed cost, not any dealer's quote.
"""
import csv
import datetime as dt
from dataclasses import dataclass
from pathlib import Path

TROY_OZ_G = 31.1034768
GST_PCT = 3.0
PURITY = {"24k": 1.0, "22k": 0.916, "18k": 0.750}
CONFIG = Path(__file__).resolve().parent.parent / "config"


@dataclass(frozen=True)
class Duty:
    effective_from: str
    total_pct: float


def load_duties(path: Path = CONFIG / "duty_history.csv") -> list[Duty]:
    with open(path) as f:
        rows = [Duty(r["effective_from"], float(r["total_pct"])) for r in csv.DictReader(f)]
    return sorted(rows, key=lambda d: d.effective_from)


TARIFF_MAX_AGE_DAYS = 20  # CBIC revises about every 15 days; older than this = probably missed one


def load_tariffs(path: Path = CONFIG / "tariff_value.csv") -> list[tuple[str, float]]:
    with open(path) as f:
        return sorted((r["effective_from"], float(r["usd_per_10g"])) for r in csv.DictReader(f))


def duty_on(date: str, duties: list[Duty]) -> float:
    current = None
    for d in duties:
        if d.effective_from <= date:
            current = d
    if current is None:
        raise ValueError(f"no duty known for {date}; extend config/duty_history.csv")
    return current.total_pct


def tariff_on(date: str, tariffs: list[tuple[str, float]]) -> tuple[float | None, int | None]:
    """(tariff value in force on date, its age in days); (None, None) before the first one."""
    current = None
    for start, usd in tariffs:
        if start <= date:
            current = (start, usd)
    if current is None:
        return None, None
    return current[1], (dt.date.fromisoformat(date) - dt.date.fromisoformat(current[0])).days


def landed_24k(usd_oz: float, usd_inr: float, duty_pct: float, tariff_usd_10g: float | None) -> tuple[float, float, float]:
    """(world value, duty, 24K landed ex-GST), all INR per 10g."""
    value_inr = usd_oz / TROY_OZ_G * 10 * usd_inr
    assessable = tariff_usd_10g * usd_inr if tariff_usd_10g else value_inr
    duty_inr = assessable * duty_pct / 100
    return value_inr, duty_inr, value_inr + duty_inr


def india_rate(date: str, usd_oz: float, usd_inr: float, duties, tariffs) -> dict:
    duty_pct = duty_on(date, duties)
    tariff, age = tariff_on(date, tariffs)
    value_inr, duty_inr, r24 = landed_24k(usd_oz, usd_inr, duty_pct, tariff)
    if tariff is None:
        basis = "market value (approx.)"
    elif age > TARIFF_MAX_AGE_DAYS:
        basis = f"CBIC tariff value (unconfirmed: {age} days old)"
    else:
        basis = "CBIC tariff value"
    out = {
        "date": date,
        "usd_oz": round(usd_oz, 2),
        "usd_inr": round(usd_inr, 4),
        "duty_pct": duty_pct,
        "tariff_usd_10g": tariff,
        "duty_basis": basis,
        "world_value_inr_10g": round(value_inr, 2),
        "duty_inr_10g": round(duty_inr, 2),
    }
    for k, p in PURITY.items():
        ex = r24 * p
        out[f"{k}_ex_gst_10g"] = round(ex, 2)
        out[f"{k}_with_gst_10g"] = round(ex * (1 + GST_PCT / 100), 2)
    for k, p in PURITY.items():  # per gram: how jewellers and buyers quote it
        ex = r24 * p / 10
        out[f"{k}_ex_gst_1g"] = round(ex, 2)
        out[f"{k}_with_gst_1g"] = round(ex * (1 + GST_PCT / 100), 2)
    return out


def decompose(prev: dict, cur: dict) -> dict:
    """Split the day's change in the 24K rate (ex-GST, per 10g) into its causes.

    Each step recomputes the full price with one more input switched to today's value,
    so the parts add up exactly to the total. While a CBIC tariff value is in force, a
    world-price move changes the value but not the duty; a tariff revision counts as duty:
      gold  = world price moves; yesterday's FX, duty and tariff value
      rupee = then USD/INR moves
      duty  = then duty rate / tariff value change
    """
    g0, f0, d0, fl0 = prev["usd_oz"], prev["usd_inr"], prev["duty_pct"], prev["tariff_usd_10g"]
    g1, f1 = cur["usd_oz"], cur["usd_inr"]
    base = landed_24k(g0, f0, d0, fl0)[2]
    after_gold = landed_24k(g1, f0, d0, fl0)[2]
    after_fx = landed_24k(g1, f1, d0, fl0)[2]
    final = landed_24k(g1, f1, cur["duty_pct"], cur["tariff_usd_10g"])[2]
    return {
        "date": cur["date"],
        "change_24k_10g": round(final - base, 2),
        "from_world_gold": round(after_gold - base, 2),
        "from_rupee": round(after_fx - after_gold, 2),
        "from_duty": round(final - after_fx, 2),
    }
