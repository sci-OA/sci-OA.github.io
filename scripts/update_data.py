"""Weekly refresh of data.json.

Metrics: Google Scholar (via `scholarly`). If Scholar blocks the request,
the previous Scholar numbers are kept unchanged.
Papers: OpenAlex (via ORCID). New peer-reviewed works are appended; existing
entries are never removed or rewritten, so hand edits in data.json survive.
Add a DOI to "exclude" in data.json to hide a paper permanently.
"""
import datetime, json, pathlib, sys, time, urllib.request

SCHOLAR_ID = "TOsnYw8AAAAJ"
ORCID = "0009-0002-5051-3253"
OWN = ("ahmad o", "owais ahmad", "o ahmad")
KEEP_TYPES = {"article", "review", "book-chapter", "letter"}
DATA = pathlib.Path(__file__).resolve().parent.parent / "data.json"


def scholar_metrics():
    try:
        from scholarly import scholarly
        a = scholarly.fill(scholarly.search_author_id(SCHOLAR_ID), sections=["indices"])
        m = {"citations": int(a["citedby"]), "h_index": int(a["hindex"]), "i10_index": int(a["i10index"])}
        return m if m["citations"] > 0 else None
    except Exception as e:  # blocked, CAPTCHA, network
        print("Scholar unavailable:", e, file=sys.stderr)
        return None


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "sci-oa.github.io (mailto:owais.aligarh@gmail.com)"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def short_name(name):
    parts = name.replace(".", " ").split()
    if len(parts) < 2:
        return name
    return parts[-1] + " " + "".join(p[0] for p in parts[:-1] if p[0].isalpha()).upper()


def openalex_works():
    a = get(f"https://api.openalex.org/authors/orcid:{ORCID}")
    aid = a["id"].rsplit("/", 1)[-1]
    out, cursor = [], "*"
    while cursor:
        r = get(f"https://api.openalex.org/works?filter=author.id:{aid}&per_page=100&cursor={cursor}"
                "&select=doi,title,publication_year,type,primary_location,authorships")
        out += r["results"]
        cursor = r["meta"].get("next_cursor")
        if not r["results"]:
            break
        time.sleep(0.2)
    return out


def to_pub(w):
    doi = (w.get("doi") or "").replace("https://doi.org/", "").lower()
    src = ((w.get("primary_location") or {}).get("source") or {}).get("display_name") or ""
    if not doi or w.get("type") not in KEEP_TYPES or "zenodo" in src.lower() or "/response" in doi:
        return None
    names = [short_name(x["author"]["display_name"]) for x in w.get("authorships", [])]
    return {"year": w["publication_year"], "doi": doi, "title": w["title"], "authors": ", ".join(names),
            "venue": src + (" (review)" if w["type"] == "review" else "")}


def main():
    d = json.loads(DATA.read_text())
    m = scholar_metrics()
    if m:
        today = datetime.date.today()
        d["metrics"].update(m, source="Google Scholar", updated=today.strftime("%Y-%m"), scholar_ok=today.isoformat())
    try:
        known = {p["doi"] for p in d["publications"]} | {x.lower() for x in d.get("exclude", [])}
        for w in openalex_works():
            p = to_pub(w)
            if p and p["doi"] not in known:
                d["publications"].append(p)
                known.add(p["doi"])
                print("added", p["doi"])
    except Exception as e:
        print("OpenAlex unavailable:", e, file=sys.stderr)
    d["publications"].sort(key=lambda p: -p["year"])  # stable: keeps hand-curated order within a year
    DATA.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n")


if __name__ == "__main__":
    main()
