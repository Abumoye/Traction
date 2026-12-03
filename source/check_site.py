#!/usr/bin/env python3
"""Site completeness check: run after `python3 build.py`, from the source/ folder.

    cd source && python3 build.py && python3 check_site.py

It reads the freshly built site in dist/ and the hand-maintained sitemap.xml,
llms.txt and robots.txt at the repo root, and reports (exit code 1 if any):

  * a public page (not noindex, not a redirect) that is missing from sitemap.xml
  * a sitemap URL with no built page, a noindex page, or a redirect page
  * a sitemap URL whose canonical tag is different, or that has no <lastmod>
  * a public page that is missing from llms.txt (the file AI assistants read)
  * an open job (jobs.json) missing from llms.txt, or a closed job described as open
  * a public page without a title, meta description, one <h1> or structured data
  * robots.txt without a Sitemap line

Add a new page to sitemap.xml AND llms.txt (and for an article, the Articles list
in llms.txt), then run this check before building the patch.
"""
import glob
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DIST = os.path.join(HERE, "dist")
SITE = "https://tolnigeria.com"


def read(path):
    with open(path, encoding="utf-8", errors="ignore") as f:
        return f.read()


def main():
    if not os.path.isdir(DIST):
        sys.exit("dist/ not found: run `python3 build.py` first.")
    pages = {}
    for f in glob.glob(DIST + "/**/*.html", recursive=True):
        rel = os.path.relpath(f, DIST).replace(os.sep, "/")
        if rel == "404.html":
            continue
        url = "/" if rel == "index.html" else "/" + rel[: -len("index.html")]
        pages[url] = read(f)

    def noindex(h):
        m = re.search(r'<meta name="robots" content="([^"]*)"', h)
        return bool(m and "noindex" in m.group(1))

    def redirect(h):
        return 'http-equiv="refresh"' in h

    public = {u: h for u, h in pages.items() if not noindex(h) and not redirect(h)}

    sm = read(os.path.join(ROOT, "sitemap.xml"))
    entries = re.findall(r"<url>(.*?)</url>", sm, re.S)
    locs = {}
    problems = []
    for e in entries:
        loc = re.search(r"<loc>(.*?)</loc>", e).group(1)
        locs[loc] = e
        if "<lastmod>" not in e:
            problems.append(f"sitemap entry has no lastmod: {loc}")
    if len(locs) != len(entries):
        problems.append("sitemap.xml has duplicate <loc> entries")

    for u in sorted(public):
        if SITE + u not in locs:
            problems.append(f"MISSING from sitemap.xml: {u}")
    for loc in sorted(locs):
        u = loc.replace(SITE, "")
        if u not in pages:
            problems.append(f"sitemap URL has no built page: {loc}")
        elif u not in public:
            problems.append(f"sitemap URL is noindex or a redirect: {loc}")
        else:
            c = re.search(r'<link rel="canonical" href="([^"]*)"', pages[u])
            if not c or c.group(1) != loc:
                problems.append(f"canonical differs from sitemap URL: {loc}")

    ll = read(os.path.join(ROOT, "llms.txt"))
    listed = set(re.findall(r"https://tolnigeria\.com[^)\s]*", ll))
    for u in sorted(public):
        if SITE + u not in listed:
            problems.append(f"MISSING from llms.txt: {u}")

    jobs_file = os.path.join(HERE, "content", "jobs.json")
    if os.path.exists(jobs_file):
        for j in json.load(open(jobs_file, encoding="utf-8")).get("jobs", []):
            line = next((l for l in ll.splitlines() if SITE + j["url"] in l), "")
            if j.get("status") == "open" and not line:
                problems.append(f"open job missing from llms.txt: {j['url']}")
            if j.get("status") != "open" and line and "CLOSED" not in line:
                problems.append(f"closed job described as open in llms.txt: {j['url']}")

    # Every course in the training catalogue must be in llms.txt and in the
    # hub page's Course structured data (both are read by AI assistants).
    tfile = os.path.join(HERE, "content", "pages", "service-employee-training.json")
    if os.path.exists(tfile):
        tdata = json.load(open(tfile, encoding="utf-8"))
        hub = pages.get("/services/employee-training/", "")
        for sec in tdata.get("sections", []):
            if sec.get("type") != "training-track":
                continue
            for c in sec.get("courses", []):
                if c["title"] not in ll:
                    problems.append(f"training course missing from llms.txt: {c['title']}")
                if '"name": "' + c["title"].replace("&", "\\u0026") not in hub and c["title"] not in hub:
                    problems.append(f"training course missing from hub page: {c['title']}")
                if '"@type": "Course"' not in hub:
                    problems.append("hub page has no Course structured data")
                    break

    for u, h in sorted(public.items()):
        miss = []
        if not re.search(r"<title>.+?</title>", h, re.S):
            miss.append("title")
        if not re.search(r'<meta name="description" content="[^"]+"', h):
            miss.append("meta description")
        if len(re.findall(r"<h1[ >]", h)) != 1:
            miss.append("exactly one h1")
        if "application/ld+json" not in h:
            miss.append("structured data")
        if miss:
            problems.append(f"{u}: missing {', '.join(miss)}")

    if "Sitemap:" not in read(os.path.join(ROOT, "robots.txt")):
        problems.append("robots.txt has no Sitemap line")

    print(f"{len(public)} public pages, {len(locs)} sitemap URLs.")
    if problems:
        print("\n".join("PROBLEM: " + p for p in problems))
        sys.exit(1)
    print("OK: every public page is in sitemap.xml and llms.txt; no problems found.")


if __name__ == "__main__":
    main()
