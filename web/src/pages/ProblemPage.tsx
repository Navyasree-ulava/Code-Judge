import { useEffect, useState } from "react";
import Markdown from "react-markdown";
import { useNavigate, useParams } from "react-router";
import { api, ApiError, type Problem, type Submission } from "../api";
import { useAuth } from "../auth";
import { readDraft, readLanguage, saveDraft, saveLanguage } from "../drafts";
import { useLanguages } from "../languages";
import { LazyEditor } from "../LazyEditor";
import { Difficulty } from "../ProblemTable";
import { SubmissionTable } from "../SubmissionTable";
import { useLoad } from "../useLoad";
import { SampleResults } from "../SampleResults";
import { Score, VerdictBadge, verdictHelp } from "../verdict";

const POLL_MS = 700;

export function ProblemPage() {
  const { slug = "" } = useParams();
  return <ProblemView key={slug} slug={slug} />; // a fresh page for each problem
}

function ProblemView({ slug }: { slug: string }) {
  const { loggedIn, logOut } = useAuth();
  const navigate = useNavigate();
  const { data: problem, error: loadError } = useLoad((signal) => api.problem(slug, signal), slug);

  const languages = useLanguages();
  const [chosen, setChosen] = useState(readLanguage);
  const language = languages?.find(({ id }) => id === chosen) ?? languages?.[0];
  // Code typed on this page, per language. Until then, the saved draft or the starter.
  const [typed, setTyped] = useState<Record<string, string>>({});
  const code = language
    ? (typed[language.id] ?? readDraft(slug, language.id) ?? language.starter)
    : "";
  const [submissionId, setSubmissionId] = useState<number | null>(null);
  const [submission, setSubmission] = useState<Submission | null>(null);
  const [samplesOnly, setSamplesOnly] = useState(false); // what the last click asked for
  const [error, setError] = useState("");
  const [tab, setTab] = useState<"description" | "submissions">("description");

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

  async function send(onlySamples: boolean) {
    if (!language) return;
    if (!loggedIn) return navigate("/login", { state: { from: `/problems/${slug}` } });
    setError("");
    setSamplesOnly(onlySamples);
    setSubmission(null);
    setSubmissionId(null);
    try {
      setSubmissionId((await api.submit(slug, language.id, code, onlySamples)).id);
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

  const verdict = submission?.verdict ?? null;
  return (
    <main className="workbench">
      <section className="panel" aria-label="Problem">
        <div className="panel-bar">
          <button aria-pressed={tab === "description"} onClick={() => setTab("description")}>
            Description
          </button>
          <button aria-pressed={tab === "submissions"} onClick={() => setTab("submissions")}>
            Submissions
          </button>
        </div>
        {tab === "description" ? (
          <Description problem={problem} />
        ) : loggedIn ? (
          // A new key after each verdict, so the list is loaded again.
          <MySubmissions key={`${submissionId}-${verdict}`} slug={slug} />
        ) : (
          <p className="panel-body muted">Log in to see your submissions.</p>
        )}
      </section>

      <section className="panel" aria-label="Your solution">
        <div className="panel-bar">
          <span className="panel-name">Code</span>
          <select
            aria-label="Language"
            value={language?.id ?? ""}
            onChange={(event) => {
              setChosen(event.target.value);
              saveLanguage(event.target.value);
            }}
          >
            {languages?.map(({ id, name }) => (
              <option key={id} value={id}>
                {name}
              </option>
            ))}
          </select>
        </div>
        {language ? (
          <LazyEditor
            key={language.id} // so that undo never brings back the other language's code
            value={code}
            language={language.editor}
            onChange={(value) => {
              setTyped((all) => ({ ...all, [language.id]: value }));
              saveDraft(slug, language.id, value);
            }}
          />
        ) : (
          <div className="editor panel-body muted">Loading editor…</div>
        )}
        {submission?.compile_error && (
          <pre className="compile-error">{submission.compile_error}</pre>
        )}
        {submission?.sample_results && submission.sample_results.length > 0 && (
          <SampleResults
            key={submission.id}
            samples={problem.samples}
            results={submission.sample_results}
          />
        )}
        <div className="submit-bar">
          <div role="status" className="result">
            {submissionId !== null && (
              <VerdictBadge status={submission?.status ?? "queued"} verdict={verdict} />
            )}
            {submission && <Score of={submission} what={samplesOnly ? "examples" : "tests"} />}
            {verdict && (
              <span className="muted">
                {!samplesOnly &&
                  submission?.failed_test &&
                  `Stopped at test ${submission.failed_test}. `}
                {samplesOnly && verdict === "Accepted"
                  ? "Now submit to run the hidden tests too."
                  : verdictHelp(verdict)}
                {!samplesOnly && verdict === "Accepted" && ` Runtime ${submission?.runtime_ms} ms.`}
              </span>
            )}
            {error && <span className="error">{error}</span>}
          </div>
          <div className="submit-buttons">
            {loggedIn && (
              <button onClick={() => send(true)} disabled={judging || !language}>
                {judging && samplesOnly ? "Running…" : "Compile & Run"}
              </button>
            )}
            <button className="submit" onClick={() => send(false)} disabled={judging || !language}>
              {!loggedIn
                ? "Log in to run or submit"
                : judging && !samplesOnly
                  ? "Judging…"
                  : "Submit"}
            </button>
          </div>
        </div>
      </section>
    </main>
  );
}

function Description({ problem }: { problem: Problem }) {
  return (
    <div className="panel-body statement">
      <h1>{problem.title}</h1>
      <div className="facts">
        <Difficulty level={problem.difficulty} />
        <span>{problem.points} points</span>
        <span>{problem.time_limit_ms / 1000} seconds</span>
        <span>{problem.memory_limit_mb} MB</span>
      </div>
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
    </div>
  );
}

function MySubmissions({ slug }: { slug: string }) {
  const { data: items, error } = useLoad((signal) => api.problemSubmissions(slug, signal), slug);
  if (error) return <p className="panel-body error">{error.message}</p>;
  if (!items) return <p className="panel-body muted">Loading submissions…</p>;
  if (items.length === 0)
    return <p className="panel-body muted">You haven't submitted this one yet.</p>;
  return <SubmissionTable items={items} />;
}
