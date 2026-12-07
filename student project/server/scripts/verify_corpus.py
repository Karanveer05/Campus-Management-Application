"""Open the proposed candidates (politely) and keep only those whose content confirms them.

    python -m scripts.verify_corpus

Confirmed candidates become positive training rows; candidates that fail the content check become "other" (hard negatives);
candidates beyond the per-department limit are left out of training because they were never checked.
"""
import json
import re
from collections import Counter, defaultdict

from app.services import finder, gndec, gndec_syllabus
from scripts.label_corpus import CANDIDATES, OUT

LIMIT = {"timetable_file": 2, "timetable_page": 2, "syllabus_file": 3, "syllabus_page": 2}


def confirm(row: dict, client) -> bool:
    kind, url = row["guess"], row["url"]
    if kind == "timetable_file":
        return finder.looks_like_fet_timetable(client.get(url))
    if kind == "timetable_page":
        html = client.get(url)
        return finder.looks_like_timetable_page(html) or bool(re.search(r"days_horizontal|_groups_|_years_", html))
    if kind == "syllabus_file":
        text = gndec_syllabus.pdf_text(client.get_bytes(url))
        return None if finder.is_scanned(text) else finder.looks_like_syllabus(text)       # a scan cannot be judged: left out of training
    if kind == "syllabus_page":
        links = finder.extract_links(client.get(url), url)
        return any(ln["url"].lower().endswith(".pdf") and re.search(r"syllabus", ln["text"] + ln["url"], re.I) for ln in links)
    return False


CACHE = CANDIDATES.with_name("finder_verified.json")      # url -> True/False, so a re-run does not fetch the same file twice


def main() -> None:
    cands = [json.loads(line) for line in CANDIDATES.read_text(encoding="utf-8").splitlines() if line.strip()]
    cache = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}
    client = gndec.PoliteClient()
    done: Counter = Counter()
    kept = []
    for row in cands:
        key = (row["dept"], row["guess"])
        if done[key] >= LIMIT[row["guess"]]:
            continue
        done[key] += 1
        if row["url"] in cache:
            ok = cache[row["url"]]
        else:
            try:
                ok = confirm(row, client)
            except Exception as e:
                print(f"  {row['dept']} {row['guess']}: could not check {row['url'][-50:]} ({e.__class__.__name__})", flush=True)
                continue
            cache[row["url"]] = ok
            CACHE.write_text(json.dumps(cache), encoding="utf-8")
        if ok is None:
            print(f"  {row['dept']:12s} {row['guess']:15s} unreadable {row['url'][-60:]}", flush=True)
            continue
        print(f"  {row['dept']:12s} {row['guess']:15s} {'CONFIRMED' if ok else 'rejected '} {row['url'][-60:]}", flush=True)
        kept.append({k: v for k, v in row.items() if k not in ("guess",)} | {"label": row["guess"] if ok else "other"})
    rows = [json.loads(line) for line in OUT.read_text(encoding="utf-8").splitlines() if line.strip()] + kept
    relabelled = propagate_to_pages(rows)
    OUT.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    print("added", len(kept), dict(Counter(r["label"] for r in kept)), "| pages relabelled from the files they hold:", relabelled)


def propagate_to_pages(rows: list[dict]) -> int:
    """A page that holds a CONFIRMED syllabus (or timetable) file is a syllabus (or timetable) page. Links that lead to such pages, from any other page's
    menu, get that label. This teaches the finder the pages one step above the files without opening anything more."""
    holders: dict[str, set[tuple[str, str]]] = {"syllabus_page": set(), "timetable_page": set()}
    for r in rows:
        if r.get("page") and r["label"] in ("syllabus_file", "timetable_file"):
            holders[r["label"].replace("_file", "_page")].add((r["dept"], r["page"]))
    changed = 0
    for r in rows:
        if r["label"] != "other" or finder.is_file(r["url"]) or r["url"].rstrip("/").count("/") <= 2:      # not a file, and not the department's front page
            continue
        for kind, held in holders.items():
            if (r["dept"], r["url"]) in held:
                r["label"] = kind
                changed += 1
                break
    return changed


if __name__ == "__main__":
    main()
