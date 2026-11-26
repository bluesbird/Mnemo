import { useEffect, useMemo, useState } from "react";
import type { ChatMessage } from "../types/chat";
import type { Note } from "../types/note";

const CHAT_STORAGE_KEY = "pkh.chat";

function loadChatMessages(): ChatMessage[] {
  try {
    const parsed = JSON.parse(sessionStorage.getItem(CHAT_STORAGE_KEY) ?? "[]");
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

/** Chat messages persisted in session storage, plus note-based starter suggestions. */
export function useChatSession(notes: Note[]) {
  const [messages, setMessages] = useState<ChatMessage[]>(loadChatMessages);
  const [suggestionSeed, setSuggestionSeed] = useState(0);
  const chatIsEmpty = messages.length === 0;

  useEffect(() => {
    try {
      sessionStorage.setItem(CHAT_STORAGE_KEY, JSON.stringify(messages));
    } catch {
      // storage unavailable: chat simply stays in memory
    }
  }, [messages]);

  const suggestions = useMemo(() => {
    const byRecent = [...notes].sort((a, b) =>
      b.updatedAt.localeCompare(a.updatedAt),
    );
    const picked = byRecent.slice(0, 2);
    const rest = byRecent.slice(2);
    if (rest.length > 0) {
      picked.push(rest[Math.floor(Math.random() * rest.length)]);
    }
    return picked.map((note) => `What do my notes say about ${note.title}?`);
    // chatIsEmpty and suggestionSeed re-roll the random pick on clear
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [notes, chatIsEmpty, suggestionSeed]);

  function rerollSuggestions() {
    setSuggestionSeed((seed) => seed + 1);
  }

  return { messages, setMessages, suggestions, rerollSuggestions };
}
