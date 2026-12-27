import { Link } from "react-router";
import type { ProblemSummary } from "./api";

const PROGRESS = { solved: "Solved", attempted: "Attempted" };

export function Difficulty({ level }: { level: string }) {
  return <span className={`difficulty ${level}`}>{level}</span>;
}

/** The list of problems, used on the problems page and the landing page. */
export function ProblemTable({ problems }: { problems: ProblemSummary[] }) {
  return (
    <ul className="problem-rows">
      {problems.map((problem) => (
        <li key={problem.slug}>
          <span className={`progress ${problem.progress ?? ""}`}>
            {problem.progress && (
              <span className="visually-hidden">{PROGRESS[problem.progress]}</span>
            )}
          </span>
          <Link to={`/problems/${problem.slug}`}>{problem.title}</Link>
          <span className="acceptance" title={`${problem.submissions} submissions`}>
            {problem.accepted_percent === null ? "–" : `${problem.accepted_percent}%`}
            <span className="visually-hidden"> accepted</span>
          </span>
          <Difficulty level={problem.difficulty} />
        </li>
      ))}
    </ul>
  );
}
