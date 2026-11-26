import { NOTE_LIMIT, type Note } from "../types/note";
import { SearchBar } from "./SearchBar";

type NoteListProps = {
  notes: Note[];
  totalCount: number;
  selectedId: number | null;
  loading: boolean;
  search: string;
  onSearchChange: (value: string) => void;
  onSelect: (note: Note) => void;
  onCreate: () => void;
  onAskChat: () => void;
  /** The chat is already shown, so "Ask Chatbot" has nothing to do. */
  chatActive: boolean;
};

export function NoteList({
  notes,
  totalCount,
  selectedId,
  loading,
  search,
  onSearchChange,
  onSelect,
  onCreate,
  onAskChat,
  chatActive,
}: NoteListProps) {
  return (
    <aside className="note-sidebar">
      <div className="sidebar-heading">
        <div>
          <h1>
            Notes <span>{totalCount}</span>
          </h1>
        </div>
        <button
          className="ask-chat-button"
          type="button"
          onClick={onAskChat}
          disabled={chatActive}
          title={chatActive ? "The chatbot is already open" : undefined}
        >
          Ask Chatbot
        </button>
      </div>

      <SearchBar value={search} onChange={onSearchChange} />

      <div className="note-list" aria-label="Note list">
        {loading && <p className="list-message">Loading notes…</p>}
        {!loading && notes.length === 0 && (
          <p className="list-message">
            {search
              ? "No matching notes."
              : "No notes yet. Create one to get started."}
          </p>
        )}
        {notes.map((note) => (
          <button
            className={`note-row${selectedId === note.id ? " is-selected" : ""}`}
            key={note.id}
            type="button"
            onClick={() => onSelect(note)}
          >
            <span className="note-row-title">{note.title}</span>
            <span className="note-row-preview">{note.content}</span>
            <span className="note-row-date">
              {new Date(note.updatedAt).toLocaleDateString(undefined, {
                month: "short",
                day: "numeric",
              })}
            </span>
          </button>
        ))}
      </div>
      <button
        className="create-note-fab"
        type="button"
        onClick={onCreate}
        aria-label="Create note"
        disabled={totalCount >= NOTE_LIMIT}
        title={totalCount >= NOTE_LIMIT
          ? `Delete a note before adding another (${NOTE_LIMIT}-note limit).`
          : "Create a new note"}
      >
        <span aria-hidden="true">+</span>
      </button>
      <div className="sidebar-footer">
        {totalCount >= NOTE_LIMIT
          ? `${NOTE_LIMIT}-note limit reached. Delete a note to add another.`
          : `${totalCount} ${totalCount === 1 ? "note" : "notes"} in your library`}
      </div>
    </aside>
  );
}