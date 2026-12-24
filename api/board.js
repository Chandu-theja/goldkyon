// Today's board rate as the jewellers themselves publish it, for the page to show once it is out
// (shops post it around 09:25-09:45 IST). The CDN caches this for 5 minutes, so every visitor
// shares one set of reads per region: about 12 polite requests an hour to each shop.
//
// Sources (checked 24 Dec 2026: terms and robots allow reading the rate; named in plain text,
// never their logos, markup or links where their terms object):
// - Lalithaa Jewellery: one rate per state with the time it was set (Andhra Pradesh -> Tirupati,
//   Tamil Nadu -> Chennai). The only source that says WHEN the rate was set.
// - GRT Jewellers and Khazana Jewellery (Chennai): home-page figures, no timestamp.
const UA = "GoldKyon-check/1.0 (+https://goldkyon.vercel.app; reads the published gold rate a few times an hour)";
const LALITHAA = "https://api.lalithaajewellery.com/public/pricings/latest?state_id=";
const STATES = { AP: "a8ed6ea8-50ce-40c4-b4ae-68b0207e93da", TN: "df30f5aa-75b6-4766-8317-25cf4eaf43a6" };
const sane = (v) => Number.isFinite(v) && v > 5000 && v < 50000;

async function text(url) {
  const r = await fetch(url, { headers: { "User-Agent": UA }, signal: AbortSignal.timeout(8000) });
  if (!r.ok) throw new Error(`${r.status}`);
  return r.text();
}

async function lalithaa(state) {
  const d = JSON.parse(await text(LALITHAA + STATES[state])).data.prices;
  const k22 = d.gold_22kt, k24 = d.gold_24kt;
  if (!k22 || !sane(k22.price)) throw new Error("no 22K");
  // rate_datetime is local Indian time without a zone, e.g. "2026-12-24T09:41:00"
  return { "22k": k22.price, "24k": k24 && sane(k24.price) ? k24.price : null, set_ist: k22.rate_datetime };
}

async function grt() {
  const t = await text("https://www.grtjewels.com/");
  const out = {};
  for (const m of t.matchAll(/purity\\?"\s*:\s*\\?"(\d+) KT\\?"\s*,\s*\\?"amount\\?"\s*:\s*(\d+)/g)) {
    const k = `${m[1]}k`;
    if (["22k", "24k", "18k"].includes(k) && !(k in out)) out[k] = Number(m[2]);
  }
  if (!sane(out["22k"])) throw new Error("no 22K");
  return out;
}

async function khazana() {
  const t = (await text("https://www.khazanajewellery.com/")).replace(/<[^>]+>/g, " ");
  const m = t.match(/GOLD\s*-\s*22KT[^₹R]{0,40}(?:₹|Rs\.?)\s*([\d,]+(?:\.\d+)?)/);
  const v = m ? Number(m[1].replace(/,/g, "")) : NaN;
  if (!sane(v)) throw new Error("no 22K");
  return { "22k": v };
}

export default async function handler(req, res) {
  const names = ["lalithaa_ap", "lalithaa_tn", "grt", "khazana"];
  const got = await Promise.allSettled([lalithaa("AP"), lalithaa("TN"), grt(), khazana()]);
  const out = { read_at: new Date().toISOString() };
  got.forEach((g, i) => { out[names[i]] = g.status === "fulfilled" ? g.value : null; });
  res.setHeader("Cache-Control", "public, max-age=60, s-maxage=300, stale-while-revalidate=300");
  res.status(200).json(out);
}
