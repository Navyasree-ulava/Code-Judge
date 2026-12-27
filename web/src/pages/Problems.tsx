import { Link } from "react-router";
import { api } from "../api";
import { useLoad } from "../useLoad";

export function Problems() {
  const { data: problems, error } = useLoad(api.problems, "problems");
  return (
    <main className="page">
      <h1>Problems</h1>
      {error && (
        <p role="alert" className="error">
          {error.message}
        </p>
      )}
      {!problems && !error && <p>Loading problems…</p>}
      {problems?.length === 0 && <p>No problems yet. Add them with the seed script.</p>}
      <ul className="rows">
        {problems?.map((problem) => (
          <li key={problem.slug}>
            <Link to={`/problems/${problem.slug}`}>{problem.title}</Link>
            <span className="muted capital">{problem.difficulty}</span>
          </li>
        ))}
      </ul>
    </main>
  );
}
