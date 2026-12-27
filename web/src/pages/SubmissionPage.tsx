import { Link, useNavigate, useParams } from "react-router";
import { api } from "../api";
import { saveDraft } from "../drafts";
import { useLanguages } from "../languages";
import { LazyEditor } from "../LazyEditor";
import { useLoad } from "../useLoad";
import { Score, VerdictBadge, verdictHelp } from "../verdict";

export function SubmissionPage() {
  const { id = "" } = useParams();
  const navigate = useNavigate();
  const languages = useLanguages();
  const { data: submission, error } = useLoad((signal) => api.submission(Number(id), signal), id);

  if (error)
    return (
      <main className="page">
        <p role="alert" className="error">
          {error.message}
        </p>
      </main>
    );
  if (!submission) return <main className="page">Loading submission…</main>;

  const language = languages?.find((item) => item.id === submission.language);
  function openInEditor() {
    saveDraft(submission!.problem_slug, submission!.language, submission!.source_code);
    navigate(`/problems/${submission!.problem_slug}`);
  }

  return (
    <main className="page">
      <div className="page-title">
        <h1>
          <Link to={`/problems/${submission.problem_slug}`}>{submission.problem_title}</Link>
        </h1>
        <button onClick={openInEditor}>Open in editor</button>
      </div>
      <div className="submission-result">
        <VerdictBadge status={submission.status} verdict={submission.verdict} />
        <Score of={submission} />
        <span className="muted">
          {submission.failed_test && `Stopped at test ${submission.failed_test}. `}
          {submission.verdict && verdictHelp(submission.verdict)}
        </span>
      </div>
      {submission.compile_error && (
        <pre className="compile-error panel">{submission.compile_error}</pre>
      )}
      <div className="panel submitted-code">
        <div className="panel-bar">
          <span className="panel-name">{language?.name ?? submission.language}</span>
          <span className="language">
            {submission.runtime_ms ? `${submission.runtime_ms} ms, ` : ""}
            {new Date(submission.created_at).toLocaleString(undefined, {
              dateStyle: "medium",
              timeStyle: "short",
            })}
          </span>
        </div>
        <LazyEditor value={submission.source_code} language={language?.editor ?? ""} readOnly />
      </div>
    </main>
  );
}
