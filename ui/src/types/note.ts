export type Note = {
  id: number;
  title: string;
  content: string;
  summary: string | null;
  createdAt: string;
  updatedAt: string;
};

export type NoteDraft = Pick<Note, "title" | "content">;

/** Size of the shared collection; must match the Knowledge service's app.notes.max-count. */
export const NOTE_LIMIT = 100;