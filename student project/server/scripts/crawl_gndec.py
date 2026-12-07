"""Collect links from the GNDEC department sites, politely (robots.txt and the site's crawl delay), as training and test data for the finder.

    python -m scripts.crawl_gndec OUT_DIR [dept ...]

Saves each department's pages as OUT_DIR/<dept>/*.html and a links.jsonl with one row per link:
{dept, page, text, url, context}. It reads only public pages, a few per department.
"""
import json
import re
import sys
from pathlib import Path

from app.services import finder, gndec

SITES = {"cse": "https://cse.gndec.ac.in/", "it": "https://it.gndec.ac.in/", "ece": "https://ece.gndec.ac.in/", "ee": "https://ee.gndec.ac.in/",
         "me": "https://me.gndec.ac.in/", "ce": "https://ce.gndec.ac.in/", "appsc": "https://appsc.gndec.ac.in/", "mba": "https://mba.gndec.ac.in/",
         "mca": "https://mca.gndec.ac.in/", "architecture": "https://architecture.gndec.ac.in/"}
EXPAND = re.compile(r"time\s*table|schedule|academic|program|syllab|b\.?\s?tech|m\.?\s?tech|course|scheme|student", re.I)


def crawl(dept: str, site: str, out: Path, client, max_pages: int = 6) -> int:
    out.mkdir(parents=True, exist_ok=True)
    rows, todo, seen = [], [site], set()
    while todo and len(seen) < max_pages:
        url = todo.pop(0)
        if url in seen:
            continue
        seen.add(url)
        try:
            html = client.get(url)
        except gndec.FetchError as e:
            print(f"  {dept}: skipped {url} ({e})", flush=True)
            continue
        (out / f"page{len(seen)}.html").write_text(html, encoding="utf-8")
        links = finder.extract_links(html, url)
        for ln in links:
            rows.append({"dept": dept, "page": url, **ln})
            same_site = ln["url"].startswith(site.rstrip("/")) and not finder.is_file(ln["url"])
            if same_site and EXPAND.search(ln["text"]) and ln["url"] not in seen and ln["url"] not in todo:
                todo.append(ln["url"])
    with (out / "links.jsonl").open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"  {dept}: {len(seen)} pages, {len(rows)} links", flush=True)
    return len(rows)


PRIORITY = re.compile(r"syllab|time\s*table|b\.?\s?tech|program|scheme|course", re.I)


def deepen(dept: str, site: str, out: Path, client, max_new: int = 4) -> int:
    """A second pass: open the pages the first pass saw links to but did not visit (syllabus, B.Tech, programs...), and add their links."""
    links = out / "links.jsonl"
    rows = [json.loads(line) for line in links.read_text(encoding="utf-8").splitlines() if line.strip()]
    visited = {r["page"] for r in rows}
    todo = []
    for r in rows:
        u = r["url"]
        if u.startswith(site.rstrip("/")) and not finder.is_file(u) and u not in visited and u not in todo and PRIORITY.search(r["text"]) and len(r["text"]) < 90:
            todo.append(u)
    added = 0
    for n, url in enumerate(todo[:max_new], 1):
        try:
            html = client.get(url)
        except gndec.FetchError as e:
            print(f"  {dept}: skipped {url} ({e})", flush=True)
            continue
        (out / f"deep{n}.html").write_text(html, encoding="utf-8")
        new = [{"dept": dept, "page": url, **ln} for ln in finder.extract_links(html, url)]
        rows += new
        added += len(new)
    with links.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"  {dept}: deepened with {min(len(todo), max_new)} pages, +{added} links", flush=True)
    return added


if __name__ == "__main__":
    out = Path(sys.argv[1])
    args = sys.argv[2:]
    mode_deepen = "--deepen" in args
    wanted = [a for a in args if not a.startswith("--")] or list(SITES)
    client = gndec.PoliteClient()
    for d in wanted:
        (deepen if mode_deepen else crawl)(d, SITES[d], out / d, client)
