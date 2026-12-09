#!/usr/bin/env python3
"""Build the CC BY-SA catalog supplement from local, attributed releases."""

import argparse
import bz2
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
import sqlite3
import sys
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.data.curriculum_manifest import get_curriculum_manifest

LEVEL_TARGETS = {"A1": 720, "A2": 1280, "B1": 2200}
POS = {
    "ADJ": ("adjective", ("adj",)), "ADV": ("adverb", ("adv",)),
    "ADP": ("preposition", ("prep", "postp")), "AUX": ("verb", ("verb",)),
    "VERB": ("verb", ("verb",)), "NOUN": ("noun", ("noun",)),
    "PRON": ("pronoun", ("pron", "det")), "DET": ("other", ("det", "article", "num")),
    "CCONJ": ("connector", ("conj",)), "SCONJ": ("connector", ("conj",)),
    "PART": ("other", ("particle", "adv")), "INTJ": ("other", ("intj", "phrase")),
}
THEMES = {
    "Family": r"family|parent|mother|father|sibling|brother|sister|wife|husband|daughter|son|cousin|relative|grand",
    "Food and Drink": r"food|drink|cook|bake|eat|bread|cheese|meal|meat|fruit|vegetable|restaurant|taste|snack|spice|soup|fish",
    "Travel": r"travel|hotel|touris|holida|journey|trip|border|luggage|flight|passport|airport|reserv",
    "Work": r"work|job|office|employ|career|profession|colleague|business|company|salary|customer|manager|contract",
    "Education": r"school|learn|teach|student|exam|lesson|course|university|degree|study|studies|homework|education",
    "Health": r"health|illness|doctor|hospital|medic|drug|disease|treatment|mental|injur|pain|body|blood|sick|symptom",
    "Shopping": r"shop|store|buy|sell|price|cost|cash|market|expensive|cheap|receipt|pay|discount|purchase|cloth",
    "Daily Routines": r"sleep|morning|evening|breakfast|shower|wash|clean|wake|rest|daily|house|home|room|bath|bed",
    "Transportation": r"train|bus|car|bicycle|bike|tram|metro|station|ticket|driv|traffic|road|rail|transport|vehicle",
    "Emotions": r"feel|emotion|happy|sad|angry|love|fear|worried|worry|surpris|joy|hate|mood|stress|excite|disappoint",
    "Technology": r"computer|digit|software|phone|internet|email|web|technolog|screen|data|file|online|device|machine|electric",
    "Common Expressions": r"greet|hello|goodbye|thank|please|excuse|indeed|again|always|never|perhaps|certainly",
}
THEME_PATTERNS = {
    name: re.compile(r"\b(?:" + "|".join(cue + (r"\w*" if len(cue) > 4 else "s?") for cue in expression.split("|")) + r")\b", re.I)
    for name, expression in THEMES.items()
}
FEATURES = {"pres.1sg": "ich", "pres.2sg": "du", "pres.3sg": "er/sie/es",
            "pres.1pl": "wir", "pres.2pl": "ihr", "pres.3pl": "sie/Sie",
            "impf.1sg": "Präteritum", "impf.3sg": "Präteritum", "part.perf": "Partizip II"}
LICENSE = "https://creativecommons.org/licenses/by-sa/4.0/"
WORD = re.compile(r"[A-Za-zÄÖÜäöüßẞ]+(?:-[A-Za-zÄÖÜäöüßẞ]+)?\Z")
TOKENS = re.compile(r"[^\W\d_]+", re.UNICODE)
BLOCKED = re.compile(r"\b(?:slur|vulgar|offensive|misspelling|obsolete|archaic|rare form|alternative spelling|nonstandard|bullshit|fuck\w*|shit)\b", re.I)


COMMON_GLOSSES = {
    "ich": "I", "du": "you (informal singular)", "er": "he", "sie": "she; they", "wir": "we",
    "ihr": "you (informal plural); her", "mir": "to me; for me", "mich": "me (accusative)",
    "dir": "to you; for you", "dich": "you (informal singular, accusative)",
    "es": "it", "ja": "yes", "nein": "no", "ein": "a; an; one",
    "kein": "no; not a; not any", "bitte": "please; you're welcome",
    "danke": "thank you", "im": "in the", "am": "at the; on the",
    "zum": "to the; for the", "zur": "to the; for the", "vom": "from the; of the",
}
NOVICE_EXAMPLES = {
    "wir": ("Wir lernen zusammen.", "We study together."),
    "er": ("Er kommt aus Berlin.", "He comes from Berlin."),
    "ja": ("Ja, ich habe Zeit.", "Yes, I have time."),
    "ein": ("Ich habe ein Fahrrad.", "I have a bicycle."),
    "mir": ("Das Buch gehört mir.", "The book belongs to me."),
    "mich": ("Kannst du mich hören?", "Can you hear me?"),
    "dir": ("Ich helfe dir morgen.", "I'll help you tomorrow."),
    "dich": ("Ich sehe dich am Montag.", "I'll see you on Monday."),
    "es": ("Ich sehe das Kind. Es spielt.", "I see the child. It is playing."),
    "bitte": ("Ein Glas Wasser, bitte.", "A glass of water, please."),
    "danke": ("Danke für deine Hilfe.", "Thanks for your help."),
}


def rows_in(path):
    with bz2.open(path, "rt", encoding="utf-8") as stream:
        for line in stream:
            yield line.rstrip("\n").split("\t")


def example_index(german_path, english_path, links_path, needed):
    german, english = {}, {}
    for sentence_id, _, sentence, author, *_ in rows_in(german_path):
        tokens = {word.casefold() for word in TOKENS.findall(sentence)} & needed
        if tokens and author and 4 <= len(sentence.split()) <= 13 and len(sentence) <= 115:
            german[sentence_id] = (sentence, author, tokens)
    linked = defaultdict(list)
    for german_id, english_id in rows_in(links_path):
        if german_id in german:
            linked[english_id].append(german_id)
    for sentence_id, _, sentence, author, *_ in rows_in(english_path):
        if sentence_id in linked and author and 3 <= len(sentence.split()) <= 16 and len(sentence) <= 130:
            english[sentence_id] = (sentence, author)
    pairs = defaultdict(list)
    for english_id, (translation, english_author) in english.items():
        for german_id in linked[english_id]:
            sentence, german_author, tokens = german[german_id]
            choice = (len(sentence.split()), german_id, english_id, sentence, translation, german_author, english_author)
            for token in tokens:
                pairs[token].append(choice)
    return pairs


def gloss_for(dictionary, word, valid_pos):
    for pos, gloss in dictionary.execute(
        "SELECT pos, gloss FROM senses WHERE word = ? ORDER BY sort_order, id", (word.lower(),)
    ):
        gloss = gloss.strip()
        if re.search(r"(?:first|second|third)[-/a-z ]*person .* of |(?:accusative|dative|genitive|nominative) .* of ", gloss, re.I):
            continue
        if pos not in valid_pos or not 1 < len(gloss) <= 130 or BLOCKED.search(gloss):
            continue
        if re.match(r"(?:inflection of|plural of|past (?:tense|participle) of|form of|comparative(?: degree)? of|superlative(?: degree)? of|dative of|feminine of|conjugation of|clipping of)\b|(?:preterite|present indicative|subjunctive|imperative) of", gloss, re.I):
            continue
        return gloss
    return None


def curriculum_coverage():
    existing = defaultdict(set)
    for lesson in get_curriculum_manifest()["lessons"]:
        for item in lesson.get("vocabulary", []):
            article = (item.get("article") or "").strip().lower()
            if article not in {"der", "die", "das"}:
                article = ""
            word = item["word"].strip().casefold()
            if article and word.startswith(article + " "):
                word = word[len(article) + 1:]
            if item.get("meaning_en"):
                existing[(article, word)].add(lesson["cefr_level"])
    return existing


def build_lexicon(wordhoard, dictionary):
    existing = curriculum_coverage()
    totals = Counter(level for memberships in existing.values() for level in memberships)
    lexicon, keys = [], set(existing)
    query = """
        SELECT id, lemma, pos, gender, frequency_rank, cefr_estimate
        FROM word WHERE lang = 'de' AND cefr_estimate IN ('A1','A2','B1')
        ORDER BY CASE cefr_estimate WHEN 'A1' THEN 1 WHEN 'A2' THEN 2 ELSE 3 END, frequency_rank, id
    """
    for identifier, lemma, source_pos, article, _, level in wordhoard.execute(query):
        if totals[level] >= LEVEL_TARGETS[level] or source_pos not in POS or not WORD.fullmatch(lemma):
            continue
        part, dictionary_pos = POS[source_pos]
        if len(lemma) < 2 and source_pos not in {"DET", "ADP"}:
            continue
        if part == "noun" and (article not in {"der", "die", "das"} or lemma in COMMON_GLOSSES):
            continue
        article = article if part == "noun" else None
        key = (article or "", lemma.casefold())
        if key in keys:
            continue
        base = lemma[0].upper() + lemma[1:] if part == "noun" else lemma
        gloss = COMMON_GLOSSES.get(lemma) if part != "noun" else None
        gloss = gloss or gloss_for(dictionary, base, dictionary_pos)
        if not gloss:
            continue
        forms = dict(wordhoard.execute(
            "SELECT feature, form FROM word_form WHERE word_id = ? AND feature != 'surface' ORDER BY form DESC", (identifier,)
        ))
        categories = [topic for topic, pattern in THEME_PATTERNS.items() if pattern.search(gloss)]
        if not categories:
            categories = ["Common Expressions" if part in {"connector", "pronoun", "preposition"} else "General"]
        entry = {
            "word": f"{article} {base}" if article else base, "base_word": base,
            "meaning_en": gloss, "word_type": part, "levels": [level], "topics": categories,
            "status": "published", "source": "Wordhoard and Wiktionary contributors · CC BY-SA 4.0",
            "source_url": "https://en.wiktionary.org/wiki/" + quote(base) + "#German",
        }
        if article:
            entry["article"] = article
            plural = forms.get("nom.pl") or forms.get("pl")
            if plural:
                entry["plural"] = plural
        if part == "verb":
            conjugations = [f"{label}: {forms[feature]}" for feature, label in FEATURES.items() if forms.get(feature)]
            if conjugations:
                entry["verb_forms"] = {"forms": conjugations}
        example_keys = {base.casefold()}
        example_keys.update(form.casefold() for feature, form in forms.items()
                            if feature in FEATURES or feature in {"pl", "nom.pl", "gen.sg"} if WORD.fullmatch(form))
        lexicon.append((entry, example_keys))
        keys.add(key)
        totals[level] += 1
    return lexicon, totals


def attach_examples(lexicon, examples):
    used = set()
    stopwords = set("with from that this into other person something someone very also used have some they their which when while form word".split())
    for entry, example_keys in lexicon:
        if entry["base_word"] in NOVICE_EXAMPLES and entry["word_type"] != "noun":
            entry["example_de"], entry["example_en"] = NOVICE_EXAMPLES[entry["base_word"]]
            continue
        gloss_words = {word.casefold() for word in TOKENS.findall(entry["meaning_en"]) if len(word) > 2 and word.casefold() not in stopwords}
        candidates = set(item for key in example_keys for item in examples.get(key, []))
        # Require a meaning match as well as a German form match to reduce homograph errors.
        matched = [item for item in candidates if item[1] not in used and gloss_words.intersection(
            word.casefold() for word in TOKENS.findall(item[4])
        )]
        if not matched:
            continue
        _, de_id, en_id, german, english, german_author, english_author = min(matched)
        used.add(de_id)
        entry["example_de"], entry["example_en"] = german, english
        entry["example_source"] = {
            "german_url": f"https://tatoeba.org/en/sentences/show/{de_id}",
            "english_url": f"https://tatoeba.org/en/sentences/show/{en_id}",
            "german_author": german_author, "english_author": english_author,
            "license": "CC BY 2.0 FR", "license_url": "https://creativecommons.org/licenses/by/2.0/fr/",
        }


def original_expressions():
    path = Path(__file__).resolve().parents[1] / "app/data/vocabulary/a2-expressions.tsv"
    for line in path.read_text(encoding="utf-8").splitlines():
        topic, word, meaning, german, english = line.split("\t")
        yield {
            "word": word, "base_word": word, "meaning_en": meaning,
            "word_type": "expression", "levels": ["A2"], "topics": [topic],
            "example_de": german, "example_en": english,
            "source": "Deutsch Lernen AI original examples", "status": "published",
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("wordhoard", "dictionary", "german_sentences", "english_sentences", "links", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    with sqlite3.connect(f"{args.wordhoard.resolve().as_uri()}?mode=ro", uri=True) as wordhoard, \
         sqlite3.connect(f"{args.dictionary.resolve().as_uri()}?mode=ro", uri=True) as dictionary:
        lexicon, totals = build_lexicon(wordhoard, dictionary)
    needed = set().union(*(word_forms for _, word_forms in lexicon))
    attach_examples(lexicon, example_index(args.german_sentences, args.english_sentences, args.links, needed))
    entries = [entry for entry, _ in lexicon]
    entries.extend(original_expressions())
    keys = [(entry.get("article", ""), entry["base_word"].casefold()) for entry in entries]
    if len(set(keys)) != len(keys):
        raise ValueError("Vocabulary build produced duplicate canonical keys")
    totals.update("A2" for _ in original_expressions())
    with args.output.open("w", encoding="utf-8") as output:
        output.write('{"update_existing":false,"entries":[\n')
        for index, entry in enumerate(entries):
            if index:
                output.write(",\n")
            output.write(json.dumps(entry, ensure_ascii=False, separators=(",", ":")))
        output.write("\n]}\n")
    print(f"New entries: {len(entries)}. Expected per-level totals: {dict(totals)}.")
    print(f"Example pairs: {sum(bool(entry.get('example_de')) for entry in entries)}. "
          f"License: {LICENSE}")


if __name__ == "__main__":
    main()
