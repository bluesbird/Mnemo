import { useEffect, useMemo, useState } from "react";
import type { FormEvent } from "react";
import {
  createNote,
  deleteNote as deleteNoteRequest,
  listNotes,
  summarizeNote as summarizeNoteRequest,
  updateNote,
} from "../api/notes";
import { NOTE_LIMIT, type Note, type NoteDraft } from "../types/note";

const EMPTY_DRAFT: NoteDraft = { title: "", content: "" };
const NO_PASSAGES: string[] = [];

function sortNotesNewestFirst(notes: Note[]): Note[] {
  return [...notes].sort(
    (a, b) =>
      b.updatedAt.localeCompare(a.updatedAt) ||
      b.id - a.id,
  );
}

function errorMessage(cause: unknown, fallback: string): string {
  return cause instanceof Error ? cause.message : fallback;
}

/**
 * Note collection, selection and editor state, plus the CRUD and summary actions on it.
 * Actions suffixed "Guarded" ask before discarding unsaved edits.
 */
export function useNotes({ enabled = true }: { enabled?: boolean } = {}) {
  const [notes, setNotes] = useState<Note[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [draft, setDraft] = useState<NoteDraft>(EMPTY_DRAFT);
  const [isNew, setIsNew] = useState(false);
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [summarizing, setSummarizing] = useState(false);
  const [error, setError] = useState("");
  const [sourceHighlight, setSourceHighlight] = useState<{
    noteId: number;
    passages: string[];
  } | null>(null);

  const selectedNote = notes.find((note) => note.id === selectedId) ?? null;
  const filteredNotes = useMemo(() => {
    const query = search.trim().toLowerCase();
    if (!query) return notes;
    return notes.filter((note) =>
      `${note.title} ${note.content}`
        .toLowerCase()
        .includes(query),
    );
  }, [notes, search]);
  const hasUnsavedChanges =
    selectedNote !== null &&
    (draft.title !== selectedNote.title ||
      draft.content !== selectedNote.content);
  const sourcePassages =
    sourceHighlight !== null && sourceHighlight.noteId === selectedId
      ? sourceHighlight.passages
      : NO_PASSAGES;

  async function loadNotes() {
    setLoading(true);
    setError("");
    try {
      const result = await listNotes();
      setNotes(sortNotesNewestFirst(result));
      if (
        selectedId !== null &&
        !result.some((note) => note.id === selectedId)
      ) {
        setSelectedId(null);
        setDraft(EMPTY_DRAFT);
      }
    } catch (cause) {
      setError(errorMessage(cause, "Could not load notes."));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (enabled) void loadNotes();
    // Load once per enablement; loadNotes reads current state when it runs.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [enabled]);

  function selectNote(note: Note) {
    setSelectedId(note.id);
    setDraft({ title: note.title, content: note.content });
    setIsNew(false);
    setSourceHighlight(null);
    setError("");
  }

  function confirmDiscardChanges(): boolean {
    const hasUnsavedNewNote =
      isNew && (draft.title.trim() !== "" || draft.content.trim() !== "");
    return (
      !(hasUnsavedChanges || hasUnsavedNewNote) ||
      window.confirm("You have unsaved changes. Discard them?")
    );
  }

  function selectNoteGuarded(note: Note) {
    if (note.id === selectedId || !confirmDiscardChanges()) return;
    selectNote(note);
  }

  function startNewNoteGuarded() {
    if (notes.length >= NOTE_LIMIT) {
      setError(`The ${NOTE_LIMIT}-note limit has been reached. Delete a note before adding another.`);
      return;
    }
    if (!confirmDiscardChanges()) return;
    setSelectedId(null);
    setDraft(EMPTY_DRAFT);
    setIsNew(true);
    setError("");
  }

  /** Closes the editor (the chat is shown in its place). */
  function closeEditorGuarded() {
    if (!confirmDiscardChanges()) return;
    setSelectedId(null);
    setDraft(EMPTY_DRAFT);
    setIsNew(false);
    setSourceHighlight(null);
    setError("");
  }

  async function saveNote(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    setError("");
    try {
      let saved: Note;
      if (isNew) {
        saved = await createNote(draft);
      } else if (selectedNote) {
        saved = await updateNote(selectedNote.id, draft);
      } else {
        return;
      }
      setNotes((current) =>
        sortNotesNewestFirst(isNew
          ? [saved, ...current]
          : current.map((note) => (note.id === saved.id ? saved : note))),
      );
      setSelectedId(saved.id);
      setDraft({ title: saved.title, content: saved.content });
      setIsNew(false);
    } catch (cause) {
      setError(errorMessage(cause, "Could not save note."));
    } finally {
      setSaving(false);
    }
  }

  async function deleteNote() {
    if (
      !selectedNote ||
      saving ||
      summarizing ||
      !window.confirm(`Delete “${selectedNote.title}”?`)
    )
      return;
    setError("");
    try {
      await deleteNoteRequest(selectedNote.id);
      setNotes((current) =>
        current.filter((note) => note.id !== selectedNote.id),
      );
      setSelectedId(null);
      setDraft(EMPTY_DRAFT);
      setIsNew(false);
    } catch (cause) {
      setError(errorMessage(cause, "Could not delete note."));
    }
  }

  async function summarizeNote() {
    if (!selectedNote || saving || summarizing || hasUnsavedChanges) return;
    setSummarizing(true);
    setError("");
    const requested = selectedNote;
    try {
      const summarized = await summarizeNoteRequest(requested.id);
      setNotes((current) =>
        sortNotesNewestFirst(
          current.map((note) => (note.id === summarized.id ? summarized : note)),
        ),
      );
      // The summary describes the server's current content, which another user may have
      // changed. Show that content, unless the user started editing while summarizing;
      // otherwise the stale text would look like an unsaved edit and could be saved back.
      setDraft((current) =>
        current.title === requested.title && current.content === requested.content
          ? { title: summarized.title, content: summarized.content }
          : current,
      );
    } catch (cause) {
      setError(errorMessage(cause, "Could not summarize note."));
    } finally {
      setSummarizing(false);
    }
  }

  /** Opens a note cited by the chat and highlights the retrieved passages. */
  async function openCitedNoteGuarded(noteId: number, passages: string[]) {
    if (selectedId !== noteId && !confirmDiscardChanges()) return;

    const current = notes.find((note) => note.id === noteId);
    if (current) {
      if (selectedId !== noteId) selectNote(current);
      setSourceHighlight({ noteId, passages });
      return;
    }

    setError("");
    try {
      const result = await listNotes();
      setNotes(sortNotesNewestFirst(result));
      const match = result.find((note) => note.id === noteId);
      if (match) {
        selectNote(match);
        setSourceHighlight({ noteId, passages });
      } else {
        setError(`Source note #${noteId} is no longer available.`);
      }
    } catch (cause) {
      setError(errorMessage(cause, "Could not load the source note."));
    }
  }

  return {
    notes,
    filteredNotes,
    selectedId,
    selectedNote,
    draft,
    isNew,
    search,
    loading,
    saving,
    summarizing,
    error,
    hasUnsavedChanges,
    sourcePassages,
    setSearch,
    setDraft,
    selectNoteGuarded,
    startNewNoteGuarded,
    closeEditorGuarded,
    saveNote,
    deleteNote,
    summarizeNote,
    openCitedNoteGuarded,
  };
}

export type NotesState = ReturnType<typeof useNotes>;
