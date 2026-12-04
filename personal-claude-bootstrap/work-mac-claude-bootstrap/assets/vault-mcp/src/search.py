import re

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from config import get_config
from notes import get_all_notes, parse_frontmatter

_index = None  # {"vectorizer", "matrix", "notes"}

# Archived notes still match, but rank below live ones.
ARCHIVED_WEIGHT = 0.5


def _build_search_string(parsed: dict) -> str:
    tags_text = " ".join(parsed.get("tags", []) or [])
    summary_text = parsed.get("summary", "") or ""
    domain_text = parsed.get("domain", "") or ""
    body_text = parsed.get("body", "") or ""
    # Weight: tags 3x, summary and domain 2x, body 1x.
    return "{t} {t} {t} {s} {d} {s} {d} {b}".format(t=tags_text, s=summary_text, d=domain_text, b=body_text)


def build_index() -> dict:
    global _index
    records, search_strings = [], []
    for note in get_all_notes():
        parsed = parse_frontmatter(note["raw_content"])
        records.append({
            "relative_path": note["relative_path"],
            "title": parsed["title"] or note["filename"],
            "summary": parsed["summary"],
            "tags": parsed["tags"],
            "domain": parsed["domain"],
            "status": parsed["status"],
            "updated": parsed["updated"],
            "body": parsed["body"],
        })
        search_strings.append(_build_search_string(parsed))

    if not records:
        _index = {"vectorizer": None, "matrix": None, "notes": []}
        return _index

    vectorizer = TfidfVectorizer(strip_accents="unicode", analyzer="word", ngram_range=(1, 2),
                                 min_df=1, sublinear_tf=True)
    matrix = vectorizer.fit_transform(search_strings)
    _index = {"vectorizer": vectorizer, "matrix": matrix, "notes": records}
    return _index


def invalidate_index() -> None:
    global _index
    _index = None


def _get_excerpt(body: str, query: str, max_len: int = 200) -> str:
    keywords = [w.lower() for w in re.findall(r"\w+", query) if len(w) > 2]
    lower_body = body.lower()
    for kw in keywords:
        pos = lower_body.find(kw)
        if pos != -1:
            return body[max(0, pos - 40): max(0, pos - 40) + max_len].strip()
    return body[:max_len].strip()


def search_vault(query: str, top_k: int = 5, summary_only: bool = False) -> list:
    if _index is None:
        build_index()
    if not _index["notes"]:
        return []

    top_k = max(1, min(top_k, get_config().get("max_results", 10)))
    query_vec = _index["vectorizer"].transform([query])
    scores = cosine_similarity(query_vec, _index["matrix"]).flatten()

    results = []
    for idx in np.argsort(scores)[::-1][:top_k]:
        score = float(scores[idx])
        if score < 0.05:
            continue
        note = _index["notes"][idx]
        if note["status"] == "archived":
            score *= ARCHIVED_WEIGHT
        entry = {
            "relative_path": note["relative_path"],
            "score": round(score, 4),
            "title": note["title"],
            "summary": note["summary"],
            "tags": note["tags"],
            "domain": note["domain"],
            "status": note["status"],
            "updated": note["updated"],
        }
        if not summary_only:
            entry["excerpt"] = _get_excerpt(note["body"], query)
        results.append(entry)

    results.sort(key=lambda r: r["score"], reverse=True)
    return results
