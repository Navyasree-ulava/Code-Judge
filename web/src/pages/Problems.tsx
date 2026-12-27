import { useEffect, useState } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import { preloadEditor } from "../LazyEditor";
import { ProblemTable } from "../ProblemTable";
import { useLoad } from "../useLoad";

const LEVELS = ["all", "easy", "medium", "hard"];

export function Problems() {
  const { loggedIn } = useAuth();
  // Loaded again after logging in or out, because the progress marks change.
  const { data: problems, error } = useLoad(api.problems, `problems-${loggedIn}`);
  useEffect(preloadEditor, []);
  const [search, setSearch] = useState("");
  const [level, setLevel] = useState("all");

  const shown = problems?.filter(
    (problem) =>
      (level === "all" || problem.difficulty === level) &&
      problem.title.toLowerCase().includes(search.trim().toLowerCase()),
  );
  const solved = problems?.filter((problem) => problem.progress === "solved").length ?? 0;

  return (
    <main className="page">
      <div className="page-title">
        <h1>Problems</h1>
        {loggedIn && problems && problems.length > 0 && (
          <div className="solved-count">
            <span>
              <strong>{solved}</strong> of {problems.length} solved
            </span>
            <progress value={solved} max={problems.length} aria-label="Problems solved" />
          </div>
        )}
      </div>

      <div className="toolbar">
        <input
          type="search"
          placeholder="Search problems"
          aria-label="Search problems"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
        />
        <div className="segments" role="group" aria-label="Difficulty">
          {LEVELS.map((name) => (
            <button key={name} aria-pressed={level === name} onClick={() => setLevel(name)}>
              {name}
            </button>
          ))}
        </div>
      </div>

      {error && (
        <p role="alert" className="error">
          {error.message}
        </p>
      )}
      {!problems && !error && <p className="muted">Loading problems…</p>}
      {problems?.length === 0 && <p>No problems yet. Add them with the seed script.</p>}
      {shown && shown.length > 0 && (
        <div className="panel">
          <div className="problem-head" aria-hidden="true">
            <span>Title</span>
            <span>Accepted</span>
            <span>Difficulty</span>
          </div>
          <ProblemTable problems={shown} />
        </div>
      )}
      {problems && problems.length > 0 && shown?.length === 0 && (
        <p className="muted">No problems match. Try another word or difficulty.</p>
      )}
    </main>
  );
}
