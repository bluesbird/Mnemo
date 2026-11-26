import type { ReactNode } from "react";
import type { NotesState } from "../hooks/useNotes";
import { NoteEditor } from "./NoteEditor";
import { NoteList } from "./NoteList";

type NotesWorkspaceProps = {
  notes: NotesState;
  /** Shown in the editor area while no note is open. */
  chatWorkspace: ReactNode;
};

export function NotesWorkspace({ notes, chatWorkspace }: NotesWorkspaceProps) {
  return (
    <section className="workspace" aria-label="Notes">
      <NoteList
        notes={notes.filteredNotes}
        totalCount={notes.notes.length}
        selectedId={notes.selectedId}
        loading={notes.loading}
        search={notes.search}
        onSearchChange={notes.setSearch}
        onSelect={notes.selectNoteGuarded}
        onCreate={notes.startNewNoteGuarded}
        onAskChat={notes.closeEditorGuarded}
        chatActive={notes.selectedId === null && !notes.isNew}
      />
      <NoteEditor
        note={notes.selectedNote}
        isNew={notes.isNew}
        draft={notes.draft}
        saving={notes.saving}
        summarizing={notes.summarizing}
        hasUnsavedChanges={notes.hasUnsavedChanges}
        sourcePassages={notes.sourcePassages}
        error={notes.error}
        onDraftChange={notes.setDraft}
        onSave={(event) => void notes.saveNote(event)}
        onDelete={() => void notes.deleteNote()}
        onSummarize={() => void notes.summarizeNote()}
        emptyState={chatWorkspace}
      />
    </section>
  );
}
