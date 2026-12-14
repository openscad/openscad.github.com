#!/usr/bin/env python3
"""Add news.html entries for new OpenSCAD releases published on GitHub.

Reads the releases of the source repository (default openscad/openscad) from
the GitHub API and inserts a <section> at the top of the news article for each
release that is not announced yet. A release counts as announced when
news.html already has a section with the tag as its id, or links to the
release's GitHub page.

When it adds entries, it also points the "News Article:" item of the ticker
on the home page at the newest one. The ticker's CSS animation is written for
a fixed number of items, so the item is rewritten in place, never added.

Only releases published in the last MAX_AGE_DAYS days are considered, so the
first run does not backfill a decade of old releases.

Environment:
  GITHUB_TOKEN   optional, raises the API rate limit
  SOURCE_REPO    repository to read releases from (default openscad/openscad)
  NEWS_FILE      page to update (default news.html)
  INDEX_FILE     home page with the ticker (default index.html)
  MAX_AGE_DAYS   ignore releases older than this (default 30)

Prints the tags it added, one per line. Exits 0 whether or not it added any.
"""

import datetime as dt
import html
import json
import os
import re
import sys
import urllib.request

SOURCE_REPO = os.environ.get("SOURCE_REPO") or "openscad/openscad"
NEWS_FILE = os.environ.get("NEWS_FILE") or "news.html"
MAX_AGE_DAYS = int(os.environ.get("MAX_AGE_DAYS") or "30")
INDEX_FILE = os.environ.get("INDEX_FILE") or "index.html"
ARTICLE_START = "<article>"
TICKER_NEWS = re.compile(
    r'(<div class="ticker-content">News Article: )<a href="[^"]*">.*?</a>(</div>)'
)


def fetch_releases():
    req = urllib.request.Request(
        f"https://api.github.com/repos/{SOURCE_REPO}/releases?per_page=30",
        headers={
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "openscad-website-release-news",
        },
    )
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def is_announced(news, tag):
    return (
        f'id="{tag}"' in news
        or f"/releases/tag/{tag}\"" in news
    )


def entry_title(release):
    version = release["tag_name"].removeprefix("openscad-")
    if release["prerelease"]:
        return f"OpenSCAD release candidate: {version}"
    return f"OpenSCAD {version} released"


def update_ticker(index, release):
    link = (
        f'<a href="/news.html#{html.escape(release["tag_name"])}">'
        f'{html.escape(entry_title(release))}</a>'
    )
    return TICKER_NEWS.sub(lambda m: m.group(1) + link + m.group(2), index)


def render_entry(release):
    tag = release["tag_name"]
    version = tag.removeprefix("openscad-")
    title = entry_title(release)
    published = dt.datetime.fromisoformat(release["published_at"].replace("Z", "+00:00"))
    date_text = f"{published.day} {published:%B %Y}"
    release_url = release["html_url"]
    esc = html.escape

    if release["prerelease"]:
        rc = re.search(r"-RC(\d+)$", version)
        intro = (
            f"Release candidate {rc.group(1)} of the next OpenSCAD release is now available for testing."
            if rc else f"OpenSCAD {version} is now available for testing."
        )
        downloads = (
            '<p>The builds are available in the <a href="downloads.html#rc">Release Candidates</a>\n'
            "          section of the download page. Please report any problems on the\n"
            '          <a href="https://github.com/openscad/openscad/issues">issue tracker</a>.</p>'
        )
    else:
        intro = f"OpenSCAD {version} has been released!"
        downloads = (
            "<p>The source code, as well as executables for Linux, macOS, and Windows are\n"
            '          ready for <a href="downloads.html">download</a>.</p>'
        )

    return f"""    <section id="{esc(tag)}">
      <h1 class="title">{esc(title)}</h1>
      <h2 class="date">{esc(date_text)}</h2>
      <div class="entry">
        <p>{esc(intro)}</p>
        {downloads}
        <p>For the release notes and all files, see the
          <a href="{esc(release_url)}">release page</a> on GitHub.</p>
      </div>
    </section>
"""


def main():
    with open(NEWS_FILE, encoding="utf-8") as f:
        news = f.read()
    if news.count(ARTICLE_START) != 1:
        sys.exit(f"Expected exactly one {ARTICLE_START} in {NEWS_FILE}")
    with open(INDEX_FILE, encoding="utf-8") as f:
        index = f.read()
    if len(TICKER_NEWS.findall(index)) != 1:
        sys.exit(f'Expected exactly one "News Article:" ticker item in {INDEX_FILE}')

    cutoff = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=MAX_AGE_DAYS)
    new = []
    for release in fetch_releases():
        if release["draft"] or not release.get("published_at"):
            continue
        published = dt.datetime.fromisoformat(release["published_at"].replace("Z", "+00:00"))
        if published < cutoff or is_announced(news, release["tag_name"]):
            continue
        new.append((published, release))

    if not new:
        return

    # Newest first, matching the order of the page.
    new.sort(key=lambda item: item[0], reverse=True)
    entries = "".join(render_entry(release) for _, release in new)
    head, tail = news.split(ARTICLE_START, 1)
    tail = tail.lstrip("\n")
    news = f"{head}{ARTICLE_START}\n{entries}{tail}"

    index = update_ticker(index, new[0][1])

    with open(NEWS_FILE, "w", encoding="utf-8") as f:
        f.write(news)
    with open(INDEX_FILE, "w", encoding="utf-8") as f:
        f.write(index)
    for _, release in new:
        print(release["tag_name"])


if __name__ == "__main__":
    main()
