// Live world gold price for the page: the CDN caches this for 60 s, so every visitor shares one
// set of upstream calls a minute per region (xaus.com fair use: cache at least 60 s).
// Returns the spot price, the rupee rate, recent daily closes and the last 48 h of 5-minute prices
// (xaus.com's own recordings): the page takes the 09:30 IST price from them for the board rates.
const BASE = "https://xaus.com/api/v1";
const UA = { headers: { "User-Agent": "GoldKyon-live/0.2" } };

const get = (path) => fetch(`${BASE}/${path}`, { ...UA, signal: AbortSignal.timeout(8000) }).then((r) => {
  if (!r.ok) throw new Error(`xaus ${r.status}`);
  return r.json();
});

export default async function handler(req, res) {
  try {
    const [spot, hist, intra] = await Promise.all([
      get("spot?currency=INR&unit=gram&compact=1"),
      get("history?days=10").catch(() => null),
      get("intraday?hours=48").catch(() => null),
    ]);
    const usd_oz = Number(spot.spot_usd_oz);
    const usd_inr = Number(spot.xau.price) / Number(spot.per_gram_usd);
    if (!(usd_oz > 0) || !(usd_inr > 0) || spot.fx_stale || spot.stale) throw new Error("bad or stale upstream data");
    const as_of = spot.price_as_of || spot.updated_at;
    const points = intra && Array.isArray(intra.points)
      ? intra.points.filter((p) => p.p > 0).map((p) => [p.t, Math.round(p.p * 100) / 100]) : [];
    // xaus records a point every 5 minutes only while the market trades: the last one is the last trade
    const last_trade = points.length ? new Date(points[points.length - 1][0] * 1000).toISOString() : as_of;
    // previous close = the last daily close dated before the last trading day (UTC, as xaus dates
    // them), so at the weekend the change shown is Friday's move, not zero
    let prev_close = null;
    if (hist && Array.isArray(hist.points)) {
      const day = String(last_trade).slice(0, 10);
      const before = hist.points.filter((p) => p.c && p.d < day);
      if (before.length) prev_close = { date: before[before.length - 1].d, usd_oz: Number(before[before.length - 1].c) };
    }
    res.setHeader("Cache-Control", "public, max-age=20, s-maxage=60, stale-while-revalidate=60");
    const closes = hist && Array.isArray(hist.points)
      ? hist.points.filter((p) => p.c).map((p) => [p.d, Number(p.c)]) : [];
    res.status(200).json({ usd_oz, usd_inr: Math.round(usd_inr * 10000) / 10000, as_of, last_trade,
      prev_close, closes, points, source: "xaus.com" });
  } catch (e) {
    res.setHeader("Cache-Control", "public, max-age=0, s-maxage=30");
    res.status(502).json({ error: "live price unavailable" });
  }
};
