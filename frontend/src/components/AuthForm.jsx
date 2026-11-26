// Auth screen — handles both signup and login. Shown by App.jsx whenever
// there's no valid session, so the user can't reach the app without an
// account (the app needs a user to store a resume against).
//
// The form switches between "create account" and "log in" modes; the only
// differences are the fields shown and which endpoint we call.

import { useState } from "react";
import { login, signup } from "../api/client";

const MODE_LOGIN = "login";
const MODE_SIGNUP = "signup";

export default function AuthForm({ onAuthenticated }) {
  const [mode, setMode] = useState(MODE_LOGIN);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [error, setError] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);

  const isSignup = mode === MODE_SIGNUP;

  function switchMode(nextMode) {
    setMode(nextMode);
    setError("");
  }

  async function handleSubmit(event) {
    event.preventDefault();
    if (isSubmitting) return;

    setError("");

    // Catch the obvious mistakes before making a round trip.
    if (!email.trim()) {
      setError("Enter your email address.");
      return;
    }
    if (!password) {
      setError("Enter your password.");
      return;
    }
    if (isSignup && password.length < 8) {
      setError("Passwords need to be at least 8 characters.");
      return;
    }

    setIsSubmitting(true);

    try {
      const data = isSignup
        ? await signup({ email: email.trim(), password, fullName: fullName.trim() })
        : await login({ email: email.trim(), password });

      onAuthenticated(data);
    } catch (err) {
      setError(
        err.response?.data?.detail ||
          (isSignup ? "Couldn't create your account. Try again." : "Couldn't log you in. Try again.")
      );
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <div className="auth">
      <div className="auth__card">
        <h1 className="auth__title">JobMatch</h1>
        <p className="auth__subtitle">
          {isSignup
            ? "Create an account so your resume and chat stay with you."
            : "Welcome back. Log in to pick up where you left off."}
        </p>

        <div className="auth__tabs" role="tablist">
          <button
            type="button"
            role="tab"
            aria-selected={isSignup}
            className={`auth__tab${isSignup ? " auth__tab--active" : ""}`}
            onClick={() => switchMode(MODE_SIGNUP)}
          >
            Sign up
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={!isSignup}
            className={`auth__tab${!isSignup ? " auth__tab--active" : ""}`}
            onClick={() => switchMode(MODE_LOGIN)}
          >
            Log in
          </button>
        </div>

        <form className="auth__form" onSubmit={handleSubmit}>
          {isSignup && (
            <div className="auth__field">
              <label className="auth__label" htmlFor="auth-name">
                Name <span className="auth__optional">(optional)</span>
              </label>
              <input
                id="auth-name"
                className="auth__input"
                type="text"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                placeholder="Jane Doe"
                autoComplete="name"
              />
            </div>
          )}

          <div className="auth__field">
            <label className="auth__label" htmlFor="auth-email">
              Email
            </label>
            <input
              id="auth-email"
              className="auth__input"
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@example.com"
              autoComplete="email"
              required
            />
          </div>

          <div className="auth__field">
            <label className="auth__label" htmlFor="auth-password">
              Password
            </label>
            <input
              id="auth-password"
              className="auth__input"
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder={isSignup ? "At least 8 characters" : "••••••••"}
              autoComplete={isSignup ? "new-password" : "current-password"}
              required
            />
          </div>

          {error && <p className="auth__error">{error}</p>}

          <button className="auth__submit" type="submit" disabled={isSubmitting}>
            {isSubmitting ? "Working…" : isSignup ? "Create account" : "Log in"}
          </button>
        </form>

        <p className="auth__footnote">
          {isSignup ? "Already have an account? " : "New here? "}
          <button
            type="button"
            className="auth__link"
            onClick={() => switchMode(isSignup ? MODE_LOGIN : MODE_SIGNUP)}
          >
            {isSignup ? "Log in instead" : "Create an account"}
          </button>
        </p>
      </div>
    </div>
  );
}
