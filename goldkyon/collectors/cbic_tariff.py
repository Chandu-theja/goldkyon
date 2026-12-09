"""Gold tariff values from CBIC's official notification service (taxinformation.cbic.gov.in).

Import duty on gold is charged on a "tariff value" (USD per 10 g) that CBIC re-fixes about
every 15 days in a "Fixation of Tariff Value of Edible Oils, Brass Scrap, Areca Nut, Gold and
Silver" notification. Each one restates the whole table, so any notification gives the
current value.

How it works:
- Notification records have increasing numeric ids. We walk forward one id at a time from
  the last one seen (config/cbic_scan_state.json), slowly, stopping after a run of misses.
- The English PDF is not served by the API, but the Hindi (bilingual-table) PDF is. We read
  the "<value> per 10 gram" figure from its table and the effective date from its last clause.
- A value is accepted only if it is within ACCEPT_BAND of the world spot price per 10 g on
  the effective date; otherwise nothing is written and the run reports a problem.

CBIC's server omits an intermediate certificate, so we ship it (certs/) and verify normally.
"""
import base64
import datetime as dt
import io
import json
import re
import ssl
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
API = "https://taxinformation.cbic.gov.in/api/cbic-notification-msts"
STATE = ROOT / "config" / "cbic_scan_state.json"
CERT = ROOT / "certs" / "sectigo-ov-r36.pem"
TITLE_RE = re.compile(r"Fixation of Tariff Value.*Gold", re.I)
ACCEPT_BAND = 0.10
MAX_MISSES = 15
PAUSE_S = 1.0

# Hindi month names as pypdf extracts them from CBIC PDFs (fonts garble some glyphs, so we
# match on stable fragments).
HI_MONTHS = {"जनवरी": 1, "फरवरी": 2, "मा": 3, "अŁैल": 4, "Ůैल": 4, "मई": 5, "जून": 6,
             "जुलाई": 7, "अग": 8, "िसतंबर": 9, "अƃू": 10, "अक्टू": 10, "नवंबर": 11, "िदसंबर": 12}


def _ctx():
    ctx = ssl.create_default_context()
    ctx.load_verify_locations(CERT)
    return ctx


def _get_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (GoldKyon data pipeline)"})
    with urllib.request.urlopen(req, timeout=40, context=_ctx()) as r:
        return json.loads(r.read())


def record(rec_id: int) -> dict | None:
    try:
        d = _get_json(f"{API}/{rec_id}")
    except Exception:
        return None
    return d if d.get("notificationNo") else None


def pdf_text(rec_id: int) -> str:
    from pypdf import PdfReader  # only dependency outside the standard library

    d = _get_json(f"{API}/download/{rec_id}/HINDI")
    pdf = base64.b64decode(d["data"])
    return "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(pdf)).pages)


def parse_gold_value(text: str) -> list[float]:
    """All 'NNNN per 10 gram' figures (gold is the only item quoted per 10 g)."""
    return [float(v) for v in re.findall(r"(\d{3,5})\s*\S*ित\s*10\s", text)]


def parse_effective_date(text: str, notice_date: dt.date) -> tuple[dt.date, bool]:
    """(effective date, parsed_ok). Reads 'यह अधिसूचना <d> <month>, <yyyy> से प्रभावी होगी'."""
    m = re.search(r"(\d{1,2})\s+(\S+)\s*,?\s*(\d{4})\s+से\s+\S*भावी", text)
    if m:
        day, word, year = int(m.group(1)), m.group(2), int(m.group(3))
        month = next((n for frag, n in HI_MONTHS.items() if word.startswith(frag)), None)
        if month is None:  # infer: same month if the day is not before the notice day, else next
            month = notice_date.month if day >= notice_date.day else notice_date.month % 12 + 1
            if month == 1 and notice_date.month == 12:
                year = max(year, notice_date.year + 1)
        try:
            return dt.date(year, month, day), True
        except ValueError:
            pass
    return notice_date + dt.timedelta(days=1), False


def extract(rec: dict, spot_usd_10g_on) -> dict:
    """Turn one notification record into a tariff row, or raise ValueError with the reason."""
    notice_date = dt.date.fromisoformat(rec["notificationDt"][:10])
    text = pdf_text(rec["id"])
    values = parse_gold_value(text)
    if not values:
        raise ValueError(f"{rec['notificationNo']}: no 'per 10 gram' value found in PDF")
    eff, ok = parse_effective_date(text, notice_date)
    spot = spot_usd_10g_on(eff.isoformat())
    gold = values[0]
    if spot and abs(gold / spot - 1) > ACCEPT_BAND:
        raise ValueError(f"{rec['notificationNo']}: parsed {gold} USD/10g is >{ACCEPT_BAND:.0%} "
                         f"from spot {spot:.0f}; refusing to write")
    return {
        "effective_from": eff.isoformat(),
        "usd_per_10g": gold,
        "source": f"CBIC Notification {rec['notificationNo']} dated {notice_date} (auto, id {rec['id']})"
                  + ("" if ok else "; effective date assumed notice+1"),
        "verified": "auto",
    }


def scan_new(spot_usd_10g_on, *, log=print) -> tuple[list[dict], list[str]]:
    """Walk forward from the last seen id. Returns (new tariff rows, problems)."""
    state = json.loads(STATE.read_text())
    rows, problems, misses = [], [], 0
    rec_id = state["last_seen_id"]
    # Health check: the last record we saw must still load. Otherwise CBIC is unreachable or
    # blocking us, and "no new notices" would be a silent lie.
    if record(rec_id) is None:
        return [], [f"CBIC notification service unreachable (could not load record {rec_id}); "
                    "tariff values not checked this run"]
    # Second path: CBIC's "latest updates" list names the newest records directly, so a gap
    # of more than MAX_MISSES ids can't hide a notice.
    try:
        latest = _get_json(f"{API}/fetchUpdatesByTaxId/1000002")
    except Exception:
        latest = []
    seen_ids = set()
    for item in latest:
        if TITLE_RE.search(item.get("notificationName", "")) and item["id"] > rec_id:
            rec = record(item["id"])
            if rec:
                seen_ids.add(item["id"])
                log(f"  CBIC (latest list): found {rec['notificationNo']} (id {item['id']})")
                try:
                    rows.append(extract(rec, spot_usd_10g_on))
                except Exception as e:
                    problems.append(str(e))
    while misses < MAX_MISSES:
        rec_id += 1
        time.sleep(PAUSE_S)
        rec = record(rec_id)
        if rec is None:
            misses += 1
            continue
        misses = 0
        state["last_seen_id"] = rec_id
        if TITLE_RE.search(rec.get("notificationName", "")) and rec_id not in seen_ids:
            log(f"  CBIC: found {rec['notificationNo']} (id {rec_id})")
            try:
                rows.append(extract(rec, spot_usd_10g_on))
            except Exception as e:
                problems.append(str(e))
    STATE.write_text(json.dumps(state, indent=2) + "\n")
    return rows, problems


def backfill(ids: list[int], spot_usd_10g_on, *, log=print) -> tuple[list[dict], list[str]]:
    rows, problems = [], []
    for rec_id in ids:
        time.sleep(PAUSE_S)
        rec = record(rec_id)
        if not rec or not TITLE_RE.search(rec.get("notificationName", "")):
            problems.append(f"id {rec_id}: not a gold tariff notification")
            continue
        try:
            rows.append(extract(rec, spot_usd_10g_on))
            log(f"  {rec['notificationNo']}: {rows[-1]['usd_per_10g']} from {rows[-1]['effective_from']}")
        except Exception as e:
            problems.append(str(e))
    return rows, problems
