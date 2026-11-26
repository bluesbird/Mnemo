import { useEffect } from "react";
import { AboutPage } from "./components/AboutPage";
import { ChatWorkspace } from "./components/ChatWorkspace";
import { NotesWorkspace } from "./components/NotesWorkspace";
import { useChatSession } from "./hooks/useChatSession";
import { useNotes } from "./hooks/useNotes";
import { useTheme } from "./hooks/useTheme";

function App() {
  const isAboutPage = window.location.pathname === "/about";
  const notes = useNotes({ enabled: !isAboutPage });
  const chat = useChatSession(notes.notes);
  const { darkMode, themeError, toggleTheme } = useTheme();

  useEffect(() => {
    if (window.location.hash) {
      window.history.replaceState(
        null,
        "",
        `${window.location.pathname}${window.location.search}`,
      );
    }
  }, []);

  return (
    <main className="app-shell">
      <header className="topbar">
        <a
          className="brand"
          href="/"
          aria-label="Mnemo notes"
        >
          <img
            className="brand-mark"
            src="/mnemo.svg"
            alt=""
            width="38"
            height="38"
          />
          <span className="brand-copy">
            <span className="brand-name">Mnemo</span>
            <span className="brand-subtitle">Personal Knowledge Hub</span>
          </span>
        </a>
        <nav className="topbar-nav" aria-label="Primary navigation">
          <button
            type="button"
            className="topbar-theme-button"
            onClick={toggleTheme}
            aria-label={darkMode ? "Switch to light mode" : "Switch to dark mode"}
            aria-pressed={darkMode}
          >
            {darkMode ? (
              <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
                <circle cx="12" cy="12" r="4" />
                <path d="M12 2v2m0 16v2M4.93 4.93l1.42 1.42m11.3 11.3 1.42 1.42M2 12h2m16 0h2M4.93 19.07l1.42-1.42m11.3-11.3 1.42-1.42" />
              </svg>
            ) : (
              <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
                <path d="M20.5 15.1A8.8 8.8 0 0 1 8.9 3.5a8.8 8.8 0 1 0 11.6 11.6Z" />
              </svg>
            )}
          </button>
          <a
            className="topbar-repo-link"
            href="https://github.com/bluesbird/Mnemo"
            target="_blank"
            rel="noopener noreferrer"
            aria-label="Mnemo on GitHub (opens in a new tab)"
            title="View Mnemo on GitHub"
          >
            <svg
              width="20"
              height="20"
              viewBox="0 0 24 24"
              fill="currentColor"
              aria-hidden="true"
              focusable="false"
            >
              <path d="M12 .75a11.25 11.25 0 0 0-3.56 21.92c.56.1.77-.24.77-.54v-2.1c-3.13.68-3.79-1.33-3.79-1.33-.51-1.3-1.25-1.65-1.25-1.65-1.02-.7.08-.68.08-.68 1.13.08 1.73 1.16 1.73 1.16 1 1.72 2.63 1.22 3.27.93.1-.73.39-1.22.71-1.5-2.5-.28-5.13-1.25-5.13-5.56 0-1.23.44-2.23 1.16-3.02-.12-.28-.5-1.43.11-2.98 0 0 .95-.3 3.1 1.15a10.8 10.8 0 0 1 5.64 0c2.15-1.46 3.1-1.15 3.1-1.15.61 1.55.23 2.7.11 2.98.72.79 1.16 1.79 1.16 3.02 0 4.32-2.64 5.28-5.15 5.56.4.35.76 1.03.76 2.08v3.09c0 .3.2.65.78.54A11.25 11.25 0 0 0 12 .75Z" />
            </svg>
          </a>
        </nav>
      </header>

      {themeError && (
        <p className="theme-storage-error" role="status">
          {themeError}
        </p>
      )}

      {isAboutPage ? (
        <AboutPage />
      ) : (
        <div className="view">
          <NotesWorkspace
            notes={notes}
            chatWorkspace={
              <ChatWorkspace
                embedded
                messages={chat.messages}
                onMessagesChange={chat.setMessages}
                suggestions={chat.suggestions}
                onClear={chat.rerollSuggestions}
                onOpenNote={(noteId, passages) =>
                  void notes.openCitedNoteGuarded(noteId, passages)
                }
              />
            }
          />
        </div>
      )}

      <footer className="page-footer">
        <p className="demo-notice">
          <strong>Public demo:</strong> notes are shared and anyone can change or delete them.
          Use fictional data only. AI requests send note content to Groq; answers may be wrong.
        </p>
        <a className="about-link" href="/about">
          About Mnemo
        </a>
      </footer>
    </main>
  );
}

export default App;
