import { useState } from "react";
import { Link } from "react-router";
import { api, ApiError } from "../api";
import { useLoad } from "../useLoad";
import { VerdictBadge } from "../verdict";

const PAGE_SIZE = 50; // the same as the API's

export function History() {
  const { data: items, setData, error } = useLoad((signal) => api.submissions(undefined, signal), "");
  const [hasMore, setHasMore] = useState(true);
  const [moreError, setMoreError] = useState("");

  async function loadMore() {
    setMoreError("");
    try {
      const older = await api.submissions(items!.at(-1)!.id);
      setData([...items!, ...older]);
      setHasMore(older.length === PAGE_SIZE);
    } catch (reason) {
      setMoreError((reason as ApiError).message);
    }
  }

  const problem = error?.message || moreError;
  return (
    <main className="page">
      <h1>Your submissions</h1>
      {problem && (
        <p role="alert" className="error">
          {problem}
        </p>
      )}
      {!items && !error && <p>Loading submissions…</p>}
      {items?.length === 0 && (
        <p>
          Nothing here yet. <Link to="/problems">Pick a problem</Link> and submit a solution.
        </p>
      )}
      {items && items.length > 0 && (
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>Verdict</th>
                <th>Problem</th>
                <th>Slowest test</th>
                <th>Submitted</th>
              </tr>
            </thead>
            <tbody>
              {items.map((item) => (
                <tr key={item.id}>
                  <td>
                    <VerdictBadge status={item.status} verdict={item.verdict} />
                  </td>
                  <td>
                    <Link to={`/problems/${item.problem_slug}`}>{item.problem_slug}</Link>
                  </td>
                  <td>{item.runtime_ms === null ? "–" : `${item.runtime_ms} ms`}</td>
                  <td>{new Date(item.created_at).toLocaleString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {items && items.length >= PAGE_SIZE && hasMore && (
        <button onClick={loadMore}>Show older submissions</button>
      )}
    </main>
  );
}
