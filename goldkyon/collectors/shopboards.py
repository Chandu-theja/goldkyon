"""Today's board rate as jewellers publish it: GRT and Khazana on their home pages (both allow
crawling in robots.txt), and Lalithaa Jewellery per state with the time it was set (Andhra Pradesh
for Tirupati, Tamil Nadu for Chennai; checked 24 Dec 2026: no robots.txt, terms cover their content,
not a price). Read once per pipeline run (about hourly on weekdays and Saturdays), only to check and calibrate our estimate.
"""
import datetime as dt
import json
import re

from ..net import fetch

UA = "GoldKyon-check/1.0 (+https://goldkyon.vercel.app; reads the published gold rate a few times a day to check our estimate)"


def grt() -> dict:
    """{karat: rate per gram} from grtjewels.com (22K, 24K, 18K)."""
    t = fetch("https://www.grtjewels.com/", ua=UA, timeout=40, retries=3).decode("utf-8", "ignore")
    out = {}
    for kt, amt in re.findall(r'purity\\?"\s*:\s*\\?"(\d+) KT\\?"\s*,\s*\\?"amount\\?"\s*:\s*(\d+)', t):
        out.setdefault(f"{kt}k", float(amt))
    if "22k" not in out:
        m = re.search(r"GOLD 22 KT/1g\s*-\s*₹\s*([\d,]+)", t)
        if m:
            out["22k"] = float(m.group(1).replace(",", ""))
    return {k: v for k, v in out.items() if k in ("22k", "24k", "18k")}


def khazana() -> dict:
    """{'22k': rate per gram} from khazanajewellery.com."""
    t = fetch("https://www.khazanajewellery.com/", ua=UA, timeout=40, retries=3).decode("utf-8", "ignore")
    t = re.sub(r"<[^>]+>", " ", t)
    m = re.search(r"GOLD\s*-\s*22KT[^₹R]{0,40}(?:₹|Rs\.?)\s*([\d,]+(?:\.\d+)?)", t)
    return {"22k": float(m.group(1).replace(",", ""))} if m else {}


LALITHAA = "https://api.lalithaajewellery.com/public/pricings/latest?state_id="
LALITHAA_STATES = {"AP": "a8ed6ea8-50ce-40c4-b4ae-68b0207e93da", "TN": "df30f5aa-75b6-4766-8317-25cf4eaf43a6"}


def lalithaa(state: str, now=None) -> dict:
    """{'22k', '24k'} Lalithaa set for `state` TODAY (IST); {} if today's rate isn't out yet."""
    d = json.loads(fetch(LALITHAA + LALITHAA_STATES[state], ua=UA, timeout=20, retries=2))["data"]["prices"]
    now = now or dt.datetime.now(dt.timezone.utc)
    today = (now + dt.timedelta(hours=5, minutes=30)).date().isoformat()
    k22 = d.get("gold_22kt") or {}
    if not str(k22.get("rate_datetime", "")).startswith(today):
        return {}
    out = {"22k": float(k22["price"])}
    k24 = d.get("gold_24kt") or {}
    if str(k24.get("rate_datetime", "")).startswith(today):
        out["24k"] = float(k24["price"])
    return out


SOURCES = (("grtjewels.com", grt), ("khazanajewellery.com", khazana),
           ("lalithaa-ap", lambda: lalithaa("AP")), ("lalithaa-tn", lambda: lalithaa("TN")))


def read_all(r24_now: float | None = None) -> dict:
    """{source: {karat: rate}}; a source that fails, changes its page or gives an implausible
    figure (more than 8% from our own market rate for that purity) is simply missing."""
    from ..pricing import PURITY
    out = {}
    for name, f in SOURCES:
        try:
            r = f()
        except Exception:
            continue
        ok = r and all(5000 < v < 50000 for v in r.values())
        if ok and r24_now:
            ok = all(abs(v / (r24_now * PURITY[k]) - 1) < 0.08 for k, v in r.items() if k in PURITY)
        if ok:
            out[name] = r
    return out
