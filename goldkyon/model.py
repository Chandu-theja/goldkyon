"""Tomorrow's gold forecast: a likely range and a chance of rising, with the inputs behind it.

Pure Python (no numpy). Two parts:

1. Direction: ridge-regularised logistic regression on driver changes -> P(world gold up
   from close D to close D+1). Linear, so each input's push on the odds is exact:
   coefficient x standardised value.
2. Range: EWMA volatility of gold and of the rupee, scaled by the *empirical* 10th/90th
   percentiles of past standardised moves (gold has fat tails: -10.8% on 2026-01-30).
   Combined into the 24K INR rate with the duty structure in force (a fixed tariff value
   means a 1% gold move moves the rate by only ~0.88%).

Timing rule (prevents fake accuracy): the forecast for close D -> close D+1 is made at
12:00 UTC on day D, so every input must have been published by then:
- gold returns: up to close D-1
- FRED daily series (yields, breakevens, VIX): value dated <= D-2 (posted next US day)
- FRED weekly-released series (dollar index, USD/INR, Brent): value dated <= D-8
- CFTC positions: as of Tuesday, released Friday after 12:00 UTC -> usable from Monday,
  i.e. report date <= D-6
"""
import bisect
import datetime as dt
import math
import statistics

LAMBDA = 0.94            # EWMA decay for volatility (RiskMetrics)
RIDGE = 2.0              # L2 penalty on standardised coefficients
MIN_TRAIN = 500          # trading days before the first out-of-sample forecast
RETRAIN_EVERY = 20       # walk-forward refit interval (trading days)
BAND = (0.10, 0.90)      # published range = 80% interval
BAND50 = (0.25, 0.75)  # headline "most likely" range: about 1 day in 2
SPLICE_DATES = {"2026-11-24"}  # futures->spot switch in the gold series; not a real move

FEATURES = [
    # key, plain-English label used in explanations
    ("gold_1d", "gold's move yesterday"),
    ("gold_5d", "gold's trend over the past week"),
    ("gold_20d", "gold's trend over the past month"),
    ("vol_ratio", "how jumpy gold has been lately"),
    ("real_yield_5d", "US real interest rates"),
    ("breakeven_5d", "US inflation expectations"),
    ("dollar_5d", "the US dollar"),
    ("vix_5d", "stock-market fear (VIX)"),
    ("brent_5d", "oil prices"),
    ("spec_z", "how crowded speculators' bets on gold are"),
]


# ---------------------------------------------------------------- series helpers
class Series:
    """Date-sorted values with 'latest on or before date' lookup."""

    def __init__(self, rows):
        rows = sorted(rows)
        self.dates = [d for d, _ in rows]
        self.vals = [v for _, v in rows]

    def at(self, date):
        i = bisect.bisect_right(self.dates, date)
        return (self.dates[i - 1], self.vals[i - 1]) if i else (None, None)

    def change(self, date, days, log=False):
        """Change between the latest value <= date and the latest value <= date-days."""
        d1, v1 = self.at(date)
        d0, v0 = self.at(_shift(date, -days))
        if v1 is None or v0 is None or d0 == d1:
            return 0.0
        return math.log(v1 / v0) if log else v1 - v0


def _shift(date, days):
    return (dt.date.fromisoformat(date) + dt.timedelta(days=days)).isoformat()


def next_business_day(date):
    d = dt.date.fromisoformat(date) + dt.timedelta(days=1)
    while d.weekday() >= 5:
        d += dt.timedelta(days=1)
    return d.isoformat()


# ---------------------------------------------------------------- features
def build_dataset(gold, drivers, cot):
    """gold: [(date, usd_oz)]; drivers: {series_id: [(date, value)]}; cot: [(date, spec_pct)].

    Returns rows: {date (=D), features..., target_up, target_ret, ewma_var}. The target is
    the gold log return close D -> close D+1 (None for the last day).
    """
    S = {k: Series(v) for k, v in drivers.items()}
    cot_s = Series(cot)
    dates = [d for d, _ in gold]
    px = [p for _, p in gold]
    rets = [None] + [math.log(px[i] / px[i - 1]) for i in range(1, len(px))]
    for i, d in enumerate(dates):  # the splice day's return is not a market move
        if d in SPLICE_DATES:
            rets[i] = None

    # EWMA variance known at close D-1 (uses returns up to D-1)
    ewma, var = [None] * len(px), None
    for i in range(len(px)):
        ewma[i] = var
        r = rets[i]
        if r is not None:
            var = r * r if var is None else LAMBDA * var + (1 - LAMBDA) * r * r

    rows = []
    for i in range(25, len(px)):
        D = dates[i]
        hist = [r for r in rets[max(1, i - 100):i] if r is not None]   # returns up to D-1
        recent = hist[-20:]
        cot_cut = _shift(D, -6)
        spec_hist = [v for dd, v in zip(cot_s.dates, cot_s.vals) if dd <= cot_cut][-156:]
        spec_z = 0.0
        if len(spec_hist) > 20:
            m, sd = statistics.fmean(spec_hist), statistics.pstdev(spec_hist)
            spec_z = (spec_hist[-1] - m) / sd if sd else 0.0
        daily_cut, weekly_cut = _shift(D, -2), _shift(D, -8)
        row = {
            "date": D,
            "gold_1d": rets[i - 1] or 0.0,
            "gold_5d": math.log(px[i - 1] / px[i - 6]),
            "gold_20d": math.log(px[i - 1] / px[i - 21]),
            "vol_ratio": (statistics.pstdev(recent) / statistics.pstdev(hist)) if len(hist) > 30 else 1.0,
            "real_yield_5d": S["DFII10"].change(daily_cut, 7),
            "breakeven_5d": S["T10YIE"].change(daily_cut, 7),
            "dollar_5d": S["DTWEXBGS"].change(weekly_cut, 7, log=True),
            "vix_5d": S["VIXCLS"].change(daily_cut, 7, log=True),
            "brent_5d": S["DCOILBRENTEU"].change(weekly_cut, 7, log=True),
            "spec_z": spec_z,
            "ewma_var": ewma[i],
            "target_ret": rets[i + 1] if i + 1 < len(px) else None,
        }
        row["target_up"] = None if row["target_ret"] is None else int(row["target_ret"] > 0)
        rows.append(row)
    return rows


# ---------------------------------------------------------------- logistic regression
def _solve(A, b):
    n = len(b)
    M = [A[i][:] + [b[i]] for i in range(n)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(M[r][c]))
        M[c], M[p] = M[p], M[c]
        for r in range(n):
            if r != c and M[c][c]:
                f = M[r][c] / M[c][c]
                for k in range(c, n + 1):
                    M[r][k] -= f * M[c][k]
    return [M[i][n] / M[i][i] for i in range(n)]


def _sigmoid(z):
    return 1 / (1 + math.exp(-max(-30, min(30, z))))


class Model:
    def fit(self, rows):
        keys = [k for k, _ in FEATURES]
        X = [[r[k] for k in keys] for r in rows]
        y = [r["target_up"] for r in rows]
        self.mean = [statistics.fmean(c) for c in zip(*X)]
        self.sd = [statistics.pstdev(c) or 1.0 for c in zip(*X)]
        Z = [[1.0] + [(x - m) / s for x, m, s in zip(xs, self.mean, self.sd)] for xs in X]
        w = [0.0] * len(Z[0])
        for _ in range(25):  # Newton / IRLS
            p = [_sigmoid(sum(a * b for a, b in zip(w, z))) for z in Z]
            g = [sum((pi - yi) * z[j] for pi, yi, z in zip(p, y, Z)) + (RIDGE * w[j] if j else 0)
                 for j in range(len(w))]
            H = [[sum(pi * (1 - pi) * z[a] * z[b] for pi, z in zip(p, Z)) + (RIDGE if a == b and a else 0)
                  for b in range(len(w))] for a in range(len(w))]
            step = _solve(H, g)
            w = [wi - si for wi, si in zip(w, step)]
            if max(abs(s) for s in step) < 1e-8:
                break
        self.w = w
        self.base_rate = statistics.fmean(y)
        # standardised gold moves for the empirical band quantiles
        z = [r["target_ret"] / math.sqrt(r["ewma_var"]) for r in rows
             if r["ewma_var"] and r["target_ret"] is not None]
        self.zq = _centred(z, BAND)
        self.zq50 = _centred(z, BAND50)
        return self

    def contributions(self, row):
        keys = [k for k, _ in FEATURES]
        return {k: self.w[j + 1] * (row[k] - self.mean[j]) / self.sd[j] for j, k in enumerate(keys)}

    def p_up(self, row):
        return _sigmoid(self.w[0] + sum(self.contributions(row).values()))


def _centred(values, band):
    """Range quantiles centred on no change: +/- the size of move that covers the band's share.

    Until 31 Dec 2026 the two ends were separate quantiles, which had learned the 2024-25 rally and
    leaned about Rs 20 upward on 22K although the site says it does not predict direction. (Tested
    11 Jan 2024 - 31 Dec 2026: interval score slightly worse overall, 3.247 vs 3.222, slightly
    better since mid-Jan 2026; coverage 50% either way. Centred to match what the page claims.)"""
    m = _quantile(sorted(abs(v) for v in values), band[1] - band[0])
    return -m, m


def _quantile(sorted_vals, q):
    i = q * (len(sorted_vals) - 1)
    lo, hi = math.floor(i), math.ceil(i)
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (i - lo)


# ---------------------------------------------------------------- walk-forward backtest
def backtest(rows):
    rows = [r for r in rows if r["target_up"] is not None and r["ewma_var"]]
    out, model = [], None
    for i in range(MIN_TRAIN, len(rows)):
        if model is None or (i - MIN_TRAIN) % RETRAIN_EVERY == 0:
            model = Model().fit(rows[:i])
        r = rows[i]
        sig = math.sqrt(r["ewma_var"])
        out.append({
            "date": r["date"], "p_up": model.p_up(r), "base_rate": model.base_rate,
            "up": r["target_up"], "ret": r["target_ret"],
            "lo": model.zq[0] * sig, "hi": model.zq[1] * sig,
            "lo_normal": -1.2816 * sig, "hi_normal": 1.2816 * sig,
        })
    return out


def score(bt):
    n = len(bt)
    ups = sum(b["up"] for b in bt)

    def brier(ps):
        return statistics.fmean((p - b["up"]) ** 2 for p, b in zip(ps, bt))

    def logloss(ps):
        return -statistics.fmean(math.log(p if b["up"] else 1 - p) for p, b in zip(ps, bt))

    model_p = [b["p_up"] for b in bt]
    base_p = [b["base_rate"] for b in bt]
    acc = statistics.fmean(int((p > 0.5) == bool(b["up"])) for p, b in zip(model_p, bt))
    return {
        "test_days": n,
        "test_from": bt[0]["date"], "test_to": bt[-1]["date"],
        "share_up_days": round(ups / n, 3),
        "accuracy_model": round(acc, 3),
        "accuracy_always_up": round(ups / n, 3),
        "accuracy_std_error": round(math.sqrt(0.25 / n), 3),
        "brier_model": round(brier(model_p), 4),
        "brier_base_rate": round(brier(base_p), 4),
        "logloss_model": round(logloss(model_p), 4),
        "logloss_base_rate": round(logloss(base_p), 4),
        "band80_coverage_empirical": round(statistics.fmean(int(b["lo"] <= b["ret"] <= b["hi"]) for b in bt), 3),
        "band80_coverage_normal": round(statistics.fmean(
            int(b["lo_normal"] <= b["ret"] <= b["hi_normal"]) for b in bt), 3),
    }


# ---------------------------------------------------------------- the published INR band
def backtest_inr(rates, start="2024-01-11", band=None):
    """Coverage of the band exactly as published: 24K INR rate, gold and rupee EWMA
    volatility combined through the duty structure, empirical gold quantiles (expanding).

    rates: india_rate rows (date, usd_oz, usd_inr, tariff_usd_10g, world_value_inr_10g,
    24k_ex_gst_10g), date-ordered. Outcome: log change of the 24K rate to the next row.
    """
    vg = vf = None
    zs, hits, n = [], 0, 0
    for a, b in zip(rates, rates[1:]):
        if vg is not None and vf is not None and a["date"] >= start and len(zs) > 250 \
                and b["date"] not in SPLICE_DATES:
            zlo, zhi = _centred(zs, band or BAND)
            w = a["world_value_inr_10g"] / a["24k_ex_gst_10g"] if a["tariff_usd_10g"] else 1.0
            sig = math.sqrt(w * w * vg + vf)
            out = math.log(b["24k_ex_gst_10g"] / a["24k_ex_gst_10g"])
            hits += zlo * sig <= out <= zhi * sig
            n += 1
        rg = math.log(b["usd_oz"] / a["usd_oz"])
        rf = math.log(b["usd_inr"] / a["usd_inr"])
        if b["date"] not in SPLICE_DATES:
            if vg:
                zs.append(rg / math.sqrt(vg))
            vg = rg * rg if vg is None else LAMBDA * vg + (1 - LAMBDA) * rg * rg
        if rf:  # carried FX days have no new information
            vf = rf * rf if vf is None else LAMBDA * vf + (1 - LAMBDA) * rf * rf
    return {"days": n, "coverage": round(hits / n, 3) if n else None}
