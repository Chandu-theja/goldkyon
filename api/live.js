// Live world gold price for the page: one upstream call to xaus.com per minute per region,
// shared by every visitor through the CDN cache (xaus.com fair use: cache at least 60 s).
const BASE = "https://xaus.com/api/v1";

module.exports = async (req, res) => {
  try {
    const get = (q) => fetch(`${BASE}/spot?${q}`, { headers: { "User-Agent": "GoldKyon-live/0.1" } })
      .then((r) => { if (!r.ok) throw new Error(`xaus ${r.status}`); return r.json(); });
    const [usd, inr] = await Promise.all([get("compact=1"), get("currency=INR&unit=gram&compact=1")]);
    const usd_oz = Number(usd.spot_usd_oz);
    const usd_inr = Number(inr.xau.price) / Number(inr.per_gram_usd);
    const fx_stale = Boolean(inr.fx_stale);
    if (!(usd_oz > 0) || !(usd_inr > 0) || fx_stale || usd.stale) throw new Error("bad or stale upstream data");
    res.setHeader("Cache-Control", "public, max-age=30, s-maxage=60, stale-while-revalidate=60");
    res.status(200).json({ usd_oz, usd_inr: Math.round(usd_inr * 10000) / 10000,
      as_of: usd.price_as_of || usd.updated_at, source: "xaus.com" });
  } catch (e) {
    res.setHeader("Cache-Control", "public, max-age=0, s-maxage=30");
    res.status(502).json({ error: "live price unavailable" });
  }
};
