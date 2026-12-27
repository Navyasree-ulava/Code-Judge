import { useEffect, useState } from "react";
import Markdown from "react-markdown";
import { useNavigate, useParams } from "react-router";
import { api, ApiError, type Submission } from "../api";
import { useAuth } from "../auth";
import { Editor } from "../Editor";
import { useLoad } from "../useLoad";
import { VerdictBadge, verdictHelp } from "../verdict";

const STARTER = "# Read the input with input() and print your answer.\n";
const POLL_MS = 700;

export default function ProblemPage() {
  const { slug = "" } = useParams();
  return <ProblemView key={slug} slug={slug} />; // a fresh page for each problem
}

function ProblemView({ slug }: { slug: string }) {
  const { loggedIn, logOut } = useAuth();
  const navigate = useNavigate();
  const { data: problem, error: loadError } = useLoad((signal) => api.problem(slug, signal), slug);

  const draftKey = `code-judge-draft-${slug}`;
  const [code, setCode] = useState(() => localStorage.getItem(draftKey) ?? STARTER);
  const [submissionId, setSubmissionId] = useState<number | null>(null);
  const [submission, setSubmission] = useState<Submission | null>(null);
  const [error, setError] = useState("");

  const judging = submissionId !== null && submission?.status !== "done";

  // Polling: ask the API again and again until the verdict is ready.
  useEffect(() => {
    if (submissionId === null) return;
    const controller = new AbortController();
    let timer: number;
    async function poll() {
      try {
        const latest = await api.submission(submissionId!, controller.signal);
        setSubmission(latest);
        setError("");
        if (latest.status === "done") return;
      } catch (reason) {
        if (controller.signal.aborted) return;
        const { status, message } = reason as ApiError;
        setError(message);
        if (status === 401) return logOut();
        if (status === 404) return setSubmissionId(null);
      }
      timer = window.setTimeout(poll, POLL_MS);
    }
    poll();
    return () => {
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [submissionId]);

  async function submit() {
    if (!loggedIn) return navigate("/login", { state: { from: `/problems/${slug}` } });
    setError("");
    setSubmission(null);
    setSubmissionId(null);
    try {
      setSubmissionId((await api.submit(slug, code)).id);
    } catch (reason) {
      if ((reason as ApiError).status === 401) logOut();
      setError((reason as ApiError).message);
    }
  }

  if (loadError)
    return (
      <main className="page">
        <p role="alert" className="error">
          {loadError.message}
        </p>
      </main>
    );
  if (!problem) return <main className="page">Loading problem…</main>;

  return (
    <main className="workbench">
      <section className="statement">
        <h1>{problem.title}</h1>
        <p className="muted">
          <span className="capital">{problem.difficulty}</span>, {problem.time_limit_ms / 1000}{" "}
          seconds, {problem.memory_limit_mb} MB
        </p>
        {/* The file starts with "# Title", which the heading above already shows. */}
        <Markdown>{problem.statement.replace(/^# .*\n/, "")}</Markdown>
        {problem.samples.map((sample, index) => (
          <div key={index} className="sample">
            <h2>Example {problem.samples.length > 1 && index + 1}</h2>
            <h3>Input</h3>
            <pre>{sample.input}</pre>
            <h3>Output</h3>
            <pre>{sample.expected_output}</pre>
          </div>
        ))}
      </section>

      <section className="coding" aria-label="Your solution">
        <Editor
          value={code}
          onChange={(value) => {
            setCode(value);
            localStorage.setItem(draftKey, value);
          }}
        />
        <div className="submit-bar">
          <div role="status" className="result">
            {submissionId !== null && (
              <VerdictBadge
                status={submission?.status ?? "queued"}
                verdict={submission?.verdict ?? null}
              />
            )}
            {submission?.verdict && (
              <span>
                {submission.failed_test && `Stopped at test ${submission.failed_test}. `}
                {verdictHelp(submission.verdict)}
                {submission.verdict === "Accepted" && ` Slowest test: ${submission.runtime_ms} ms.`}
              </span>
            )}
            {error && <span className="error">{error}</span>}
          </div>
          <button className="primary" onClick={submit} disabled={judging}>
            {loggedIn ? (judging ? "Judging…" : "Submit") : "Log in to submit"}
          </button>
        </div>
      </section>
    </main>
  );
}
