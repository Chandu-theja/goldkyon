"""Today's board rate as GRT and Khazana publish it on their own home pages (both allow crawling
in robots.txt). Read once per pipeline run (about hourly on weekdays and Saturdays), only to check and calibrate our estimate.
"""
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


def read_all() -> dict:
    """{source: {karat: rate}}; a source that fails or changes its page is simply missing."""
    out = {}
    for name, f in (("grtjewels.com", grt), ("khazanajewellery.com", khazana)):
        try:
            r = f()
            if r and all(5000 < v < 50000 for v in r.values()):
                out[name] = r
        except Exception:
            pass
    return out
