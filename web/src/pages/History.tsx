import { useState } from "react";
import { Link } from "react-router";
import { api, ApiError } from "../api";
import { SubmissionTable } from "../SubmissionTable";
import { useLoad } from "../useLoad";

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
      <h1>Submissions</h1>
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
        <div className="panel">
          <SubmissionTable items={items} showProblem />
        </div>
      )}
      {items && items.length >= PAGE_SIZE && hasMore && (
        <button onClick={loadMore}>Show older submissions</button>
      )}
    </main>
  );
}
