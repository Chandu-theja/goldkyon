"""Static website from data/exports/latest.json.

    python -m goldkyon.site            -> writes site/
    python3 -m http.server -d site 8000  -> http://localhost:8000

No frameworks, no CDN, no tracking. Charts are inline SVG drawn here.
"""
import csv
import datetime as dt
import hashlib
import html
import json
from pathlib import Path

from . import board

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "data" / "exports" / "latest.json"
REPORTS = ROOT / "config" / "board_rate_reports.csv"
OUT = ROOT / "site"
KARATS = [("22k", "22K", "91.6%, most jewellery"), ("24k", "24K", "99.9% pure"), ("18k", "18K", "75%, studded jewellery")]
CITY, CITY_STATE = board.CITY, board.CITY_STATE
REPORT_URL = ("https://github.com/Chandu-theja/goldkyon/issues/new?title=Tirupati+board+rate"
              "&body=Date%3A%0AShop+or+area%3A%0AKarat+(22K%2F24K%2F18K)%3A%0ABoard+rate+per+gram+before+GST%3A")
PURITY = {"24k": 1.0, "22k": 0.916, "18k": 0.75}


# ------------------------------------------------------------------ formatting
def inr(x, decimals=0):
    """Indian digit grouping: 128927 -> 1,28,927."""
    neg = x < 0
    s = f"{abs(x):.{decimals}f}"
    whole, _, frac = s.partition(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        whole = ",".join(parts + [tail])
    return ("-" if neg else "") + "₹" + whole + (("." + frac) if frac else "")


def signed_inr(x):
    return ("+" if x > 0 else "−" if x < 0 else "±") + inr(abs(x))


def day(date, fmt="%a %-d %b %Y"):
    return dt.date.fromisoformat(date).strftime(fmt)


def fx_label(src):
    if src.startswith("xaus live"):
        return "market rate, updated once a day"
    if "carried from" in src:
        return "official rate of " + day(src.split("carried from ")[1].rstrip(")"), "%-d %b") + ", latest published"
    if src.startswith("ECB"):
        return "official rate, European Central Bank"
    return "official rate, Federal Reserve"


def esc(s):
    return html.escape(str(s))


# ------------------------------------------------------------------ board-rate estimates
def city_premium(d, city=None, state=None):
    """(premium, basis) for a place, as the forecast step computed it (see goldkyon.board)."""
    bp = d.get("board_premiums", {}).get(city or CITY)
    return (bp["premium"], bp["basis"]) if bp else None


# ------------------------------------------------------------------ chart
def price_chart(d, w=760, h=260):
    hist = d["history"]
    lo_f, hi_f = d["forecast"]["low"]["24k"]["with_gst_1g"], d["forecast"]["high"]["24k"]["with_gst_1g"]
    vals = [p["k24_with_gst_1g"] for p in hist]
    vmin, vmax = min(vals + [lo_f]), max(vals + [hi_f])
    pad = (vmax - vmin) * 0.08
    vmin, vmax = vmin - pad, vmax + pad
    L, R, T, B = 64, 70, 16, 30
    n = len(hist)

    def x(i):
        return L + (w - L - R) * i / n          # the extra slot at n is "tomorrow"

    def y(v):
        return T + (h - T - B) * (1 - (v - vmin) / (vmax - vmin))

    pts = " ".join(f"{x(i):.1f},{y(v):.1f}" for i, v in enumerate(vals))
    parts = [f'<svg viewBox="0 0 {w} {h}" role="img" aria-label="24K gold price per gram with GST, last 12 months, and tomorrow\'s likely range" class="chart">']
    step = (vmax - vmin) / 4
    for k in range(5):
        v = vmin + step * k
        parts.append(f'<line x1="{L}" x2="{w - R}" y1="{y(v):.1f}" y2="{y(v):.1f}" class="grid"/>'
                     f'<text x="{L - 8}" y="{y(v) + 4:.1f}" class="axis" text-anchor="end">{inr(round(v, -1))}</text>')
    seen = set()
    for i, p in enumerate(hist):
        m = p["date"][:7]
        if m not in seen and p["date"][8:] <= "07":
            seen.add(m)
            parts.append(f'<text x="{x(i):.1f}" y="{h - 8}" class="axis" text-anchor="middle">{day(p["date"], "%b")}</text>')
    idx = {p["date"]: i for i, p in enumerate(hist)}
    for c in d["duty_changes"]:
        if c["date"] in idx:
            xi = x(idx[c["date"]])
            parts.append(f'<line x1="{xi:.1f}" x2="{xi:.1f}" y1="{T}" y2="{h - B}" class="event"/>'
                         f'<text x="{xi + 4:.1f}" y="{T + 10}" class="eventlabel">import duty {c["from_pct"]:g}% → {c["to_pct"]:g}%</text>')
    parts.append(f'<polyline points="{pts}" class="line"/>')
    xt = x(n)
    parts.append(f'<line x1="{xt:.1f}" x2="{xt:.1f}" y1="{y(hi_f):.1f}" y2="{y(lo_f):.1f}" class="whisker"/>'
                 f'<line x1="{xt - 6:.1f}" x2="{xt + 6:.1f}" y1="{y(hi_f):.1f}" y2="{y(hi_f):.1f}" class="whisker"/>'
                 f'<line x1="{xt - 6:.1f}" x2="{xt + 6:.1f}" y1="{y(lo_f):.1f}" y2="{y(lo_f):.1f}" class="whisker"/>'
                 f'<circle cx="{x(n - 1):.1f}" cy="{y(vals[-1]):.1f}" r="3.5" class="dot"/>'
                 f'<text x="{xt + 10:.1f}" y="{y((hi_f + lo_f) / 2) + 4:.1f}" class="axis">next day</text>')
    # the point under the finger or cursor: moved by the page script (chartHover)
    parts.append(f'<g id="chp" style="display:none"><line y1="{T}" y2="{h - B}" class="hair"/><circle r="5" class="dot"/></g></svg>')
    data = {"w": w, "L": L, "R": R, "T": T, "H": h - T - B, "min": round(vmin, 2), "max": round(vmax, 2),
            "pts": [[p["date"], round(p["k24_with_gst_1g"])] for p in hist]}
    return (f'<div class="cwrap" id="chart" tabindex="0" aria-label="Price history: use the left and right arrow keys to read each day">'
            f'<div id="chtip" role="status" hidden></div>{"".join(parts)}</div><script>window.GKC={json.dumps(data)};</script>')


# ------------------------------------------------------------------ page parts
CSS = """
#bg{position:absolute;top:0;left:0;right:0;height:640px;z-index:-1;overflow:hidden;pointer-events:none;
background:radial-gradient(60% 80% at 70% 0%,rgba(226,166,58,.45),transparent 70%),radial-gradient(55% 70% at 15% 10%,rgba(239,197,113,.55),transparent 70%);
-webkit-mask-image:linear-gradient(#000 65%,transparent);mask-image:linear-gradient(#000 65%,transparent)}
.hero{position:relative;overflow:hidden}.hero .shine{position:absolute;top:-20%;left:0;width:35%;height:140%;pointer-events:none;
background:linear-gradient(100deg,transparent,rgba(255,255,255,.22),transparent);transform:translateX(-120%) skewX(-12deg)}
.card,.rate,.fc>*,.drv,.live{transition:translate .25s ease,box-shadow .25s ease}
@media(hover:hover){.card:hover,.rate:hover,.fc>*:hover,.drv:hover,.live:hover{translate:0 -3px;box-shadow:0 10px 28px rgba(120,80,20,.12)}}
#bg canvas{opacity:0;transition:opacity 1.2s}#bg.vanta-on canvas{opacity:1}
body{position:relative}
:root{--ink:#1d1b17;--muted:#6b665c;--line:#e7e2d8;--bg:#fbf9f5;--card:#fff;--gold:#a8741a;--up:#1f7a4d;--down:#b3412e}
*{box-sizing:border-box}body{margin:0;font:16px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;color:var(--ink);background:var(--bg)}
a{color:var(--gold)}header,main,footer{max-width:860px;margin:0 auto;padding:0 20px}
header{display:flex;justify-content:space-between;align-items:baseline;padding-top:22px}
.brand{font-weight:700;font-size:20px;letter-spacing:-.01em;text-decoration:none;color:var(--ink)}.brand span{color:var(--gold)}
nav a{margin-left:18px;color:var(--muted);text-decoration:none;font-size:15px}
h1{font-size:28px;line-height:1.2;margin:28px 0 4px;letter-spacing:-.02em}h2{font-size:19px;margin:36px 0 10px}
.asof{color:var(--muted);font-size:14px;margin:0 0 18px}
.top{display:grid;grid-template-columns:1fr 300px;gap:20px;align-items:start}
.live{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px 14px;margin-top:22px;font-variant-numeric:tabular-nums}
.lh{display:flex;align-items:center;gap:7px;font-size:14px}.lh b{white-space:nowrap}
.lt{color:var(--muted);font-size:12px;margin:0 0 4px 15px}
.ldot{width:8px;height:8px;border-radius:50%;background:#b9b2a5;flex:none}.ldot.on{background:var(--up);animation:pulse 2s infinite}
@keyframes pulse{0%{box-shadow:0 0 0 0 rgba(31,122,77,.5)}70%{box-shadow:0 0 0 7px rgba(31,122,77,0)}100%{box-shadow:0 0 0 0 rgba(31,122,77,0)}}
.lr{display:grid;grid-template-columns:34px auto 1fr;align-items:baseline;gap:6px;padding:3px 0}
.lk{font-weight:700;font-size:13px;color:var(--muted)}.lv{font-size:20px;font-weight:700;letter-spacing:-.01em;border-radius:4px;padding:0 2px}
.lc{font-size:12.5px;text-align:right;white-space:nowrap}
.lv.fu{animation:fu 1.2s}.lv.fd{animation:fd 1.2s}
@keyframes fu{0%{background:rgba(31,122,77,.22)}100%{background:transparent}}@keyframes fd{0%{background:rgba(179,65,46,.22)}100%{background:transparent}}
.spark{width:100%;height:60px;display:block;margin:6px 0 2px}.spark .sref{stroke:#b9b2a5;stroke-dasharray:3 3;stroke-width:1;vector-effect:non-scaling-stroke}
.lm{font-size:12px;color:var(--muted);margin-top:3px}
.toggle{display:inline-flex;border:1px solid var(--line);border-radius:8px;overflow:hidden;margin-bottom:12px}
.toggle button{border:0;background:var(--card);padding:6px 12px;font:inherit;font-size:14px;cursor:pointer;color:var(--muted)}
.toggle button.on{background:var(--ink);color:#fff}
.rates{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}
.rate{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px}
.rate .k{font-weight:700}.rate .p{color:var(--muted);font-size:13px}
.rate .v{font-size:28px;font-weight:700;letter-spacing:-.02em;margin:6px 0 0;font-variant-numeric:tabular-nums}
.rate .sub{font-size:13px;color:var(--muted);font-variant-numeric:tabular-nums}
.rate .board{margin-top:10px;padding-top:10px;border-top:1px dashed var(--line);font-size:13px;color:var(--muted)}
.hero{background:linear-gradient(135deg,#7a1f1f,#a8741a);color:#fff;border-radius:14px;padding:20px 22px;margin:6px 0 4px}
.hero .hk{font-weight:600;opacity:.9}.hero .hv{font-size:38px;font-weight:800;letter-spacing:-.02em;font-variant-numeric:tabular-nums;margin:4px 0}
.hero .hv .u{font-size:16px;font-weight:500;opacity:.85}.hero .hs{font-size:15px;font-variant-numeric:tabular-nums}
.hero .est{font-size:12px;font-weight:600;background:rgba(255,255,255,.18);border-radius:10px;padding:1px 8px;margin-left:4px;vertical-align:2px}
.hero .est.pub{background:#fff;color:#7a1f1f}
.hero .bchg{font-size:15px;font-weight:600;letter-spacing:0;margin-left:6px}.hero .bchg.up,.hero .bchg.down{color:#fff}
.hero.alt{background:linear-gradient(135deg,#3b3326,#6f5a35)}.hero .tm{margin-top:6px}.hero a{color:#fff;font-weight:600}.hero summary{cursor:pointer}.hero .hrec{margin:6px 0 0}.hero .rec{margin-top:8px;color:#fff}.hero .rec th,.hero .rec td{border-color:rgba(255,255,255,.3);color:#fff;padding:4px 6px}.hero .hn{font-size:13px;opacity:.85;margin-top:10px;border-top:1px solid rgba(255,255,255,.3);padding-top:10px}
.fc .wide{margin-top:6px}
.pts{margin:16px 0 0;padding-left:20px;font-size:16px}.pts li{margin:0 0 10px}.pts li::marker{color:var(--gold)}.more.tested{margin-top:6px}.tested .pts{margin-top:4px;font-size:14px;color:var(--muted)}
.cin{display:grid;grid-template-columns:repeat(4,1fr);gap:12px}.cin label{font-size:13px;color:var(--muted);display:block;min-width:0}
.calc input,.calc select{width:100%;min-width:0;min-height:44px;margin-top:4px;padding:8px 10px;font:inherit;font-size:16px;color:var(--ink);background:var(--card);border:1px solid var(--line);border-radius:8px}
.cm{display:grid;grid-template-columns:1fr 1.5fr;gap:6px}.cq{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0 16px}
.cq button{min-height:40px;padding:6px 12px;font:inherit;font-size:14px;border:1px solid var(--line);border-radius:8px;background:var(--bg);color:var(--ink);cursor:pointer}
.calc .why>div:nth-child(even){text-align:right}#ctot{font-size:20px}
.more{margin-top:32px}.more>summary{cursor:pointer;font-weight:600;padding:10px 0}.more .toggle{margin-top:4px}
.up{color:var(--up)}.down{color:var(--down)}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:18px}
.why{display:grid;grid-template-columns:1fr auto;gap:6px 18px;font-variant-numeric:tabular-nums}
.why .total{border-top:1px solid var(--line);padding-top:6px;font-weight:700}
.fc{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}
.fc .v{font-size:20px;font-weight:700;font-variant-numeric:tabular-nums}
.note{font-size:14px;color:var(--muted)}
.drivers{display:grid;grid-template-columns:repeat(2,1fr);gap:12px}
.drv{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px}
.drv .top{display:flex;justify-content:space-between;gap:8px;font-weight:600}
.drv .tag{font-size:13px;font-weight:600;white-space:nowrap}.drv p{margin:6px 0 0;font-size:14px;color:var(--muted)}
.cwrap{position:relative;touch-action:pan-y;cursor:crosshair}.chart{width:100%;height:auto;display:block}.chart .hair{stroke:var(--muted);stroke-dasharray:3 3}
#chtip{position:absolute;top:0;padding:8px 10px;border-radius:8px;background:var(--ink);color:#fff;font-size:13px;line-height:1.45;white-space:nowrap;pointer-events:none;font-variant-numeric:tabular-nums}.chart .grid{stroke:var(--line)}.chart .axis{fill:var(--muted);font-size:11px}
.chart .line{fill:none;stroke:var(--gold);stroke-width:2}.chart .dot{fill:var(--gold)}
.chart .whisker{stroke:var(--ink);stroke-width:2}.chart .event{stroke:#c9c2b4;stroke-dasharray:3 3}.chart .eventlabel{fill:var(--muted);font-size:10px}
table{width:100%;border-collapse:collapse;font-size:14px;font-variant-numeric:tabular-nums}th,td{text-align:left;padding:6px 8px;border-bottom:1px solid var(--line)}th{color:var(--muted);font-weight:600}
footer{margin:48px auto 40px;font-size:13px;color:var(--muted);border-top:1px solid var(--line);padding-top:16px}
/* phones: the shop rate comes first, the live world-price box after it */
@media(max-width:720px){main{display:flex;flex-direction:column}main>*{order:3;min-width:0}.top{display:contents}.top>div{order:0}main>.hero{order:1}.live{order:2;margin:10px 0 0}}
/* phones: the reading sits above the graph, not on top of it */
@media(max-width:640px){#chtip{position:static;padding:0 0 8px;background:none;color:var(--ink);font-size:15px;white-space:normal}.hero .hv .bchg{display:block;margin:0;line-height:1.5}.cin{grid-template-columns:1fr 1fr}.cin label:last-child{grid-column:1/-1}.rates,.fc{grid-template-columns:1fr}.drivers{grid-template-columns:1fr}h1{font-size:24px}nav a{margin-left:12px}}
"""

JS = r"""
document.querySelectorAll('[data-gst]').forEach(b=>b.addEventListener('click',()=>{
 const on=b.dataset.gst;document.querySelectorAll('[data-gst]').forEach(x=>x.classList.toggle('on',x.dataset.gst===on));
 document.querySelectorAll('[data-with]').forEach(e=>{e.textContent=on==='with'?e.dataset.with:e.dataset.ex});
 document.querySelectorAll('.gstlabel').forEach(e=>{e.textContent=on==='with'?'with 3% GST':'before GST'});
}));
// Live feed (our /api/live, CDN-cached 60 s). Everything for today is computed here from it, so the
// page is right even when the scheduled rebuild runs late:
//  - board rates: our 09:30 IST rate (when associations set the board) + each place's margin,
//    fixed for the day like the shop boards;
//  - market rates, changes, tomorrow's ranges and the live box: from the live price.
(()=>{const g=window.GK;if(!g)return;
const P={'24k':1,'22k':0.916,'18k':0.75};
const inr=v=>'₹'+Math.round(Math.abs(v)).toLocaleString('en-IN');
const sg=v=>{v=Math.round(v);return (v>0?'+':v<0?'−':'±')+inr(v)};
const r5=v=>Math.round(v/5)*5;
const gst=()=>{const b=document.querySelector('[data-gst].on');return b?b.dataset.gst:'ex'};
const L24=(usd,fx)=>{const w=usd/31.1034768*10*fx,a=g.tariff?g.tariff*fx:w;return (w+a*g.duty/100)/10};
const ist=ms=>new Date(ms+19800000);
const hhmm=ms=>ist(ms).toISOString().slice(11,16);
const dstr=(d,yr)=>{const t=new Date(d+'T00:00:00Z');return t.toLocaleDateString('en-GB',{timeZone:'UTC',weekday:'short',day:'numeric',month:'short',year:yr?'numeric':undefined}).replace(',','')};
const addDay=(d,n)=>{const t=new Date(d+'T00:00:00Z');t.setUTCDate(t.getUTCDate()+n);return t.toISOString().slice(0,10)};
const dow=d=>new Date(d+'T00:00:00Z').getUTCDay();
const prevBoardDay=d=>{d=addDay(d,-1);return dow(d)===0?addDay(d,-1):d};
const nextBoardDay=d=>{d=addDay(d,1);return dow(d)===0?addDay(d,1):d};
const $=s=>document.querySelectorAll(s);
// Same as board.range_frac: gold trading hours left until the next board setting (09:30 IST on the
// next board day), as a share of a 23-hour trading day, kept between 0.25 and 2.
const goldOpen=ms=>{const t=new Date(ms),wd=t.getUTCDay(),h=t.getUTCHours(),md=(t.getUTCMonth()+1)*100+t.getUTCDate();
 const brk=(md>=310&&md<1103)?21:22;if(md===1225||md===101)return false;
 if(wd===6||(wd===5&&h>=brk)||(wd===0&&h<brk+1))return false;return h!==brk};
function rangeFrac(now){const td=ist(now).toISOString().slice(0,10);
 const nd=nextBoardDay(dow(td)===0?addDay(td,-1):td),end=Date.parse(nd+'T04:00:00Z');
 // a weekend in between adds a quarter-day (board.WEEKEND_FRAC)
 let hrs=0,wk=0;for(let t=now;t<end;t+=900000){if(goldOpen(t))hrs+=0.25;if(new Date(t).getUTCDay()===0)wk=0.25}
 return Math.min(2,Math.max(0.25,hrs/23+wk))}
const rng=(now,z)=>{const s=g.sig*Math.sqrt(rangeFrac(now));return [g.shift*Math.exp(z[0]*s),g.shift*Math.exp(z[1]*s)]};
// shop margin for board day `d`: days after the last build's own day also use that day's reading
const prem=(c,d)=>g.premDay&&g.premNext&&g.premNext[c]&&d>g.premDay?g.premNext[c]:g.prem[c];
let lastL=null;
// Previous close, valued with that day's rupee rate and duty: the one baseline for every 'change'.
// rup = the part of the change since then that comes from the rupee (null when its rate is unknown).
function base(r,now){const p=r.prev_close;if(!p)return null;
 const d=Object.keys(g.mfx||{}).filter(x=>x<=p.date).sort().pop(),fx=d?g.mfx[d]:r.usd_inr;
 const dut=ist(now).toISOString().slice(0,10)===g.base_date?g.dutychg:0,at=L24(p.usd_oz,fx);
 return {ref:at-dut,rup:d?L24(p.usd_oz,r.usd_inr)-at:null,dut,date:p.date}}
function setBoth(e,ex,f){e.dataset.ex=f(ex);e.dataset.with=f(ex*1.03);e.textContent=gst()==='with'?e.dataset.with:e.dataset.ex}
// world price the board for `day` was set from: last 5-minute recording at or before 04:00 UTC,
// else (older than the 48 h of recordings) the last daily close before that day
function setPrice(day,r){const t=Date.parse(day+'T04:00:00Z')/1000,pts=r.points||[];
 let best=null;for(const p of pts){if(p[0]<=t+300)best=p}
 // a recording gap: no price within 15 min of 09:30 although the market was open -> don't guess
 if(best&&t-best[0]>900&&goldOpen(t*1000))best=null;
 if(best&&pts.length&&pts[0][0]<=t)return best[1];
 let c=null;for(const x of (r.closes||[])){if(x[0]<day)c=x[1]}return c}
// our 24K market rate (before GST, per gram) at 09:30 IST on `day`: the recorded one when the
// pipeline has it (same rupee rate it was calibrated with), else from the 5-minute prices
const r24At=(day,r)=>{if(g.mornings&&g.mornings[day])return g.mornings[day];
 if(!r||!(r.points&&r.points.length))return null;const p=setPrice(day,r);return p?L24(p,r.usd_inr)*(day>g.base_date?g.shift||1:1):null};  // shift: duty/tariff value already notified for the next day
// board rates the way GRT sets them: 22K in Rs 5 steps, 24K = 22K/0.916, 18K = 22K x 0.75/0.916
const kar=k22=>({'22k':k22,'24k':Math.round(k22/0.916),'18k':Math.round(k22*0.75/0.916)});
let pub=null; // /api/board: the rates the jewellers have published
// the published rate for place c on board day `day`, or null while it isn't out. Lalithaa's rate
// carries its date. GRT's page has none, so it counts as today's only when it equals Lalithaa's
// rate dated today, or has changed from the last rate the shops posted: an unchanged page may just
// mean nobody has posted (a holiday).
const lalFor=c=>pub&&(c==='Tirupati'?pub.lalithaa_ap:pub.lalithaa_tn);
function pubFor(c,day,now){if(!pub)return null;
 const p=ist(now),today=p.toISOString().slice(0,10),mins=p.getUTCHours()*60+p.getUTCMinutes();
 const lal=lalFor(c),lalOk=!!(lal&&lal.set_ist&&lal.set_ist.slice(0,10)===day);
 const st=c==='Tirupati'?'Andhra Pradesh':'Tamil Nadu',G=pub.grt&&pub.grt['22k'];
 const known=(g.pub&&g.pub[c])||{},last=Object.keys(known).filter(d=>d<day).sort().pop();
 const changed=mins>=615&&last&&G!==known[last]&&!!lal&&G!==lal['22k'];
 if(c==='Chennai'&&G&&day===today&&mins>=570&&(lalOk?G===lal['22k']:changed)){
  const k=Object.assign(kar(G),pub.grt);
  return {k,src:'GRT Jewellers',when:null,
   also:(pub.khazana?'Khazana ₹'+pub.khazana['22k'].toLocaleString('en-IN'):'')+(lalOk?(pub.khazana?' · ':'')+'Lalithaa ₹'+lal['22k'].toLocaleString('en-IN')+' (at '+t12(lal.set_ist.slice(11,16))+')':'')}}
 if(lalOk){const k=kar(lal['22k']);if(lal['24k'])k['24k']=lal['24k'];
  return {k,src:'Lalithaa Jewellery ('+st+')',when:lal.set_ist.slice(11,16),noK18:true,
   also:c==='Chennai'&&G===lal['22k']?'GRT ₹'+lal['22k'].toLocaleString('en-IN'):''}}
 return null}
// The last rate the shops posted, when `day` has none: before 9:30 AM, from 1 PM on (nothing was
// posted: usually a holiday) and on Sundays. Only from Lalithaa's own dated rate.
function lastPosted(c,day,now){const p=ist(now),mins=p.getUTCHours()*60+p.getUTCMinutes(),lal=lalFor(c);
 if(!lal||!lal.set_ist||!(lal.set_ist.slice(0,10)<day))return null;
 if(!(mins<570||mins>=780||p.getUTCDay()===0))return null;
 const k=kar(lal['22k']);if(lal['24k'])k['24k']=lal['24k'];return {k,on:lal.set_ist.slice(0,10)}}
const t12=hm=>{let [h,m]=hm.split(':').map(Number);return (h%12||12)+':'+String(m).padStart(2,'0')+(h<12?' AM':' PM')};
function boards(r,L,now){
 const p=ist(now),today=p.toISOString().slice(0,10),mins=p.getUTCHours()*60+p.getUTCMinutes();
 const nd=nextBoardDay(dow(today)===0?addDay(today,-1):today);
 let day=today,note;
 if(dow(today)===0){day=addDay(today,-1);note='Sunday: shops keep Saturday’s rate (set 9:30 AM, '+dstr(day)+').'}
 else if(mins<570){day=prevBoardDay(today);note='Today’s rate is set around 9:30 AM. Showing the rate set '+dstr(day)+'.'}
 else note='Estimated from the gold price at 9:30 AM, when the rate is set; shops usually publish it by about 9:45 AM, and the published rate replaces this as soon as it is out.';
 const pd=r24At(day,r),pdy=r24At(prevBoardDay(day),r);
 for(const c in g.prem){const m=1+prem(c,day),P_=pubFor(c,day,now),est=pd?kar(r5(pd*.916*m)):null;
  const old=P_?null:lastPosted(c,day,now)||(est?null:(()=>{const q=(g.pub&&g.pub[c])||{},d=Object.keys(q).filter(x=>x<=day).sort().pop();return d?{k:kar(q[d]),on:d}:null})());
  const k=P_?P_.k:old?old.k:est;if(!k)continue;
  $('[data-bp="'+c+'"]').forEach(e=>{const v=k[e.dataset.bk]||kar(k['22k'])[e.dataset.bk];e.textContent=inr(v);e.dataset.v=v});
  $('[data-bstate="'+c+'"]').forEach(e=>{e.textContent=P_?'published':old?'last posted '+dstr(old.on):'estimated';e.classList.toggle('pub',!!P_)});
  const prevPub=g.pub&&g.pub[c]&&g.pub[c][prevBoardDay(day)],prevEst=pdy?r5(pdy*.916*(1+prem(c,prevBoardDay(day)))):null,prev=P_?(prevPub||null):old?null:prevEst; // never published vs estimated
  $('[data-bchg="'+c+'"]').forEach(e=>{if(!prev){e.textContent='';return}
   const ch=k['22k']-prev;e.textContent=(ch>0?'▲ ':ch<0?'▼ ':'')+sg(ch)+' vs '+dstr(prevBoardDay(day));
   e.className='bchg '+(ch>0?'up':ch<0?'down':'')});
  let n=note;
  if(P_){n='Published by '+P_.src+(P_.when?' at '+t12(P_.when):'')+(day!==today?' on '+dstr(day):' today')+'.'+(P_.also?' Also published: '+P_.also+'.':'')+(est?' Our 9:30 AM estimate was '+inr(est['22k'])+' ('+sg(est['22k']-k['22k'])+').':'')+(P_.noK18?' 18K worked out from 22K the way shops do.':'')}
  else if(old)n=(mins>=780&&day===today?'No new rate seen today: shops often don’t post one on a holiday. ':mins>=570&&day===today?'Today’s rate is not out yet and the live gold price is unavailable. ':'')+'This is the last rate we have seen posted, on '+dstr(old.on)+'.'+(mins<570?' The next is set around 9:30 AM.':'');
  if(L&&mins<570&&dow(today)!==0)n+=' At the price now, today’s would be about '+inr(r5(L*.916*m))+'.';
  $('[data-bset="'+c+'"]').forEach(e=>{e.textContent=n});
  if(!L)continue;
  // tomorrow's shop rate: [lo, hi] main range, [wlo, whi] wider one
  const mt=1+prem(c,nd),R=rng(now,g.zq50).concat(rng(now,g.zq80)).map(x=>kar(r5(L*x*.916*mt)));
  $('[data-tr="'+c+'"]').forEach(e=>{e.textContent=inr(R[+e.dataset.i][e.dataset.k])})}
 if(L)$('.tmrl').forEach(e=>{e.textContent=(nd===addDay(today,1)?'Tomorrow (':'Next rate (')+dstr(nd)+')'});
 const pe=document.getElementById('pday');if(pe)pe.textContent=dstr(today,true)}
function box(r,L){
 const t=Date.parse(r.last_trade||r.as_of),fresh=Date.now()-t<20*60000;
 document.getElementById('ldot').classList.toggle('on',fresh);
 document.getElementById('lt').textContent=fresh?'at '+hhmm(t)+' IST':'market closed · last price '+ist(t).toUTCString().slice(0,3)+' '+hhmm(t)+' IST';
 const B=base(r,Date.now()),ref=B?B.ref:null;
 const dir=lastL===null?0:Math.sign(Math.round(L)-Math.round(lastL));
 for(const k in P){const e=document.querySelector('[data-lk="'+k+'"]');if(!e)continue;
  setBoth(e,L*P[k],inr);
  if(dir){e.classList.remove('fu','fd');void e.offsetWidth;e.classList.add(dir>0?'fu':'fd')}
  const c=document.querySelector('[data-lc="'+k+'"]');
  if(c&&ref){const ch=(L-ref)*P[k],pc=(L/ref-1)*100,a=Math.round(ch)>0?'▲ ':Math.round(ch)<0?'▼ ':'';
   c.className='lc '+(Math.round(ch)>0?'up':Math.round(ch)<0?'down':'');
   setBoth(c,ch,v=>a+sg(v)+' ('+(pc>=0?'+':'−')+Math.abs(pc).toFixed(2)+'%)')}}
 document.getElementById('lusd').textContent='$'+r.usd_oz.toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2});
 document.getElementById('lfx').textContent=r.usd_inr.toFixed(2);
 if(r.prev_close){const pc=(r.usd_oz/r.prev_close.usd_oz-1)*100,e=document.getElementById('lpct');
  e.textContent=(pc>=0?'▲ +':'▼ −')+Math.abs(pc).toFixed(2)+'%';e.className=pc>0?'up':pc<0?'down':'';
  document.getElementById('lref').textContent='previous close ('+dstr(r.prev_close.date)+')'}
 spark(r,ref);lastL=L}
function spark(r,ref){const svg=document.getElementById('spark');let pts=(r.points||[]).slice();
 if(pts.length){const end=pts[pts.length-1][0];pts=pts.filter(p=>p[0]>=end-86400)}
 if(pts.length<2){svg.style.display='none';return}svg.style.display='';
 if(Date.now()-Date.parse(r.last_trade||r.as_of)<20*60000)pts.push([Date.parse(r.as_of)/1000,r.usd_oz]);
 const v=pts.map(p=>L24(p[1],r.usd_inr)*0.916),t0=pts[0][0],t1=pts[pts.length-1][0];
 let lo=Math.min(...v),hi=Math.max(...v);const rf=ref?ref*0.916:null;
 if(rf){lo=Math.min(lo,rf);hi=Math.max(hi,rf)}if(hi-lo<1){hi+=1;lo-=1}
 const X=t=>(t-t0)/(t1-t0||1)*260,Y=y=>56-(y-lo)/(hi-lo)*52;
 const col=(rf===null||v[v.length-1]>=rf)?'var(--up)':'var(--down)';
 const line=pts.map((p,i)=>X(p[0]).toFixed(1)+','+Y(v[i]).toFixed(1)).join(' ');
 svg.innerHTML=(rf?'<line x1="0" x2="260" y1="'+Y(rf).toFixed(1)+'" y2="'+Y(rf).toFixed(1)+'" class="sref"/>':'')
  +'<polygon points="0,60 '+line+' 260,60" style="fill:'+col+';opacity:.10"/>'
  +'<polyline points="'+line+'" style="fill:none;stroke:'+col+';stroke-width:1.8;vector-effect:non-scaling-stroke"/>';
 document.getElementById('lrange').textContent='Last 24 hours'}
// market cards and why-it-moved: from the live price; changes are since the previous close
function market(r,L,now){const B=base(r,now);if(!B)return;const ref=B.ref;
 const on=gst();
 $('[data-m]').forEach(e=>{const s=e.hasAttribute('data-s');if(s&&e.closest('#why'))return;
  const m=+e.dataset.m,b=s?ref*m:0;
  const ex=L*m-b,f=s?sg:inr;
  if(e.hasAttribute('data-with')){e.dataset.ex=f(ex);e.dataset.with=f(ex*1.03);e.textContent=on==='with'?e.dataset.with:e.dataset.ex}
  else e.textContent=f(ex);
  if(s){e.classList.toggle('up',Math.round(ex)>0);e.classList.toggle('down',Math.round(ex)<0)}});
 const tot=L-ref,rup=B.rup||0,dut=B.dut,wg=tot-rup-dut;
 const cls=v=>Math.round(v)>0?'up':Math.round(v)<0?'down':'';
 const why=document.getElementById('why');
 if(why){why.innerHTML='<div>World gold price</div><div class="'+cls(wg)+'">'+sg(wg)+'</div>'
  +'<div>Rupee vs dollar</div><div class="'+cls(rup)+'">'+(B.rup===null?'—':sg(rup))+'</div>'
  +'<div>Import duty</div><div class="'+cls(dut)+'">'+sg(dut)+'</div>'
  +'<div class="total">24K change per gram (before GST)</div><div class="total '+cls(tot)+'">'+sg(tot)+'</div>'}
 const big=[['world gold price',wg],['rupee vs dollar',rup],['import duty',dut]].reduce((x,y)=>Math.abs(y[1])>Math.abs(x[1])?y:x);
 const ld=document.getElementById('lead');
 const says=Math.abs(tot)<5?'Gold barely moved.':'Gold '+(tot>0?'rose':'fell')+' mainly because of the '+big[0]+'.';
 if(ld)ld.textContent=says;$('.leadtxt').forEach(e=>{e.textContent=says});
 {const lbl='since the close on '+dstr(B.date);
  $('.vsl').forEach(e=>{e.textContent=lbl});const w=document.getElementById('whyl');if(w)w.textContent=lbl}
 const u=document.getElementById('upd');if(u)u.textContent='live world price at '+hhmm(Date.parse(r.as_of))+' IST'}
// The two feeds are independent: the shops' published rates show even when the live gold price is
// down, and the other way round.
async function tick(){let r=null;
 const get=u=>fetch(u,{cache:'no-store'}).then(x=>x.ok?x.json():null).catch(()=>null);
 const [b,l]=await Promise.all([get('/api/board'),get('/api/live')]);
 if(b)pub=b;
 if(l&&l.usd_oz>0&&l.usd_inr>0&&l.as_of&&Math.abs(L24(l.usd_oz,l.usd_inr)/g.L0-1)<0.25)r=l;
 const L=r?L24(r.usd_oz,r.usd_inr):null,now=Date.now();
 for(const f of [()=>boards(r,L,now)].concat(r?[()=>box(r,L),()=>market(r,L,now)]:[])){try{f()}catch(e){console.error(e)}}calc()}
// 12-month chart: the day and price under the cursor, finger or arrow keys
(()=>{const box=document.getElementById('chart'),c=window.GKC;if(!box||!c)return;
 const svg=box.querySelector('svg'),p=document.getElementById('chp'),tip=document.getElementById('chtip'),n=c.pts.length;let at=n-1;
 const show=i=>{at=Math.max(0,Math.min(n-1,i));const [d,v]=c.pts[at],s=svg.getBoundingClientRect(),k=s.width/c.w;
  const x=c.L+(c.w-c.L-c.R)*at/n,y=c.T+c.H*(1-(v-c.min)/(c.max-c.min));
  p.style.display='';p.children[0].setAttribute('x1',x);p.children[0].setAttribute('x2',x);p.children[1].setAttribute('cx',x);p.children[1].setAttribute('cy',y);
  tip.hidden=false;tip.innerHTML='<b>'+dstr(d,true)+'</b><br>24K '+inr(v)+' per gram<br>22K '+inr(v*.916)+' per gram';
  const w=tip.offsetWidth,px=x*k;tip.style.left=Math.max(0,Math.min(s.width-w,px+(px>s.width/2?-w-12:12)))+'px'};
 const phone=matchMedia('(max-width:640px)'),hide=()=>{if(phone.matches)return;p.style.display='none';tip.hidden=true};
 const move=e=>{const s=svg.getBoundingClientRect(),k=s.width/c.w;show(Math.round(((e.clientX-s.left)/k-c.L)/(c.w-c.L-c.R)*n))};
 box.addEventListener('pointermove',move);box.addEventListener('pointerdown',move);
 box.addEventListener('pointerleave',e=>{if(e.pointerType==='mouse')hide()});box.addEventListener('blur',hide);
 box.addEventListener('keydown',e=>{const s={ArrowLeft:-1,ArrowRight:1}[e.key];if(s){e.preventDefault();show(tip.hidden?n-1:at+s)}});
 if(phone.matches)show(n-1)})();
// Jewellery cost: GST is 3% of gold + making together (GST Council FAQ on gems and jewellery, Q7)
const cost=(rate,w,mk,mode)=>{const gold=rate*w,m=mode==='pct'?gold*mk/100:mk*w;return {gold,m,tax:(gold+m)*.03,tot:(gold+m)*1.03}};
function calc(){const id=x=>document.getElementById(x);if(!id('calc'))return;
 const c=id('cp').value,k=id('ck').value,w=+id('cw').value,mk=+id('cm').value;
 const cell=document.querySelector('[data-bp="'+c+'"][data-bk="'+k+'"]'),st=document.querySelector('[data-bstate="'+c+'"]');
 const rate=cell?+(cell.dataset.v||cell.textContent.replace(/[^\d]/g,'')):0,ok=rate>0&&w>0&&mk>=0,o=cost(rate,ok?w:0,ok?mk:0,id('cu').value);
 id('crate').textContent=inr(rate)+' per gram ('+(st?st.textContent:'')+')';
 for(const [e,v] of [['cg',o.gold],['cmk',o.m],['ct',o.tax],['ctot',o.tot]])id(e).textContent=ok?inr(v):'–'}
(()=>{const f=document.getElementById('calc');if(!f)return;f.addEventListener('input',calc);f.addEventListener('submit',e=>e.preventDefault());
 f.querySelectorAll('[data-w]').forEach(b=>b.addEventListener('click',()=>{document.getElementById('cw').value=b.dataset.w;calc()}));calc()})();
tick();setInterval(()=>{if(!document.hidden)tick()},30000);})();
"""


_L0 = [None]  # today's 24K before-GST rate per gram that the page was built with


def lv(ex, b=0.0, signed=False):
    """Attributes that let the page recompute a before-GST figure from the live price.

    Every rupee figure on the page is (today's 24K rate x a fixed multiplier) minus a fixed base,
    so the browser shows: live 24K rate x data-m - data-b (with GST: that x 1.03)."""
    if not _L0[0]:
        return ""
    return (f' data-m="{(ex + b) / _L0[0]:.8f}"' + (f' data-b="{b:.2f}"' if b else "")
            + (' data-s="1"' if signed else ""))


def both(with_v, ex_v, cls="", live=""):
    """A number that flips between with-GST and before-GST with the toggle."""
    return f'<span class="{cls}" data-with="{esc(with_v)}" data-ex="{esc(ex_v)}"{live}>{esc(ex_v)}</span>'


def one(ex, live_b=None, signed=False):
    """A before-GST-only figure (board rates) that also follows the live price."""
    txt = signed_inr(ex) if signed else inr(ex)
    return f'<span{lv(ex, live_b or 0.0, signed)}>{txt}</span>'


def updated_ist(iso_utc):
    """'09:02 IST' style time of the run that built the page."""
    t = dt.datetime.fromisoformat(iso_utc).astimezone(dt.timezone(dt.timedelta(hours=5, minutes=30)))
    return t.strftime("%H:%M IST")


# Motion layer, built from the official GSAP, Lenis and Vanta repos (~/src/references):
# - GSAP 3.15.1 + ScrollTrigger, SplitText, DrawSVG, served from site/vendor (copied from GSAP/dist)
# - Lenis 1.3.32: official lenis.css in site/vendor; JS from jsDelivr (the repo holds only source)
# - Vanta FOG 0.5.24 + the three.js r134 build Vanta ships (vanta/vendor), loaded on desktop only
# Pure decoration: never touches the figures; if a file fails to load the page is unchanged.
MOTION_JS = r"""
(function () {
  var g = window.gsap, ST = window.ScrollTrigger;

  // Lenis, wired as its authors' guide says: GSAP's ticker is the only frame driver, ScrollTrigger
  // updates on Lenis's scroll event, lagSmoothing(0). Lenis itself turns smoothing off for
  // visitors who prefer reduced motion (respectReducedMotion, on by default).
  if (window.Lenis) {
    var lenis = new Lenis({ autoRaf: !g, anchors: true });
    if (g) {
      if (ST) lenis.on("scroll", ST.update);
      g.ticker.add(function (t) { lenis.raf(t * 1000); });
      g.ticker.lagSmoothing(0);
    }
  }
  if (!g) return;
  [window.ScrollTrigger, window.SplitText, window.DrawSVGPlugin].forEach(function (pl) { if (pl) g.registerPlugin(pl); });

  // gsap.matchMedia: every animation below is reverted automatically if the conditions change
  // (window resized across 720px, reduced motion switched on).
  var mm = g.matchMedia();
  mm.add({ desktop: "(min-width: 721px)", reduce: "(prefers-reduced-motion: reduce)" }, function (ctx) {
    if (ctx.conditions.reduce) return;
    var desktop = ctx.conditions.desktop, ST = window.ScrollTrigger, Split = window.SplitText;

    // Headline: words rise out of a mask (SplitText).
    if (Split) {
      Split.create("main > .top h1", { type: "words", mask: "words", autoSplit: true,
        onSplit: function (self) { return g.from(self.words, { yPercent: 110, duration: 1, ease: "power4.out", stagger: 0.07, delay: 0.15 }); } });
    }
    g.from("header", { y: -16, autoAlpha: 0, duration: 0.7, ease: "power3.out" });
    g.from("main > .top .asof", { y: 16, autoAlpha: 0, duration: 0.8, ease: "power3.out", delay: 0.45 });
    g.from(".live", { x: desktop ? 40 : 0, y: desktop ? 0 : 20, autoAlpha: 0, duration: 0.9, ease: "power3.out", delay: 0.3 });

    // Count-up for rupee figures. The live script owns these numbers: if it writes a new value
    // mid-animation, the count-up stops and leaves the live value alone.
    function countUp(e, delay) {
      var txt = e.textContent, m = txt.match(/^(\D*)([\d,]+)(.*)$/);
      if (!m) return;
      var end = +m[2].replace(/,/g, ""); if (!end) return;
      var o = { v: end * 0.82 }, last = txt; // any write by the live script, even before the first frame, stops this
      g.to(o, { v: end, duration: 1.4, delay: delay || 0, ease: "power2.out",
        onUpdate: function () {
          if (e.textContent !== last) { this.kill(); return; }
          last = m[1] + Math.round(o.v).toLocaleString("en-IN") + m[3]; e.textContent = last;
        },
        onComplete: function () { if (e.textContent === last) e.textContent = txt; } });
    }
    g.utils.toArray("[data-bp], .live .lv, .rate .v > span").forEach(function (e, i) {
      if (ST) ST.create({ trigger: e, start: "top 95%", once: true, onEnter: function () { countUp(e, 0.15 + (i % 3) * 0.08); } });
      else countUp(e, 0.2);
    });
    if (!ST) return;

    // Section headings: words rise in as they scroll into view.
    if (Split) {
      g.utils.toArray("main > h2").forEach(function (h) {
        Split.create(h, { type: "words", mask: "words", autoSplit: true,
          onSplit: function (self) { return g.from(self.words, { yPercent: 105, duration: 0.8, ease: "power3.out", stagger: 0.05,
            scrollTrigger: { trigger: h, start: "top 90%", once: true } }); } });
      });
    }
    // Blocks slide up in batches.
    var items = g.utils.toArray("main > .hero, main > .card, main > .note, .fc > *, .drivers > *");
    g.set(items, { y: 40, autoAlpha: 0 });
    ST.batch(items, { start: "top 92%", once: true,
      onEnter: function (b) { g.to(b, { y: 0, autoAlpha: 1, duration: 0.85, ease: "power3.out", stagger: 0.09, overwrite: "auto" }); } });
    g.utils.toArray("main > .hero").forEach(function (h, i) {
      g.fromTo(h, { scale: 0.96 }, { scale: 1, duration: 1, ease: "back.out(1.6)", scrollTrigger: { trigger: h, start: "top 92%", once: true } });
      var sh = document.createElement("i"); sh.className = "shine"; h.appendChild(sh);
      g.fromTo(sh, { xPercent: -120 }, { xPercent: 260, duration: 2.2, ease: "power2.inOut", repeat: -1, repeatDelay: 4 + i, delay: 1 + i * 0.6 });
    });
    // The 12-month chart draws itself in (DrawSVG).
    if (window.DrawSVGPlugin) {
      g.from(".chart .line", { drawSVG: 0, duration: 2.2, ease: "power2.inOut", scrollTrigger: { trigger: ".chart", start: "top 85%", once: true } });
    }

    // Gold fog (Vanta) on desktop; it pauses itself while off-screen. Parallax as you scroll.
    var bg = document.getElementById("bg");
    if (!bg) return;
    g.to(bg, { yPercent: 25, opacity: 0.5, ease: "none", scrollTrigger: { trigger: document.body, start: "top top", end: "600 top", scrub: true } });
    var c = navigator.connection, fx = null, alive = true;
    if (desktop && !(c && c.saveData)) {
      var load = function (src, cb) { var s = document.createElement("script"); s.src = src; s.onload = cb; document.head.appendChild(s); };
      var start = function () {
        if (!alive || !window.VANTA) return;
        fx = window.VANTA.FOG({ el: bg, THREE: window.THREE, mouseControls: true, touchControls: false, gyroControls: false,
          highlightColor: 0xe2a63a, midtoneColor: 0xefc571, lowlightColor: 0xf6dfa8, baseColor: 0xfbf3e2,
          blurFactor: 0.42, speed: 1.6, zoom: 0.85 });
        bg.classList.add("vanta-on");
      };
      if (window.VANTA && window.VANTA.FOG) start();
      else load("vendor/three.r134.min.js", function () { load("vendor/vanta.fog.min.js", start); });
    }
    return function () { alive = false; if (fx) { fx.destroy(); fx = null; bg.classList.remove("vanta-on"); } };
  });
})();
"""


def ver(text):
    """Short content hash for file links, so a changed style or script is never served from an old cache."""
    return hashlib.sha1(text.encode()).hexdigest()[:8]


def page(title, body, active):
    nav = "".join(f'<a href="{href}"{" aria-current=page" if href == active else ""}>{label}</a>'
                  for href, label in (("/", "Today"), ("how-it-works.html", "How it works")))
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)}</title><meta name="description" content="Today's gold rate in Tirupati for 22K, 24K and 18K per gram, why it moved, and tomorrow's likely range.">
<link rel="stylesheet" href="vendor/lenis.css"><link rel="stylesheet" href="style.css?v={ver(CSS)}">
<link rel="preconnect" href="https://cdn.jsdelivr.net" crossorigin></head><body>
<div id="bg" aria-hidden="true"></div>
<header><a class="brand" href="/">Gold<span>Kyon</span></a><nav>{nav}</nav></header>
<main>{body}</main>
<footer>Information only, not investment advice. Rates are indicative: computed from the world gold price, the rupee rate and India's import duty.
Jewellers add their own margin, GST and making charges. Forecast ranges are probabilities and will sometimes be wrong.
Open data: <a href="https://github.com/Chandu-theja/goldkyon">github.com/Chandu-theja/goldkyon</a>.</footer>
<script>{JS}</script>
<script defer src="vendor/gsap.min.js"></script>
<script defer src="vendor/ScrollTrigger.min.js"></script>
<script defer src="vendor/SplitText.min.js"></script>
<script defer src="vendor/DrawSVGPlugin.min.js"></script>
<script defer src="https://cdn.jsdelivr.net/npm/lenis@1.3.32/dist/lenis.min.js"></script>
<script defer src="motion.js?v={ver(MOTION_JS)}"></script></body></html>"""


def board_record(d, city, label):
    """Accuracy record: our 09:30 IST estimate vs the board rate actually announced, every day."""
    bs = (d.get("board_scorecards") or {}).get(city) or {"scored": 0}
    auto = city == "Chennai"
    how = ("checked automatically every day against the rate GRT and Khazana publish on their own websites"
           if auto else f"checked against the 22K rate published for {esc(board.CITY_STATE)}")
    if not bs["scored"]:
        return f'<div class="hn">Accuracy: our 9:30 AM estimate is {how}. Results appear here.</div>'
    rows = "".join(f"<tr><td>{day(e['date'], '%a %-d %b')}</td><td>{inr(e['estimate'])}</td>"
                   f"<td>{inr(e['board'])}</td><td>{signed_inr(e['diff']) if e['diff'] else '₹0'}</td></tr>"
                   for e in reversed(bs["entries"]))
    return (f'<details class="hn"><summary>Accuracy: our 9:30 AM estimate was within {inr(bs["within_inr"])} '
            f'of the announced 22K rate on {bs["within"]} of {bs["scored"]} days (typical gap {inr(bs["median_abs_diff"])}). '
            f'{how[0].upper() + how[1:]}.</summary>'
            '<p class="hrec">Each estimate is the 9:30 AM gold price with the margin this page held that morning, before the shops published.</p>'
            f'<table class="rec"><tr><th>Day</th><th>Our 9:30 AM estimate</th><th>Announced</th><th>Gap</th></tr>{rows}</table></details>')


def r5(x):
    """Associations quote board rates in steps of Rs 5."""
    return round(x / 5) * 5


def range_record(d):
    sc = d.get("board_range_score") or {}
    if not sc.get("days") or "runs" in sc:  # "runs": a build from before 31 Dec 2026, scored differently
        return "we check the range against the shop rate every day. Results will appear here."
    early = " It is too early to judge." if sc["days"] < 20 else ""
    return f"the main range was right on {sc['inside']} of {sc['days']} days.{early}"


def tm_ranges(d, prem):
    """Tomorrow's shop rates [main low, main high, wider low, wider high], sized to the gold trading
    time left at build time (board.range_frac); the page recomputes them live."""
    lp, r24 = d["live_params"], d["rates"]["24k"]["ex_gst_1g"]
    _, frac = board.range_frac(dt.datetime.fromisoformat(d["generated_at_utc"]))
    ends = [v for z in (lp["zq50"], lp["zq80"]) for v in board.board_range(r24, lp["sigma"], z, lp["target_shift"], frac)]
    return [board.board_karats(v, prem) for v in ends]


def next_label(d):
    """'Tomorrow (Fri 1 Jan)', or 'Next rate (Mon 4 Jan)' when tomorrow is a Sunday."""
    now = dt.datetime.fromisoformat(d["generated_at_utc"])
    nxt, _ = board.next_board_target(now)
    word = "Tomorrow" if (nxt - dt.date.fromisoformat(board.ist_date(now))).days == 1 else "Next rate"
    return f"{word} ({day(nxt.isoformat(), '%a %-d %b')})"


def tr(city, i, k, ranges):
    """One end of tomorrow's shop-rate range; the page script keeps it live."""
    return f'<span data-tr="{esc(city)}" data-i="{i}" data-k="{k}">{inr(ranges[i][k])}</span>'


def board_box(d, city, state, label, main):
    """Today's board rate for a place: our 09:30 IST rate (when associations set it) + its margin.
    Fixed for the day, like the shop boards. The page script recomputes it from the live feed."""
    cp = city_premium(d, city, state)
    if not cp:
        return "", None
    r = d["rates"]
    prem, basis = cp
    r24 = (d.get("board_mornings") or {}).get(d["base_date"]) or r["24k"]["ex_gst_1g"]
    est = board.board_karats(r24, prem)
    known = ((d.get("board_published") or {}).get(city) or {}).get(d["base_date"])
    shown = board.board_karats(known / 0.916, 0) if known else est
    nxt = (d.get("board_premiums_next") or {}).get(city) or {}
    rg = tm_ranges(d, nxt.get("premium", prem))
    c = esc(city)
    others = " · ".join(f'{name} <b><span data-bp="{c}" data-bk="{k}">{inr(shown[k])}</span></b>'
                        for k, name, _ in KARATS if k != "22k")
    title = f"22K board rate in {CITY} today" if main else f"22K board rate today: {esc(label)}"
    ask = (f' Seen a {esc(city)} board rate? <a href="{REPORT_URL}">Report it</a> and this gets more accurate.'
           if main else "")
    html_ = f"""<div class="{'hero' if main else 'hero alt'}"><div class="hk">{title} <span class="est{' pub' if known else ''}" data-bstate="{c}">{'published' if known else 'estimated'}</span></div>
<div class="hv"><span data-bp="{c}" data-bk="22k">{inr(shown['22k'])}</span><span class="u"> per gram</span> <span class="bchg" data-bchg="{c}"></span></div>
<div class="hs">Before GST and making charges. {others}.</div>
<div class="hs bset" data-bset="{c}">Rate set at 9:30 AM from that morning's gold price; it holds for the day, like the shop boards.</div>
<div class="hs tm"><span class="tmrl">{next_label(d)}</span>, 22K most likely: <b>{tr(city, 0, "22k", rg)} – {tr(city, 1, "22k", rg)}</b></div>
<div class="hn">How: our market rate at 9:30 AM + {prem * 100:.2f}% margin ({esc(basis)}).{ask}</div>{board_record(d, city, label)}</div>"""
    return html_, rg


def calculator():
    """What a piece of jewellery costs at the shop rate shown above. All in the browser."""
    places = "".join(f'<option value="{esc(c)}">{esc(label)}</option>' for c, _, label in board.PLACES)
    karats = "".join(f'<option value="{k}">{k.upper()}</option>' for k in ("22k", "24k", "18k"))
    return f"""<h2>Jewellery cost calculator</h2>
<form class="card calc" id="calc" autocomplete="off">
<div class="cin"><label>Shop rate<select id="cp">{places}</select></label>
<label>Purity<select id="ck">{karats}</select></label>
<label>Weight (grams)<input id="cw" type="number" inputmode="decimal" min="0" step="any" value="8"></label>
<label>Making charge<span class="cm"><input id="cm" type="number" inputmode="decimal" min="0" step="any" value="10"><select id="cu" aria-label="Making charge unit"><option value="pct">% of gold</option><option value="g">₹ / g</option></select></span></label></div>
<div class="cq"><button type="button" data-w="1">1 g</button><button type="button" data-w="8">8 g (1 sovereign)</button><button type="button" data-w="10">10 g</button><button type="button" data-w="50">50 g</button></div>
<div class="why" aria-live="polite"><div>Rate used</div><div id="crate"></div><div>Gold value</div><div id="cg">–</div><div>Making charge</div><div id="cmk">–</div><div>GST (3% of gold + making)</div><div id="ct">–</div><div class="total">Approximate bill</div><div class="total" id="ctot">–</div></div>
<p class="note" style="margin-bottom:0">10% making is only an example: ask the shop for theirs, including any wastage. Stones, the hallmarking fee and discounts are not included.</p></form>"""


def live_box(d):
    """Top-right live price box. Built with the page's own rates; the script keeps it live."""
    r, lp, mv = d["rates"], d.get("live_params") or {}, d["move"]
    rows = "".join(
        f'<div class="lr"><span class="lk">{k.upper()}</span>'
        f'{both(inr(r[k]["with_gst_1g"]), inr(r[k]["ex_gst_1g"]), "lv", f" data-lk=\"{k}\"")}'
        f'<span class="lc" data-lc="{k}"></span></div>' for k in ("22k", "24k", "18k"))
    usd = f"${lp['usd_oz']:,.2f}" if lp.get("usd_oz") else ""
    return f"""<aside class="live" id="live" aria-live="polite">
<div class="lh"><span class="ldot" id="ldot"></span><b>Live gold value (not the shop rate)</b></div><div class="lt" id="lt">at {updated_ist(d['generated_at_utc'])}</div>
{rows}
<svg class="spark" id="spark" viewBox="0 0 260 60" preserveAspectRatio="none" aria-hidden="true"></svg>
<div class="lm" id="lrange"></div>
<div class="lm">World gold <b id="lusd">{usd}</b> <span id="lpct"></span> · USD/INR <span id="lfx">{d['inputs']['usd_inr']:.2f}</span></div>
<div class="lm">World price in rupees per gram, <span class="gstlabel">before GST</span> and before the shop's margin, so shops charge more. Change since the <span id="lref">previous close</span>. Updates every 30 s.</div>
</aside>"""


def home(d):
    r, prev, mv, fc = d["rates"], d["previous_rates"], d["move"], d["forecast"]
    _L0[0] = r["24k"]["ex_gst_1g"]
    vs_label = day(mv["compared_to"], "%a %-d %b") + ("" if mv["basis"] == "published" else " (recalculated)")
    cards = []
    for k, name, purity in KARATS:
        now, before = r[k], prev[k]
        chg_w, chg_x = now["with_gst_1g"] - before["with_gst_1g"], now["ex_gst_1g"] - before["ex_gst_1g"]
        cls = "up" if chg_x > 0 else "down" if chg_x < 0 else ""
        cards.append(f"""<div class="rate"><div class="k">{name}</div><div class="p">{purity}</div>
<div class="v">{both(inr(now['with_gst_1g']), inr(now['ex_gst_1g']), live=lv(now['ex_gst_1g']))}<span class="sub"> /g</span></div>
<div class="sub">{both(inr(now['with_gst_10g']), inr(now['ex_gst_10g']), live=lv(now['ex_gst_10g']))} per 10 g ·
{both(signed_inr(chg_w), signed_inr(chg_x), cls, live=lv(chg_x, before['ex_gst_1g'], True))} <span class="vsl">vs {vs_label}</span></div></div>""")

    since = "" if mv["rupee_effect_is_one_day"] else f" (since {day(mv['rupee_effect_since'], '%-d %b')})"
    rows = [("World gold price", mv["from_world_gold"]), (f"Rupee vs dollar{since}", mv["from_rupee"]),
            ("Import duty", mv["from_duty"])]
    prev24 = prev["24k"]["ex_gst_1g"]
    rest = (mv["from_rupee"] + mv["from_duty"]) / 10
    why = "".join(f"<div>{esc(a)}</div><div class='{'up' if b > 0 else 'down' if b < 0 else ''}'"
                  f"{lv(b / 10, prev24 + rest, True) if i == 0 else ''}>{signed_inr(b / 10)}</div>"
                  for i, (a, b) in enumerate(rows))
    why += (f"<div class='total'>24K change per gram (before GST)</div>"
            f"<div class='total'{lv(mv['change_24k_10g'] / 10, prev24, True)}>{signed_inr(mv['change_24k_10g'] / 10)}</div>")
    biggest = max(rows, key=lambda t: abs(t[1]))
    lead = ("Gold barely moved." if abs(mv["change_24k_10g"]) < 50 else
            f"Gold {'rose' if mv['change_24k_10g'] > 0 else 'fell'} mainly because of the {biggest[0].split(' (')[0].lower()}.")

    bt = d["backtest"]
    sc = d["scorecard"]
    live = (f"Full-day forecasts so far (market rate): wider range held {sc['inside']} of {sc['scored']} days"
            + (f", main range {sc['inside_likely']} of {sc['scored_likely']}." if sc.get("scored_likely") else ".")
            if sc["scored"]
            else "Live tracking starts with this forecast; results appear on this page from the next update.")

    labels = {1: ("pushing gold up", "up"), -1: ("pushing gold down", "down"), 0: ("little change", "")}
    drv = []
    for c in d["drivers"]:
        tag, cls = labels[c["push"]]
        v, dp = c["change_7d"], 2 if c["unit"] == "pts" else 1
        v = round(v, dp) or 0.0  # shown to the same precision the up/down tag is decided on
        chg = (f"{v:+.{dp}f}" if v else f"{v:.{dp}f}") + (" pts" if dp == 2 else "%")
        drv.append(f"""<div class="drv"><div class="top"><span>{esc(c['label'])}</span><span class="tag {cls}">{tag}</span></div>
<p>{chg} over the past week (data to {day(c['as_of'], '%-d %b')}). {esc(c['why'])}</p></div>""")

    inputs = d["inputs"]
    boxes, main_rg = [], None
    for n, (city, state, label) in enumerate(board.PLACES):
        h, rng = board_box(d, city, state, label, main=(n == 0))
        boxes.append(h)
        if n == 0:
            main_rg = rng
    hero = "".join(boxes)
    ms = [v["premium"] for v in (d.get("board_premiums_next") or d.get("board_premiums") or {}).values()]
    margin_txt = f", about {sum(ms) / len(ms) * 100:.1f}% lately" if ms else ""
    fcs = "".join(f"""<div class="rate"><div class="k">{name}</div>
<div class="v" style="font-size:20px">{tr(CITY, 0, k, main_rg)} – {tr(CITY, 1, k, main_rg)}</div>
<div class="sub">shop rate per gram, before GST</div>
<div class="sub wide">Wider range: {tr(CITY, 2, k, main_rg)} – {tr(CITY, 3, k, main_rg)}</div></div>"""
                  for k, name, _ in KARATS) if main_rg else ""
    body = f"""
<div class="top"><div><h1>Gold rate in {CITY} today</h1>
<p class="asof">For <span id="pday">{day(d['base_date'])}</span>, <span id="upd">updated {updated_ist(d['generated_at_utc'])}</span>. The page follows the live world gold price while it is open.</p></div>
{live_box(d)}</div>
{hero}
{calculator()}
<details class="more"><summary>Gold's value before the shop's margin (same across India)</summary>
<p class="note" style="margin-top:0">What gold costs at today's world price, rupee rate and import duty, before any jeweller's margin.
Shop boards (GRT, Khazana and others) show this plus their margin{margin_txt}: those are the board rates above.</p>
<div class="toggle"><button data-gst="ex" class="on">Before GST (as on jewellers' boards)</button><button data-gst="with">With 3% GST</button></div>
<div class="rates">{''.join(cards)}</div></details>

<h2>Why it moved <span id="whyl">since {day(mv['compared_to'], '%a %-d %b')}</span></h2>
<div class="card"><p style="margin-top:0" id="lead">{esc(lead)}</p><div class="why" id="why">{why}</div>
<p class="note">Inputs: rupee {inputs['usd_inr']:.2f} per dollar ({esc(fx_label(inputs['fx_source']))}); import duty {inputs['duty_pct']:g}% on the {esc(inputs['duty_basis'])}{f" of ${inputs['tariff_usd_10g']:,.0f} per 10 g" if inputs['tariff_usd_10g'] else ""}.</p></div>

<h2><span class="tmrl">{next_label(d)}</span>: likely shop rate in {CITY}</h2>
<div class="fc">{fcs}</div>
<ul class="pts">
<li><b>What happened today:</b> <span class="leadtxt">{esc(lead)}</span></li>
<li><b>Main range:</b> where the rate will most likely land. Expect it to be right about 1 day in 2.</li>
<li><b>Wider range:</b> a safer guess. Expect it to be right about 8 days in 10.</li>
<li><b>Why not one exact price?</b> 22K usually moves about {inr(bt['move22_median_1g'])} in a day, so nobody can know the exact rate.</li>
<li><b>When is it decided?</b> Shops set the new rate from the gold price at about 9:30 AM. The closer we get, the narrower the range.</li>
<li><b>Will it go up or down?</b> We don't guess. We tested it, and no method was better than guessing.</li>
<li><b>Our record so far:</b> {range_record(d)}</li>
</ul>
<details class="more tested"><summary>How we tested this</summary><ul class="pts">
<li>We checked the method on {bt['inr_band80_days']} past days of full-day price moves, before the shop's margin.</li>
<li>The main range was right on {bt['inr_band50_coverage'] * 100:.0f}% of them, and the wider range on {bt['inr_band80_coverage'] * 100:.0f}%.</li>
<li>Over the last {bt['move22_days']} trading days, 22K moved by ₹10 or less on only {bt['move22_within10_share'] * 100:.0f}% of days.</li>
<li>{live}</li>
<li>From 1 Jan 2027 the range is centred on the current price and is wider over weekends.</li></ul></details>

<h2>What's pushing gold this week</h2>
<div class="drivers">{''.join(drv)}</div>
<p class="note">Each factor's usual effect on gold, not a guarantee: these relationships hold over months and often break on any single day.</p>

<h2>Last 12 months</h2>
<div class="card">{price_chart(d)}<p class="note" style="margin-bottom:0">Move your cursor or finger over the graph to see each day's price. The line is the 24K market rate per gram with 3% GST, before the shop's margin. The bar at the right is the next day's range for that market rate.</p></div>
"""
    lp = d.get("live_params") or {}
    gk = {"L0": _L0[0], "base_date": d["base_date"], "duty": lp.get("duty_pct", inputs["duty_pct"]),
          "tariff": lp.get("tariff_usd_10g", inputs["tariff_usd_10g"]), "dutychg": mv["from_duty"] / 10,
          "prem": {c: v["premium"] for c, v in (d.get("board_premiums") or {}).items()},
          "premNext": {c: v["premium"] for c, v in (d.get("board_premiums_next") or {}).items()},
          "premDay": d.get("board_margin_day"), "mfx": d.get("board_morning_fx") or {}, "zq80": lp.get("zq80"),
          "sig": lp.get("sigma"), "zq50": lp.get("zq50"), "shift": lp.get("target_shift", 1),
          "mornings": d.get("board_mornings") or {}, "pub": d.get("board_published") or {}}
    body += f"<script>window.GK={json.dumps(gk)};</script>"
    _L0[0] = None
    return page("Gold rate in Tirupati today: 22K, 24K, 18K per gram | GoldKyon", body, "/")


def how(d):
    bt = d["backtest"]
    body = f"""
<h1>How GoldKyon works</h1>
<p class="asof">Plain answers to: where does the rate come from, why does it move, and how good is the forecast.</p>
<h2>The rate</h2>
<div class="card"><p style="margin-top:0">Almost all gold sold in India is imported, so the Indian price is the world price brought into rupees, plus tax:</p>
<p><b>24K per 10 g</b> = world gold price per ounce ÷ 31.1035 × 10 × rupees per dollar + import duty.<br>
<b>Import duty</b> is 15%, charged on a value the government fixes about every two weeks (CBIC "tariff value"). We read each new notification automatically.<br>
<b>22K</b> = 24K × 0.916 &nbsp; <b>18K</b> = 24K × 0.750 &nbsp; <b>GST</b> = 3% on top.</p>
<p class="note">This is the market rate before any jeweller's margin. Jewellers' board rates are typically 1–3% higher (about 1.4–1.9% at the shops we followed in December 2026: local association rate, hallmarking, transport), and GST and making charges are added on the bill.</p></div>
<h2>Why it moved</h2>
<div class="card"><p style="margin:0">Each day's change is split into three parts that always add up: the world gold price, the rupee, and import duty. We recompute the full price changing one input at a time. When the latest official rupee rate is a few days old, we say so.</p></div>
<h2>The forecast</h2>
<div class="card"><p style="margin-top:0">We publish a likely range for the next trading day, sized from how much gold and the rupee have been moving recently, and widened for gold's occasional big jumps.</p>
<table><tr><th>Tested on {bt['test_days']} days ({day(bt['test_from'], '%b %Y')} – {day(bt['test_to'], '%b %Y')})</th><th>Result</th></tr>
<tr><td>Main range should hold 50% of the time (rupee 24K rate, as published)</td><td>held {bt['inr_band50_coverage'] * 100:.1f}%</td></tr>
<tr><td>Wider range should hold 80% of the time (rupee 24K rate, as published, {bt['inr_band80_days']} days)</td><td>held {bt['inr_band80_coverage'] * 100:.1f}%</td></tr>
<tr><td>Same range method on the world gold price in dollars</td><td>held {bt['band80_coverage_empirical'] * 100:.1f}%</td></tr>
<tr><td>Up/down model, right</td><td>{bt['accuracy_model'] * 100:.1f}%</td></tr>
<tr><td>Always guessing "up", right</td><td>{bt['accuracy_always_up'] * 100:.1f}%</td></tr></table>
<p class="note" style="margin-bottom:0">Because no up/down model beat guessing, we show only the range. Every published forecast is logged and scored against what happened. The range is centred on the current price: we add no lean up or down.</p></div>
<h2>Sources</h2>
<div class="card"><p style="margin:0">World gold: xaus.com. Rupee rate, US interest rates, inflation expectations, dollar index, oil, VIX: FRED (Federal Reserve Bank of St. Louis). Trader positions: US CFTC. Import duty and tariff values: CBIC notifications. All free and public; our computed rates are open data.</p></div>
"""
    return page("How it works | GoldKyon", body, "how-it-works.html")


def main():
    d = json.loads(SRC.read_text())
    OUT.mkdir(exist_ok=True)
    (OUT / "style.css").write_text(CSS.strip() + "\n")
    (OUT / "motion.js").write_text(MOTION_JS.strip() + "\n")
    (OUT / "index.html").write_text(home(d))
    (OUT / "how-it-works.html").write_text(how(d))
    (OUT / "latest.json").write_text(SRC.read_text())
    print(f"site/ written for {d['base_date']}")


if __name__ == "__main__":
    main()
