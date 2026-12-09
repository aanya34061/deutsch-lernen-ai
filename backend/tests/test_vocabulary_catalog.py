import pytest

from app.config import settings


@pytest.mark.asyncio
async def test_catalog_import_skips_existing_entries_and_retains_examples(client, monkeypatch):
    monkeypatch.setattr(settings, "ADMIN_USERNAMES", client.username)
    example_source = {
        "german_url": "https://tatoeba.org/en/sentences/show/1",
        "english_url": "https://tatoeba.org/en/sentences/show/2",
        "german_author": "German contributor",
        "english_author": "English contributor",
        "license": "CC BY 2.0 FR",
        "license_url": "https://creativecommons.org/licenses/by/2.0/fr/",
    }
    word = {
        "word": "die Fahrkarte", "base_word": "Fahrkarte", "article": "die",
        "plural": "Fahrkarten", "meaning_en": "ticket", "word_type": "noun",
        "levels": ["A2"], "topics": ["Transportation"],
        "example_de": "Ich habe eine Fahrkarte.", "example_en": "I have a ticket.",
        "example_source": example_source,
    }
    url = "/api/v1/vocabulary/admin/import"
    response = await client.post(url, json={"entries": [word, word]})
    assert response.status_code == 200
    assert response.json()["inserted"] == response.json()["duplicates_skipped"] == 1
    response = await client.post(url, json={"entries": [{**word, "meaning_en": "changed"}]})
    assert response.status_code == 200
    assert response.json()["inserted"] == 0

    page = await client.get("/api/v1/vocabulary/library?level=A2&topic=Transportation")
    found = page.json()["items"]
    assert len(found) == 1
    assert found[0]["meaning_en"] == "ticket"
    assert found[0]["example_source"] == example_source

    entry_url = f"/api/v1/vocabulary/library/{found[0]['id']}"
    progress = await client.patch(entry_url + "/progress", json={"status": "learning"})
    assert progress.status_code == 200
    assert progress.json()["progress"]["status"] == "learning"
    review = await client.post(entry_url + "/review", json={"correct": True})
    assert review.status_code == 200
    assert review.json()["progress"]["correct_count"] == 1
