import pytest


def test_sync_indexes_then_skips_unchanged(indexing, knowledge, ollama):
    knowledge.put(1, "Quokka", "Quokkas live on Rottnest Island.")
    assert indexing.sync_note(1).action == "indexed"
    calls = ollama.embed_calls
    assert indexing.sync_note(1).action == "skipped"
    assert ollama.embed_calls == calls


def test_sync_reindexes_changed_note(indexing, knowledge):
    knowledge.put(1, "Quokka", "v1")
    indexing.sync_note(1)
    knowledge.put(1, "Quokka", "v2")
    assert indexing.sync_note(1).action == "indexed"


def test_sync_deletes_when_note_is_gone(indexing, query, knowledge):
    knowledge.put(1, "Quokka", "text")
    indexing.sync_note(1)
    del knowledge.notes[1]
    assert indexing.sync_note(1).action == "deleted"
    assert query.answer_query("anything", top_k=4).sources == []


def test_reconcile_indexes_skips_and_removes_orphans(indexing, knowledge):
    knowledge.put(1, "A", "alpha")
    knowledge.put(2, "B", "beta")
    indexing.sync_note(1)
    indexing.sync_note(2)
    knowledge.put(3, "C", "gamma")
    del knowledge.notes[2]
    result = indexing.reconcile_index()
    assert result.indexed_note_ids == [3]
    assert result.skipped_note_ids == [1]
    assert result.deleted_note_ids == [2]


def test_rebuild_reindexes_everything(indexing, knowledge):
    knowledge.put(1, "A", "alpha")
    indexing.sync_note(1)
    assert indexing.rebuild_index().indexed_note_ids == [1]


def test_rebuild_failing_midway_raises_and_reconcile_restores_the_index(
    indexing, knowledge, ollama, monkeypatch
):
    for note_id, title in ((1, "A"), (2, "B"), (3, "C")):
        knowledge.put(note_id, title, f"{title} content")
    embed = ollama.embed_documents
    calls = {"count": 0}

    def fail_on_second_note(texts):
        calls["count"] += 1
        if calls["count"] == 2:
            raise RuntimeError("Ollama unavailable")
        return embed(texts)

    monkeypatch.setattr(ollama, "embed_documents", fail_on_second_note)

    with pytest.raises(RuntimeError, match="Ollama unavailable"):
        indexing.rebuild_index()
    # The failure must not leave the index lock held.
    assert not indexing._index_lock.locked()

    monkeypatch.setattr(ollama, "embed_documents", embed)
    result = indexing.reconcile_index()

    assert result.skipped_note_ids == [1]
    assert result.indexed_note_ids == [2, 3]
