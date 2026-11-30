#!/usr/bin/env python3
"""Render compact, newsletter-friendly ranking images (one per party) from the latest snapshot.

  python3 scripts/email_graphic.py              # Democrats: email/ranking-democrats-<date>.png
  python3 scripts/email_graphic.py --party=R    # Republicans (or --party=D --party=R for both)

The image is laid out at 600 CSS px wide (a typical email column) in two columns and captured at 2x,
so it stays sharp on phones and retina screens. Uses the pre-installed headless Chromium.
"""
import base64, json, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from build import load  # noqa: E402

PARTY = {"D": ("Democrats", "#419eff", "#eaf4ff"), "R": ("Republicans", "#fa2c5d", "#fff0f3")}


def short(n):
    a = abs(n)
    if a >= 1e6:
        s = f"{n / 1e6:.1f}".rstrip("0").rstrip(".") if a >= 1e7 else f"{n / 1e6:.2f}".rstrip("0").rstrip(".")
        return s + "M"
    if a >= 1e3:
        return (f"{n / 1e3:.0f}" if a >= 1e5 else f"{n / 1e3:.1f}".rstrip("0").rstrip(".")) + "K"
    return str(n)


def delta(d):
    if d is None:
        return ""
    if d == 0:
        return '<span class="d flat">no change</span>'
    cls = "up" if d > 0 else "down"
    return f'<span class="d {cls}">{"+" if d > 0 else "−"}{short(abs(d))}</span>'


def page(data, party):
    label, accent, tint = PARTY[party]
    plats = [p for p in data["platforms"] if not p.get("parties") or party in p["parties"]]
    snaps = data["snapshots"]
    latest, prev = snaps[-1], (snaps[-2] if len(snaps) > 1 else None)

    def total(snap, cid):
        vals = [((snap["counts"].get(cid) or {}).get(p["id"]) or {}).get("followers") for p in plats]
        vals = [v for v in vals if v is not None]
        return sum(vals) if vals else None

    people = [c for c in data["candidates"] if c.get("party", "D") == party]
    rows = []
    for c in people:
        t = total(latest, c["id"])
        p = total(prev, c["id"]) if prev else None
        rows.append((c, t or 0, (t - p) if (t is not None and p is not None) else None))
    rows.sort(key=lambda r: -r[1])
    top = rows[0][1] or 1

    def row_html(i, c, t, d):
        pic = ROOT / f"assets/avatars/{c['id']}.jpg"
        img = (f'<img src="data:image/jpeg;base64,{base64.b64encode(pic.read_bytes()).decode()}" alt="">'
               if pic.exists() else '<span class="ini"></span>')
        w = max(1.5, t / top * 100)
        return (f'<div class="row"><span class="rk">{i}</span>{img}<div class="mid"><div class="nm">{c["name"]}</div>'
                f'<div class="track"><span class="bar" style="width:{w:.2f}%"></span></div></div>'
                f'<div class="val"><b>{short(t)}</b>{delta(d)}</div></div>')

    half = (len(rows) + 1) // 2
    cols = [rows[:half], rows[half:]] if len(rows) > 6 else [rows]
    col_html = "".join(
        '<div class="col">' + "".join(row_html(start + i + 1, *r) for i, r in enumerate(col)) + "</div>"
        for start, col in zip([0, half], cols))
    date = latest["date"]
    from datetime import date as _d
    pretty = _d.fromisoformat(date).strftime("%b %-d, %Y")
    plat_list = ", ".join(p["label"] for p in plats[:-1]) + " & " + plats[-1]["label"]
    return f"""<!doctype html><html><head><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Serif:wght@700&family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
<style>
* {{ box-sizing: border-box; }}
body {{ margin: 0; background: #ffffff; font-family: Inter, -apple-system, Helvetica, Arial, sans-serif; color: #0d1117; }}
#card {{ width: 600px; padding: 18px 18px 12px; background: #ffffff; }}
.hd {{ display: flex; justify-content: space-between; align-items: baseline; border-bottom: 3px solid {accent}; padding-bottom: 8px; margin-bottom: 10px; }}
.ttl {{ font-family: "IBM Plex Serif", Georgia, serif; font-weight: 700; font-size: 19px; letter-spacing: -0.01em; }}
.ttl em {{ font-style: normal; color: #0d1117; }}
.dt {{ font-size: 11px; color: #5b6675; font-weight: 600; white-space: nowrap; }}
.sub {{ font-size: 10.5px; color: #5b6675; margin: -2px 0 10px; }}
.cols {{ display: flex; gap: 22px; }}
.col {{ flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 7px; }}
.row {{ display: flex; align-items: center; gap: 7px; height: 30px; }}
.rk {{ width: 14px; text-align: right; font-size: 11px; font-weight: 600; color: #8a95a3; flex: none; font-variant-numeric: tabular-nums; }}
.row img, .ini {{ width: 28px; height: 28px; border-radius: 50%; object-fit: cover; flex: none; box-shadow: 0 0 0 1.5px #fff, 0 0 0 2.5px {accent}55; background: {tint}; }}
.mid {{ flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 3px; }}
.nm {{ font-size: 12px; font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; line-height: 1.1; }}
.track {{ height: 7px; }}
.bar {{ display: block; height: 7px; border-radius: 0 3px 3px 0; background: {accent}; min-width: 2px; }}
.val {{ width: 58px; text-align: right; flex: none; display: flex; flex-direction: column; line-height: 1.15; font-variant-numeric: tabular-nums; }}
.val b {{ font-size: 12.5px; font-weight: 700; }}
.d {{ font-size: 10px; font-weight: 600; }}
.up {{ color: #12805c; }} .down {{ color: #c2410c; }} .flat {{ color: #8a95a3; }}
.ft {{ display: flex; justify-content: space-between; margin-top: 10px; padding-top: 7px; border-top: 1px solid #e6edf6; font-size: 9.5px; color: #8a95a3; }}
.ft b {{ color: #0d1117; font-family: "IBM Plex Serif", Georgia, serif; }}
</style></head><body><div id="card">
<div class="hd"><div class="ttl">2028 Social Tracker: <em>{label}</em></div><div class="dt">{pretty}</div></div>
<div class="sub">Combined followers &amp; subscribers on {plat_list}. Change is since last week.</div>
<div class="cols">{col_html}</div>
<div class="ft"><span>Followers on each politician’s personal accounts; office accounts excluded.</span><b>Chaotic Era</b></div>
</div></body></html>"""


def main():
    data = load()
    out = ROOT / "email"
    out.mkdir(exist_ok=True)
    date = data["snapshots"][-1]["date"]
    js = """
const { chromium } = require('playwright');
(async () => {
  const [html, png] = process.argv.slice(-2);
  const b = await chromium.launch();
  const p = await b.newPage({ viewport: { width: 640, height: 900 }, deviceScaleFactor: 2 });
  await p.goto('file://' + html, { waitUntil: 'networkidle' });
  await p.evaluate(() => document.fonts.ready);
  await p.locator('#card').screenshot({ path: png });
  await b.close();
})();"""
    parties = [a.split("=", 1)[1].upper() for a in sys.argv[1:] if a.startswith("--party=")] or ["D"]
    for party in parties:
        html = out / f".ranking-{party}.html"
        html.write_text(page(data, party))
        png = out / f"ranking-{PARTY[party][0].lower()}-{date}.png"
        subprocess.run(["node", "-e", js, str(html), str(png)], check=True)
        html.unlink()
        print(f"wrote {png.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
