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
      "premNext": {"Tirupati": 0.02, "Chennai": 0.02}, "premDay": "2026-12-31", "base_date": "2026-12-31",
      "sig": 0.0137, "zq50": [-0.59, 0.59], "zq80": [-1.28, 1.28], "shift": 1, "mornings": {"2026-12-31": 12422.76, "2026-12-30": 12351.06},
      "pub": {c: {"2026-12-30": 11485, "2026-12-31": 11550} for c in ("Tirupati", "Chennai")}}


def run_js(js):
    p = subprocess.run(["node", "-"], input=js, capture_output=True, text=True)
    if p.returncode:
        raise AssertionError(p.stderr[-600:])
    return p.stdout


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
const q=s=>{{const e=els[s]=els[s]||mk();if(s.startsWith('[data-bp'))e.dataset.bk='22k';if(s.startsWith('[data-tr'))Object.assign(e.dataset,{{i:0,k:'22k'}});return [e]}};
const document={{querySelectorAll:q,querySelector:()=>null,getElementById:()=>null}};
const g={json.dumps(gk)};{body}
pub={json.dumps(pub)};const r={json.dumps(r) if live else 'null'};
boards(r,r?L24(r.usd_oz,r.usd_inr):null,{t * 1000});
const o={{}};for(const c of ['Tirupati','Chennai']){{const f=k=>(els['[data-'+k+'="'+c+'"]']||{{}}).textContent;
o[c]={{price:f('bp'),state:f('bstate'),note:f('bset'),chg:f('bchg')}}}}console.log(JSON.stringify(o))"""
    return json.loads(run_js(js))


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


class Margins(unittest.TestCase):
    def test_next_day_uses_the_fresher_margin(self):
        pub = shops(11550, "2026-12-31")
        gk = dict(GK, mornings=dict(GK["mornings"], **{"2027-01-01": 12400}))
        self.assertEqual(show("2027-01-01T10:00", pub, live=True, gk=gk)["Tirupati"]["price"], "₹11,585")  # 12400 x .916 x 1.02
        self.assertIn("₹11,560", show("2026-12-31T10:00", pub, live=True)["Tirupati"]["note"])  # 1.6% for its own day


class TariffChange(unittest.TestCase):
    def test_notified_change_reaches_the_next_mornings_estimate(self):
        pub = shops(11550, "2026-12-31")
        num = lambda s: int(re.sub(r"\D", "", s))
        a = num(show("2027-01-01T10:00", pub, live=True)["Tirupati"]["price"])
        b = num(show("2027-01-01T10:00", pub, live=True, gk=dict(GK, shift=1.01))["Tirupati"]["price"])
        self.assertAlmostEqual(b / a, 1.01, places=3)
        same = show("2026-12-31T10:00", pub, live=True, gk=dict(GK, shift=1.01))["Tirupati"]["note"]
        self.assertIn("₹11,560", same)  # today's own estimate does not move

    def test_each_morning_uses_that_days_tariff_value(self):
        got = []
        t = int(dt.datetime(2027, 1, 1, 4, 0, tzinfo=dt.timezone.utc).timestamp())
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(board, "MORNING", Path(tmp) / "m.csv"):
            board.record_mornings([(t - 86400, 3500.0), (t, 3500.0)], 93.0, lambda u, f, on: got.append(on) or 1.0,
                                  now=dt.datetime(2027, 1, 1, 6, tzinfo=dt.timezone.utc))
        self.assertEqual(got, ["2026-12-31", "2027-01-01"])


class Calculator(unittest.TestCase):
    def test_gst_is_3_percent_of_gold_plus_making(self):
        f = re.search(r"const cost=.*", site.JS).group(0)
        o = json.loads(subprocess.run(["node", "-e", f + "\nconsole.log(JSON.stringify([cost(2800,10,2000/280,'pct'),cost(11550,8,500,'g')]))"],
                                      capture_output=True, text=True, check=True).stdout)
        self.assertAlmostEqual(o[0]["tot"], 30000 * 1.03)  # the FAQ's own example: 28,000 gold + 2,000 making
        self.assertAlmostEqual(o[1]["tot"], (11550 * 8 + 4000) * 1.03)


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
