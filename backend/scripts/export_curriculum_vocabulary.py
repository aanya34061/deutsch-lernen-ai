#!/usr/bin/env python3
"""Export published lesson words for the vocabulary catalog's admin import."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.data.curriculum_manifest import get_curriculum_manifest
from app.models.vocabulary import VocabularyCatalogEntryInput


def main() -> None:
    entries = {}
    for lesson in get_curriculum_manifest()["lessons"]:
        if lesson["publication_status"] != "published":
            continue
        for item in lesson.get("vocabulary", []):
            word = item["word"].strip()
            meaning = (item.get("meaning_en") or "").strip()
            if not word or not meaning:
                continue
            article = item.get("article", "").strip().lower()
            article = article if article in {"der", "die", "das"} else None
            base_word = word
            if article and word.casefold().startswith(f"{article} "):
                base_word = word[len(article) + 1:].strip()
            key = (article, base_word.casefold())
            entry = entries.setdefault(key, {
                "word": word,
                "base_word": base_word,
                "article": article,
                "plural": item.get("plural") or None,
                "meaning_en": meaning,
                "word_type": "noun" if article else "other",
                "levels": [],
                "topics": [],
                "source": "Deutsch Lernen AI curriculum",
            })
            for field, value in (("levels", lesson["cefr_level"]), ("topics", lesson["topic"])):
                if value not in entry[field]:
                    entry[field].append(value)

    payload = [VocabularyCatalogEntryInput(**entry).model_dump(exclude_none=True) for entry in entries.values()]
    print(json.dumps({"entries": payload, "update_existing": False}, ensure_ascii=False))


if __name__ == "__main__":
    main()
