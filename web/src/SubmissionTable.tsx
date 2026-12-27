import { Link } from "react-router";
import type { SubmissionSummary } from "./api";
import { useLanguages } from "./languages";
import { VerdictBadge } from "./verdict";

const shortDate = (date: string) =>
  new Date(date).toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });

type Props = { items: SubmissionSummary[]; showProblem?: boolean };

export function SubmissionTable({ items, showProblem = false }: Props) {
  const languages = useLanguages();
  return (
    <div className="table-scroll">
      <table>
        <thead>
          <tr>
            <th>Result</th>
            {showProblem && <th>Problem</th>}
            <th>Language</th>
            <th>Runtime</th>
            <th>Submitted</th>
          </tr>
        </thead>
        <tbody>
          {items.map((item) => (
            <tr key={item.id}>
              <td>
                <Link className="plain" to={`/submissions/${item.id}`}>
                  <VerdictBadge status={item.status} verdict={item.verdict} />
                </Link>
              </td>
              {showProblem && (
                <td>
                  <Link to={`/problems/${item.problem_slug}`}>{item.problem_title}</Link>
                </td>
              )}
              <td>{languages?.find(({ id }) => id === item.language)?.name ?? item.language}</td>
              <td>{item.runtime_ms === null ? "–" : `${item.runtime_ms} ms`}</td>
              <td className="muted">
                <time dateTime={item.created_at} title={new Date(item.created_at).toString()}>
                  {shortDate(item.created_at)}
                </time>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
