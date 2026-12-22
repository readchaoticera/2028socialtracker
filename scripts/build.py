#!/usr/bin/env python3
"""Build the dashboard: data/candidates.json + data/followers.csv + data/views.csv + src/template.html -> dist/index.html.

The output is a single self-contained HTML file (data and logo inlined), ready to publish as an Artifact.
"""
import base64, csv, json, sys
from collections import OrderedDict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAGE_PATH = "page-r4w8n2"    # docs/<PAGE_PATH>/ is the iframe source for the paywalled beehiiv custom page
EMBED_PATH = "embed-k7q2m9"  # docs/<EMBED_PATH>/ is the iframe source for the paywalled beehiiv post
# Weekly post views (data/views.csv) are still collected but hidden from the page while the user
# rethinks that section. Set to True to show the "Weekly Post Views" section again.
SHOW_VIEWS = False


def load():
    cfg = json.loads((ROOT / "data/candidates.json").read_text())
    pids = {p["id"] for p in cfg["platforms"]}
    cids = {c["id"] for c in cfg["candidates"]}
    # "active": false hides a person everywhere while keeping their history in followers.csv
    inactive = {c["id"] for c in cfg["candidates"] if c.get("active") is False}
    cfg["candidates"] = [c for c in cfg["candidates"] if c["id"] not in inactive]
    cfg.pop("notes", None)  # account notes are kept in candidates.json for reference but not shown on the page
    snaps = OrderedDict()
    with open(ROOT / "data/followers.csv", newline="") as f:
        for i, row in enumerate(csv.DictReader(f), start=2):
            cid, pid = row["candidate"].strip(), row["platform"].strip()
            if cid not in cids:
                sys.exit(f"followers.csv line {i}: unknown candidate '{cid}' (add it to data/candidates.json)")
            if pid not in pids:
                sys.exit(f"followers.csv line {i}: unknown platform '{pid}'")
            if cid in inactive:
                continue
            raw = row["followers"].strip().replace(",", "")
            followers = int(raw) if raw else None
            snaps.setdefault(row["snapshot"].strip(), {}).setdefault(cid, {})[pid] = {
                "followers": followers,
                "approximate": row.get("approximate", "").strip().lower() in ("true", "1", "yes"),
                "count_date": row.get("count_date", "").strip() or None,
                "source": row.get("source", "").strip() or None,
                "note": row.get("note", "").strip() or None,
            }
    if not snaps:
        sys.exit("followers.csv has no rows")
    snapshots = [{"date": d, "counts": snaps[d]} for d in sorted(snaps)]
    views = load_views(cids, inactive) if SHOW_VIEWS else {"platforms": [], "weeks": []}
    return {**cfg, "snapshots": snapshots, "views": views}


VIEW_PLATFORMS = [{"id": "x", "label": "X"}, {"id": "tiktok", "label": "TikTok"}, {"id": "youtube", "label": "YouTube"}]


def load_views(cids, inactive):
    """data/views.csv -> {platforms, weeks:[{date (Monday), counts:{cid:{pid:{views, posts}}}}]}.
    Only platforms with at least one figure are included."""
    path = ROOT / "data/views.csv"
    weeks, seen = OrderedDict(), set()
    if path.exists():
        with open(path, newline="") as f:
            for i, row in enumerate(csv.DictReader(f), start=2):
                cid, pid, raw = row["candidate"].strip(), row["platform"].strip(), row["views"].strip()
                if cid not in cids:
                    sys.exit(f"views.csv line {i}: unknown candidate '{cid}'")
                if cid in inactive or not raw:
                    continue
                posts = row.get("posts", "").strip()
                weeks.setdefault(row["week"].strip(), {}).setdefault(cid, {})[pid] = {
                    "views": int(raw), "posts": int(posts) if posts else None}
                seen.add(pid)
    return {"platforms": [p for p in VIEW_PLATFORMS if p["id"] in seen],
            "weeks": [{"date": d, "counts": weeks[d]} for d in sorted(weeks)]}


def main():
    data = load()
    for c in data["candidates"]:  # embed profile pictures so the page makes no external image requests
        pic = ROOT / f"assets/avatars/{c['id']}.jpg"
        if pic.exists():
            c["avatar"] = "data:image/jpeg;base64," + base64.b64encode(pic.read_bytes()).decode()
    html = (ROOT / "src/template.html").read_text()
    logo = "data:image/png;base64," + base64.b64encode((ROOT / "assets/chaotic-era-logo.png").read_bytes()).decode()
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    assert "/*__DATA__*/null" in html and "__LOGO__" in html
    html = html.replace("/*__DATA__*/null", payload).replace("__LOGO__", logo)
    out = ROOT / "dist/index.html"
    out.parent.mkdir(exist_ok=True)
    out.write_text(html)  # Artifact version: the Artifact host adds the document skeleton

    # GitHub Pages version: a complete standalone document in docs/
    desc = ("Weekly follower counts on X, TikTok, Facebook, Instagram, YouTube, Threads and Bluesky for the likely "
            "2028 Democratic and Republican presidential contenders. From Chaotic Era.")
    head = (
        '<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">\n'
        f'<meta name="description" content="{desc}">\n'
        '<meta property="og:type" content="website">\n'
        '<meta property="og:title" content="2028 Social Tracker · Chaotic Era">\n'
        f'<meta property="og:description" content="{desc}">\n'
        '<meta name="twitter:card" content="summary">\n'
        '<style>body{margin:0}img{max-width:100%}[hidden]{display:none!important}</style>\n'
        '</head>\n<body>\n'
    )
    # docs/ is served by GitHub Pages. Only the embed version is published there (it sits behind the
    # beehiiv paywall); the full public page was removed so the paywall is the only way in.
    (ROOT / "docs").mkdir(exist_ok=True)
    stale = ROOT / "docs/index.html"
    if stale.exists():
        stale.unlink()
    (ROOT / "docs/.nojekyll").write_text("")

    # Embed version for an iframe inside a paywalled beehiiv post: no masthead, headline, subscribe bar or footer
    # (the post supplies those), not indexed by search engines, at a hard-to-guess path.
    import re as _re
    emb = html
    for pat in (r'<header class="masthead">.*?</header>', r'<section class="hero">.*?</section>', r'<aside class="cta".*?</aside>', r'<footer class="site-footer">.*?</footer>'):
        emb, n = _re.subn(pat, "", emb, count=1, flags=_re.S)
        assert n == 1, f"embed build: pattern not found: {pat}"
    emb_head = head.replace('<meta charset="utf-8">', '<meta charset="utf-8">\n'
                            '<meta name="robots" content="noindex, nofollow, noarchive, nosnippet, noai, noimageai">\n'
                            '<meta name="googlebot" content="noindex, nofollow">')
    # Page version for the paywalled beehiiv custom page: keeps the headline, party switch and
    # methodology; drops the masthead, subscribe bar and footer (beehiiv supplies navbar/footer).
    page = html
    for pat in (r'<header class="masthead">.*?</header>', r'<aside class="cta".*?</aside>', r'<footer class="site-footer">.*?</footer>'):
        page, n = _re.subn(pat, "", page, count=1, flags=_re.S)
        assert n == 1, f"page build: pattern not found: {pat}"
    page_dir = ROOT / f"docs/{PAGE_PATH}"
    page_dir.mkdir(parents=True, exist_ok=True)
    (page_dir / "index.html").write_text(emb_head + page + "\n</body>\n</html>\n")

    emb_dir = ROOT / f"docs/{EMBED_PATH}"
    emb_dir.mkdir(parents=True, exist_ok=True)
    (emb_dir / "index.html").write_text(emb_head + emb + "\n</body>\n</html>\n")
    latest = data["snapshots"][-1]
    print(f"Built {out.relative_to(ROOT)}: {len(data['snapshots'])} snapshot(s), latest {latest['date']}, "
          f"{len(data['candidates'])} candidates x {len(data['platforms'])} platforms; "
          f"views: {len(data['views']['weeks'])} week(s) on {', '.join(p['label'] for p in data['views']['platforms']) or 'none'}")


if __name__ == "__main__":
    main()
