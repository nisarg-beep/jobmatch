// Top-level app layout: resume upload sidebar + a tabbed main area for
// either the conversational chat or a direct job search view.
//
// This component is also the auth gate. The app requires a logged-in user
// because the resume (and therefore the personalisation) is stored against
// an account. On mount it checks for a saved token, validates it against
// GET /auth/me, and restores the user's profile if the token is still good.

import { useCallback, useEffect, useState } from "react";
import AuthForm from "./components/AuthForm";
import ResumeUpload from "./components/ResumeUpload";
import ChatWindow from "./components/ChatWindow";
import JobCard from "./components/JobCard";
import {
  UNAUTHORIZED_EVENT,
  clearToken,
  getCurrentUser,
  getMyResume,
  getToken,
  resetSession,
  searchJobs,
  setToken,
} from "./api/client";

// "checking" covers the brief window where we ask the backend whether the
// stored token is still valid.
const AUTH_CHECKING = "checking";
const AUTH_GUEST = "guest";
const AUTH_USER = "user";

export default function App() {
  const [authState, setAuthState] = useState(AUTH_CHECKING);
  const [user, setUser] = useState(null);
  const [resumeProfile, setResumeProfile] = useState(null);

  const [activeTab, setActiveTab] = useState("chat"); // "chat" | "search"

  const [searchQuery, setSearchQuery] = useState("");
  const [searchResults, setSearchResults] = useState([]);
  const [isSearching, setIsSearching] = useState(false);
  const [searchError, setSearchError] = useState("");

  // Loads the user's stored resume, if they have one. A 404 simply means
  // "no resume yet" — not an error worth surfacing.
  const loadResume = useCallback(async () => {
    try {
      const profile = await getMyResume();
      setResumeProfile(profile);
    } catch {
      setResumeProfile(null);
    }
  }, []);

  // Restore the session on mount if we have a token.
  useEffect(() => {
    let cancelled = false;

    async function restoreSession() {
      if (!getToken()) {
        setAuthState(AUTH_GUEST);
        return;
      }

      try {
        const currentUser = await getCurrentUser();
        if (cancelled) return;

        setUser(currentUser);
        setAuthState(AUTH_USER);
        await loadResume();
      } catch {
        // Token was rejected (expired or invalid) — the interceptor has
        // already cleared it, so just fall back to the login screen.
        if (cancelled) return;
        clearToken();
        setAuthState(AUTH_GUEST);
      }
    }

    restoreSession();

    return () => {
      cancelled = true;
    };
  }, [loadResume]);

  // If the backend rejects our token mid-session, drop back to login.
  useEffect(() => {
    function handleUnauthorized() {
      setUser(null);
      setResumeProfile(null);
      setAuthState(AUTH_GUEST);
    }

    window.addEventListener(UNAUTHORIZED_EVENT, handleUnauthorized);
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, handleUnauthorized);
  }, []);

  function handleAuthenticated(data) {
    setToken(data.access_token);
    setUser(data.user);
    setAuthState(AUTH_USER);
    // A fresh login starts a fresh conversation, but keeps the same account
    // — so the stored resume (and therefore the personalisation) carries over.
    resetSession();
    loadResume();
  }

  function handleLogout() {
    clearToken();
    resetSession();
    setUser(null);
    setResumeProfile(null);
    setSearchResults([]);
    setAuthState(AUTH_GUEST);
  }

  async function handleSearch(event) {
    event.preventDefault();
    const trimmed = searchQuery.trim();
    if (!trimmed) return;

    setIsSearching(true);
    setSearchError("");

    try {
      const data = await searchJobs(trimmed);
      setSearchResults(data.results);
    } catch (err) {
      setSearchError(err.response?.data?.detail || "Search failed. Try again.");
    } finally {
      setIsSearching(false);
    }
  }

  // --- Auth gate ---

  if (authState === AUTH_CHECKING) {
    return (
      <div className="auth">
        <div className="auth__card">
          <p className="auth__subtitle">Checking your session…</p>
        </div>
      </div>
    );
  }

  if (authState === AUTH_GUEST) {
    return <AuthForm onAuthenticated={handleAuthenticated} />;
  }

  // --- Main app ---

  const displayName = user?.full_name || user?.email || "you";

  return (
    <div className="app">
      <header className="app__header">
        <div className="app__header-row">
          <div>
            <h1 className="app__title">JobMatch</h1>
            <p className="app__subtitle">Live job search, matched against your actual resume.</p>
          </div>

          <div className="app__account">
            <span className="app__account-name">{displayName}</span>
            <button className="app__logout" onClick={handleLogout}>
              Log out
            </button>
          </div>
        </div>
      </header>

      <div className="app__layout">
        <aside className="app__sidebar">
          <ResumeUpload
            initialProfile={resumeProfile}
            onParsed={setResumeProfile}
            onDeleted={() => setResumeProfile(null)}
          />
        </aside>

        <main className="app__main">
          <nav className="app__tabs">
            <button
              className={`app__tab${activeTab === "chat" ? " app__tab--active" : ""}`}
              onClick={() => setActiveTab("chat")}
            >
              Chat
            </button>
            <button
              className={`app__tab${activeTab === "search" ? " app__tab--active" : ""}`}
              onClick={() => setActiveTab("search")}
            >
              Search jobs
            </button>
          </nav>

          {activeTab === "chat" && <ChatWindow hasResume={!!resumeProfile} />}

          {activeTab === "search" && (
            <div className="app__search-view">
              <form className="app__search-form" onSubmit={handleSearch}>
                <input
                  className="app__search-input"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="e.g. remote senior python backend developer"
                />
                <button className="app__search-button" type="submit" disabled={isSearching}>
                  {isSearching ? "Searching…" : "Search"}
                </button>
              </form>

              {searchError && <p className="app__search-error">{searchError}</p>}

              <div className="app__search-results">
                {searchResults.map((job) => (
                  <JobCard key={job.job_id ?? job.title} job={job} hasResume={!!resumeProfile} />
                ))}
              </div>
            </div>
          )}
        </main>
      </div>
    </div>
  );
}
