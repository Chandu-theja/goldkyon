"""What a visitor sees in the board boxes: the page's own JavaScript, run in node."""
import json
import re
import subprocess
import tempfile
import unittest
import datetime as dt
from pathlib import Path
from unittest import mock

from goldkyon import board, site

GK = {"L0": 12400, "duty": 15, "tariff": 1185, "prem": {"Tirupati": 0.016, "Chennai": 0.0167},
      "premNext": {"Tirupati": 0.016, "Chennai": 0.0167}, "base_date": "2026-12-31",
      "sig": 0.0137, "zq50": [-0.59, 0.59], "shift": 1, "mornings": {"2026-12-31": 12422.76, "2026-12-30": 12351.06},
      "pub": {c: {"2026-12-30": 11485, "2026-12-31": 11550} for c in ("Tirupati", "Chennai")}}


def shops(k22, day, grt=None, hm="09:43"):
    lal = {"22k": k22, "24k": round(k22 / 0.916), "set_ist": f"{day}T{hm}:00"}
    return {"lalithaa_ap": lal, "lalithaa_tn": lal, "khazana": {"22k": grt or k22}, "grt": {"22k": grt or k22}}


def show(now_ist, pub, live=False, gk=GK):
    """{city: {price, state, note, chg, lo}} at an Indian time, given what the feeds return."""
    now = dt.datetime.fromisoformat(now_ist + ":00+05:30")
    body = re.search(r"const P=\{.*?(?=function box\()", site.JS, re.S).group(0)
    t = int(now.timestamp())
    r = {"usd_inr": 93.77, "usd_oz": 3570, "closes": [], "points": [[t - 300 * i, 3570] for i in range(400, -1, -1)]}
    js = f"""const els={{}};const mk=()=>({{dataset:{{}},textContent:'',className:'',classList:{{toggle(){{}}}}}});
const q=s=>{{const e=els[s]=els[s]||mk();if(s.startsWith('[data-bp'))e.dataset.bk='22k';return [e]}};
const document={{querySelectorAll:q,querySelector:()=>null,getElementById:()=>null}};
const g={json.dumps(gk)};{body}
pub={json.dumps(pub)};const r={json.dumps(r) if live else 'null'};
boards(r,r?L24(r.usd_oz,r.usd_inr):null,{t * 1000});
const o={{}};for(const c of ['Tirupati','Chennai']){{const f=k=>(els['[data-'+k+'="'+c+'"]']||{{}}).textContent;
o[c]={{price:f('bp'),state:f('bstate'),note:f('bset'),chg:f('bchg'),lo:f('blo')}}}}console.log(JSON.stringify(o))"""
    return json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)


class BoardBoxes(unittest.TestCase):
    def test_published_today(self):
        o = show("2027-01-02T09:50", shops(11600, "2027-01-02"), live=True)
        for c in o:
            self.assertEqual((o[c]["price"], o[c]["state"]), ("₹11,600", "published"))
        self.assertIn("Lalithaa ₹11,600 (at 9:43 AM)", o["Chennai"]["note"])
        self.assertNotIn("GRT Jewellers at", o["Chennai"]["note"])  # GRT gives no time

    def test_holiday_never_shows_the_old_rate_as_todays(self):
        o = show("2027-01-01T14:00", shops(11550, "2026-12-31"), live=True)
        for c in o:
            self.assertEqual((o[c]["price"], o[c]["state"]), ("₹11,550", "last posted Thu 31 Dec"))
            self.assertIn("No new rate seen today", o[c]["note"])
            self.assertEqual(o[c]["chg"], "")
        o = show("2027-01-01T10:30", shops(11550, "2026-12-31"), live=True)  # not known yet: estimate
        self.assertEqual({o[c]["state"] for c in o}, {"estimated"})

    def test_undated_page_unchanged_and_dated_source_down(self):
        p = dict(shops(11550, "x"), lalithaa_ap=None, lalithaa_tn=None)
        o = show("2027-01-01T14:00", p, live=True)
        self.assertEqual({o[c]["state"] for c in o}, {"estimated"})

    def test_grt_changed_before_lalithaa(self):
        o = show("2027-01-01T10:30", shops(11550, "2026-12-31", grt=11610), live=True)
        self.assertEqual((o["Chennai"]["price"], o["Chennai"]["state"]), ("₹11,610", "published"))
        self.assertEqual(o["Tirupati"]["state"], "estimated")

    def test_live_price_down(self):
        o = show("2027-01-01T09:50", shops(11600, "2027-01-01"))
        self.assertEqual((o["Tirupati"]["price"], o["Tirupati"]["state"], o["Tirupati"]["chg"]),
                         ("₹11,600", "published", "▲ +₹50 vs Thu 31 Dec"))
        o = show("2027-01-01T09:50", None)  # both feeds down: yesterday's rate, dated as such
        self.assertEqual((o["Tirupati"]["price"], o["Tirupati"]["state"]), ("₹11,550", "last posted Thu 31 Dec"))

    def test_sunday_and_early_morning(self):
        gk = dict(GK, pub={c: {"2027-01-01": 11550, "2027-01-02": 11600} for c in GK["prem"]})
        o = show("2027-01-03T11:00", shops(11600, "2027-01-02"), live=True, gk=gk)
        self.assertEqual((o["Tirupati"]["state"], o["Tirupati"]["price"]), ("published", "₹11,600"))
        o = show("2027-01-01T08:00", shops(11550, "2026-12-31"), live=True)
        self.assertEqual((o["Tirupati"]["state"], o["Tirupati"]["price"]), ("published", "₹11,550"))
        self.assertIn("on Thu 31 Dec", o["Tirupati"]["note"])


class HolidayReadings(unittest.TestCase):
    def test_unchanged_undated_page_is_not_a_reading(self):
        U = dt.timezone.utc
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(board, "OBSERVED", Path(tmp) / "o.csv"):
            morn = {"2026-12-31": 12400.0, "2027-01-01": 12400.0}
            board.observe({"grtjewels.com": {"22k": 11550.0}}, dt.datetime(2026, 12, 31, 8, tzinfo=U), 12400, morn)
            for h in (8, 10):
                board.observe({"grtjewels.com": {"22k": 11550.0}}, dt.datetime(2027, 1, 1, h, tzinfo=U), 12400, morn)
            self.assertEqual([o["kind"] for o in board.read_observed()], ["morning", "unconfirmed"])
            self.assertEqual([o["date"] for o in board.confirmed_observed()], ["2026-12-31"])
            # a dated source confirms the same figure: now it is today's rate
            board.observe({"grtjewels.com": {"22k": 11550.0}, "lalithaa-tn": {"22k": 11550.0}},
                          dt.datetime(2027, 1, 1, 11, tzinfo=U), 12400, morn)
            self.assertEqual({o["source"] for o in board.confirmed_observed() if o["date"] == "2027-01-01"},
                             {"grtjewels.com", "lalithaa-tn"})


if __name__ == "__main__":
    unittest.main()
