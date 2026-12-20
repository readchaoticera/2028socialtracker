#!/usr/bin/env python3
"""Add weekly post views to data/views.csv.

A week runs Monday to Sunday (UTC) and is labelled with its Monday. By default the last complete week
is fetched; run it on Monday.

  python3 scripts/fetch_views.py                 # last complete week
  python3 scripts/fetch_views.py --weeks 4       # backfill the last four complete weeks
  python3 scripts/fetch_views.py --only x        # one platform
  python3 scripts/fetch_views.py --overwrite     # replace rows that already exist
  python3 scripts/fetch_views.py --dry-run       # print, don't write

Sources:
  YouTube  Social Blade daily channel views (1 credit per channel; holds 30 days of history):
           the week's views = total channel views at the end of Sunday minus the end of the Sunday
           before. Counts views on every video the channel has, old or new.
  X        api.fxtwitter.com/2/profile/<handle>/statuses?with_replies=1 (public mirror of the
           timeline): the sum of the views shown on every post and reply the account itself published
           during the week (reposts of other accounts excluded), read when the script runs. Posts keep collecting views for a
           while, so a week read late counts a little more than one read on the Monday.
Rows that already exist are kept unless --overwrite is passed, so each week is read once.
"""
import argparse, csv, datetime as dt, email.utils, json, re, sys, time, urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fetch_counts import get, socialblade, CREDITS  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CSV = ROOT / "data/views.csv"
CANDS = ROOT / "data/candidates.json"
FIELDS = ["week", "candidate", "platform", "views", "posts", "measured", "source", "note"]
PLATFORMS = ["x", "youtube"]
X_MAX_PAGES = 40


def weeks_back(today, n):
    """Mondays of the last n complete Monday-Sunday weeks before today, oldest first."""
    this_monday = today - dt.timedelta(days=today.weekday())
    return [this_monday - dt.timedelta(weeks=k) for k in range(n, 0, -1)]


def x_posts(handle, since):
    """Own posts by handle, newest first, back to (and just past) `since` (a UTC datetime)."""
    h = handle.lstrip("@")
    posts, cursor = [], None
    for page in range(X_MAX_PAGES):
        # with_replies=1: the plain timeline has returned HTTP 500 for every account since 2026-12-10
        # (FxEmbed/FxEmbed issue 2850); this variant works and also includes the account's own replies.
        url = f"https://api.fxtwitter.com/2/profile/{h}/statuses?with_replies=1"
        if cursor:
            url += "&cursor=" + urllib.parse.quote(cursor, safe="")
        d = None
        for attempt in range(4):
            try:
                d = json.loads(get(url, tries=1))
                if d.get("results"):
                    break
            except Exception:  # noqa: BLE001
                d = None
            time.sleep(3 + attempt * 4)
        if not d or not d.get("results"):
            raise ValueError(f"timeline unavailable (page {page + 1})")
        oldest = None
        for s in d["results"]:
            when = dt.datetime.fromtimestamp(s["created_timestamp"], dt.timezone.utc)
            oldest = when if oldest is None else min(oldest, when)
            if (s.get("author") or {}).get("screen_name", "").lower() != h.lower() or s.get("reposted_by"):
                continue  # a repost of someone else's post
            posts.append({"id": s["id"], "when": when, "views": s.get("views")})
        cursor = (d.get("cursor") or {}).get("bottom")
        if oldest and oldest < since:
            return posts, True
        if not cursor:
            return posts, True  # reached the start of the timeline
        time.sleep(1.5)
    return posts, False


def fetch_x(acct, weeks, today):
    start = dt.datetime.combine(weeks[0], dt.time(), dt.timezone.utc)
    posts, complete = x_posts(acct["handle"], start)
    if not complete:
        raise ValueError(f"timeline goes back past {X_MAX_PAGES} pages before reaching {weeks[0]}")
    seen, out = set(), {}
    for w in weeks:
        a = dt.datetime.combine(w, dt.time(), dt.timezone.utc)
        b = a + dt.timedelta(days=7)
        inweek = [p for p in posts if a <= p["when"] < b and not (p["id"] in seen or seen.add(p["id"]))]
        missing = sum(1 for p in inweek if p["views"] is None)
        out[w] = {
            "views": sum(p["views"] or 0 for p in inweek),
            "posts": len(inweek),
            "source": f"https://api.fxtwitter.com/2/profile/{acct['handle'].lstrip('@')}/statuses?with_replies=1",
            "note": f"{missing} posts without a view count" if missing else "",
        }
    return out


def youtube_channel_id(acct):
    if acct.get("channel_id"):
        return acct["channel_id"]
    html = get(acct.get("url") or f"https://www.youtube.com/{acct['handle']}")
    m = re.search(r'"externalId":"(UC[\w-]{22})"', html) or re.search(r'"channelId":"(UC[\w-]{22})"', html)
    if not m:
        raise ValueError("channel id not found on channel page")
    acct["channel_id"] = m.group(1)
    return acct["channel_id"]


def fetch_youtube(acct, weeks, today):
    cid = youtube_channel_id(acct)
    d = socialblade("youtube", cid)
    daily = {}
    for r in d.get("daily") or []:
        if r.get("views") is not None:
            daily[dt.date.fromisoformat(r["date"][:10])] = int(r["views"])
    out = {}
    for w in weeks:
        end, before = w + dt.timedelta(days=6), w - dt.timedelta(days=1)
        if end in daily and before in daily:
            out[w] = {"views": max(0, daily[end] - daily[before]), "posts": "",
                      "source": f"Social Blade (youtube.com/channel/{cid})", "note": ""}
    if not out:
        raise ValueError("Social Blade returned no daily view history for these weeks")
    return out


FETCHERS = {"x": fetch_x, "youtube": fetch_youtube}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--weeks", type=int, default=1)
    ap.add_argument("--today", help="pretend today is this date (YYYY-MM-DD)")
    ap.add_argument("--only", choices=PLATFORMS)
    ap.add_argument("--candidate", action="append", help="limit to these candidate ids")
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    today = dt.date.fromisoformat(a.today) if a.today else dt.datetime.now(dt.timezone.utc).date()
    weeks = weeks_back(today, a.weeks)
    cfg = json.loads(CANDS.read_text())
    rows = list(csv.DictReader(open(CSV, newline=""))) if CSV.exists() else []
    have = {(r["week"], r["candidate"], r["platform"]) for r in rows if r["views"] != ""}

    new, problems = [], []
    for c in cfg["candidates"]:
        if c.get("active") is False or (a.candidate and c["id"] not in a.candidate):
            continue
        for p in [a.only] if a.only else PLATFORMS:
            acct = c["accounts"].get(p) or {}
            if not acct.get("handle") or acct.get("status") == "none":
                continue
            todo = [w for w in weeks if a.overwrite or (w.isoformat(), c["id"], p) not in have]
            if not todo:
                continue
            try:
                got = FETCHERS[p](acct, todo, today)
            except Exception as e:  # noqa: BLE001
                problems.append(f"{c['id']}.{p}: {e}")
                continue
            for w in todo:
                if w not in got:
                    problems.append(f"{c['id']}.{p}: no data for week of {w}")
                    continue
                g = got[w]
                new.append({"week": w.isoformat(), "candidate": c["id"], "platform": p,
                            "views": g["views"], "posts": g["posts"], "measured": today.isoformat(),
                            "source": g["source"], "note": g["note"]})
                print(f"{w}  {c['id']:<10} {p:<8} {g['views']:>14,}  {g['posts']!s:>4} posts")

    if CREDITS:
        print(f"Social Blade credits left: {CREDITS['left']}")
    if problems:
        print("\nNeeds attention:\n  " + "\n  ".join(problems))
    if a.dry_run or not new:
        return
    key = lambda r: (r["week"], r["candidate"], r["platform"])
    merged = {key(r): r for r in rows}
    merged.update({key(r): r for r in new})
    order = {c["id"]: i for i, c in enumerate(cfg["candidates"])}
    out = sorted(merged.values(), key=lambda r: (r["week"], order.get(r["candidate"], 999), PLATFORMS.index(r["platform"])))
    with open(CSV, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(out)
    CANDS.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n")  # caches YouTube channel ids
    print(f"\nWrote {len(new)} rows to {CSV.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
