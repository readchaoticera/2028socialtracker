# 2028 Social Tracker

A Chaotic Era dashboard tracking social media followings of potential 2028 Democratic presidential
candidates on X, TikTok, Facebook and Instagram, one snapshot per week.

Live dashboard (Artifact): https://claude.ai/artifact/2fFdChcBnZH9bSjYkD2EzD

## Layout

| Path | What it is |
|---|---|
| `data/candidates.json` | Who is tracked: names, roles, chart color slot, and the account handle on each platform |
| `data/followers.csv` | Every weekly count, one row per person × platform × snapshot, with its source |
| `src/template.html` | The dashboard page (styles + script); data is injected at build time |
| `scripts/fetch_counts.py` | Fetches this week's counts and appends a snapshot to the CSV |
| `scripts/fetch_avatars.py` | Downloads each person's X profile picture into `assets/avatars/` as a face-centred 96px thumbnail (run when adding someone) |
| `scripts/email_graphic.py` | Renders compact two-column ranking images (one per party) for the newsletter into `email/` (not committed) |
| `scripts/build.py` | Builds `dist/index.html` (published as the Artifact) and `docs/embed-k7q2m9/` (the embed served by GitHub Pages for the paywalled beehiiv post) |

## Weekly update

```bash
python3 scripts/fetch_counts.py                      # all five platforms fetched automatically
python3 scripts/build.py
```

Then republish `dist/index.html` to the Artifact URL above (ask Claude: "republish the 2028 social
tracker"), and commit.

**Facebook** hides follower counts from logged-out visitors, so it is not fetched. Look the numbers up
while logged in and pass them in, or the previous figure is carried forward and tagged as dated on the page:

```bash
python3 scripts/fetch_counts.py --set aoc.facebook=2310000 --set newsom.facebook=2400000@2026-11-28
```

`--dry-run` prints what would be written. Any fetch that fails is carried forward and listed under
"Needs attention". To correct a number by hand, edit its row in `data/followers.csv` and rebuild.

## Adding a candidate

Add an entry to `data/candidates.json` with their handle on each platform, then run
`python3 scripts/fetch_counts.py --date <latest snapshot date> --fill` to backfill them. Use `"status": "none"` for a platform where they have no account.


For their profile picture on the ranking chart, run `python3 scripts/fetch_avatars.py <id>` (needs `pip install "opencv-python-headless<5"` for face cropping; `data/avatar_crops.json` holds manual crops).

To remove someone, set `"active": false` on them in `data/candidates.json`: they disappear from the dashboard, embeds and newsletter image and are no longer fetched, but their history stays in `data/followers.csv`. Delete the flag to bring them back.

## Sources

- X: `api.fxtwitter.com/<handle>` (public mirror of the X profile, exact count)
- TikTok: the `followerCount` embedded in the public profile page (exact count)
- Bluesky (Democrats only): public.api.bsky.app, exact count, free
- Threads: public profile pages read with the pre-installed headless Chromium (`scripts/threads_counts.js`), exact count, free. Handles match each person's personal Instagram.
- YouTube: the channel page header (rounded by YouTube, marked approximate)
- Instagram: instastatistics.com when it tracks the account and is at most 7 days behind (free); otherwise Social Blade (1 credit)
- Facebook: the larger of Social Blade page likes (dated daily; 1 credit per page) and the latest hand-checked follower count in `data/facebook_followers.csv`. To add a follower count, append a row: `candidate,followers,date,source`. Credentials come from the `SOCIALBLADE_CLIENT_ID` and `SOCIALBLADE_TOKEN` environment variables on the 2028socialtracker cloud environment. Never commit them.

## Automatic weekly update

A scheduled Claude task runs every Monday at 7:40am Eastern on the `2028socialtracker` cloud environment.
It runs `fetch_counts.py` and `build.py`, commits, pushes, and republishes the Artifact, then sends a push
notification with the top five, the biggest weekly gains, anything it could not refresh, and Social Blade
credits left. A normal week uses about 25–30 credits.

## GitHub Pages

GitHub Pages (this branch, `/docs` folder) serves only the embed version used by the paywalled beehiiv post.
There is deliberately no public full page there. The embed pages carry noindex / noai robots tags.
Turning Pages off breaks the beehiiv iframes unless the embed is first moved to other hosting.

## Paywalled beehiiv post

`docs/embed-k7q2m9/` is an embed version (no masthead, subscribe bar or footer; not indexed) used by two
iframes in a beehiiv post whose Web Audience is set to paid subscribers:

- Democrats: `https://readchaoticera.github.io/2028socialtracker/embed-k7q2m9/?party=D&solo=1&methods=0`
- Republicans (with "How this is counted"): `https://readchaoticera.github.io/2028socialtracker/embed-k7q2m9/?party=R&solo=1`

Options: `party=D|R` picks the side, `solo=1` hides the party switch, `methods=0` hides the methodology list.
It rebuilds every Monday with the rest of the site, so the post stays current without edits.

## beehiiv custom page

`docs/page-r4w8n2/` is the version shown on the paywalled beehiiv custom page (premium page, embed block
with an iframe, same setup as the YouTube Data page). It keeps the headline and party switch, drops the
masthead, subscribe bar and footer, and posts its height to the parent page (`chaoticera-embed-height`)
so the iframe sizes itself. It rebuilds every Monday with everything else.
