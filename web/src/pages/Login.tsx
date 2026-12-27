import { useState, type FormEvent } from "react";
import { Navigate, useLocation } from "react-router";
import { api, ApiError } from "../api";
import { useAuth } from "../auth";

export function Login() {
  const { loggedIn, logIn } = useAuth();
  const location = useLocation();
  const [isNew, setIsNew] = useState(location.state?.isNew === true);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  if (loggedIn) return <Navigate to={location.state?.from ?? "/problems"} replace />;

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      if (isNew) await api.register(email, password);
      await logIn(email, password);
    } catch (reason) {
      setError((reason as ApiError).message);
      setBusy(false);
    }
  }

  return (
    <main className="page narrow">
      <div className="panel form-panel">
        <h1>{isNew ? "Create your account" : "Welcome back"}</h1>
        <form onSubmit={submit} className="stack">
          <label>
            Email
            <input
              type="email"
              autoComplete="email"
              required
              maxLength={254}
              value={email}
              onChange={(event) => setEmail(event.target.value)}
            />
          </label>
          <label>
            Password
            <input
              type="password"
              autoComplete={isNew ? "new-password" : "current-password"}
              required
              minLength={8}
              maxLength={128}
              value={password}
              onChange={(event) => setPassword(event.target.value)}
            />
            {isNew && <small>At least 8 characters.</small>}
          </label>
          {error && (
            <p role="alert" className="error">
              {error}
            </p>
          )}
          <button className="primary" disabled={busy}>
            {isNew ? "Create account" : "Log in"}
          </button>
        </form>
        <p>
          {isNew ? "Already have an account? " : "New here? "}
          <button
            className="link"
            onClick={() => {
              setIsNew(!isNew);
              setError("");
            }}
          >
            {isNew ? "Log in" : "Create an account"}
          </button>
        </p>
      </div>
    </main>
  );
}
