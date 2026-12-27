import { Component, lazy, Suspense, useState, type ReactNode } from "react";
import { Link } from "react-router";
import { api, type ProblemSummary } from "../api";
import { useAuth } from "../auth";
import { ProblemTable } from "../ProblemTable";
import { useTheme } from "../theme";
import { useLoad } from "../useLoad";
import { VerdictBadge, verdictHelp } from "../verdict";

// Loaded after the text, so the page is readable straight away.
const Scene = lazy(async () => {
  await document.fonts.load('700 84px "Martian Mono Variable"').catch(() => {});
  return import("./Scene");
});

const canUseWebGL = () => {
  try {
    return document.createElement("canvas").getContext("webgl2") !== null;
  } catch {
    return false;
  }
};

/** If the 3D scene fails, the page still works without it. */
class HideOnError extends Component<{ children: ReactNode }> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  render() {
    return this.state.failed ? null : this.props.children;
  }
}

const VERDICTS = ["Accepted", "Wrong Answer", "Time Limit Exceeded", "Runtime Error"];

/** A taste of every level rather than only the easiest problems. */
const featured = (problems: ProblemSummary[]) => [
  ...problems.filter(({ difficulty }) => difficulty === "easy").slice(0, 2),
  ...problems.filter(({ difficulty }) => difficulty === "medium").slice(0, 1),
  ...problems.filter(({ difficulty }) => difficulty === "hard").slice(0, 1),
];

export function Landing() {
  const { loggedIn } = useAuth();
  const { theme } = useTheme();
  const { data: problems } = useLoad(api.problems, `problems-${loggedIn}`);
  const [webgl] = useState(canUseWebGL);
  const [still] = useState(() => matchMedia("(prefers-reduced-motion: reduce)").matches);
  const [playing, setPlaying] = useState(true);

  const actions = (
    <div className="actions">
      <Link className="button primary" to="/problems">
        Start solving
      </Link>
      {!loggedIn && (
        <Link className="button" to="/login" state={{ isNew: true }}>
          Create an account
        </Link>
      )}
    </div>
  );

  return (
    <main className="landing">
      <div className="scene" aria-hidden="true">
        {webgl && (
          <HideOnError>
            <Suspense fallback={null}>
              <Scene playing={playing} still={still} theme={theme} />
            </Suspense>
          </HideOnError>
        )}
      </div>

      <section className="hero">
        <div className="copy">
          <h1>Get better at coding, one problem at a time.</h1>
          <p>
            Pick a challenge, write your solution in the browser and find out straight away if it
            works.
          </p>
          {actions}
        </div>
      </section>

      <section>
        <div className="copy">
          <h2>Find your next challenge</h2>
          <p>Warm up with an easy one, then work your way up. We keep track of what you solve.</p>
          {problems && problems.length > 0 && (
            <div className="panel">
              <ProblemTable problems={featured(problems)} />
              <Link className="panel-link" to="/problems">
                See all problems
              </Link>
            </div>
          )}
        </div>
      </section>

      <section>
        <div className="copy">
          <h2>Just open it and code</h2>
          <p>
            Python or C++, in a proper code editor with nothing to install. Your draft is saved as you type, so you
            can leave and come back to it.
          </p>
          <div className="panel sample-code">
            <div className="panel-bar">
              <span className="panel-name">Reverse a String</span>
              <span className="language">Python 3</span>
            </div>
            <pre>
              <i>text</i> = <b>input</b>(){"\n"}
              <b>print</b>(text[::<u>-1</u>])
            </pre>
          </div>
        </div>
      </section>

      <section>
        <div className="copy">
          <h2>Know what to fix</h2>
          <p>Every submission gets a clear answer. If a test fails, you'll see which one.</p>
          <ul className="panel verdicts">
            {VERDICTS.map((verdict) => (
              <li key={verdict}>
                <VerdictBadge status="done" verdict={verdict} />
                <span className="muted">{verdictHelp(verdict)}</span>
              </li>
            ))}
          </ul>
        </div>
      </section>

      <section className="closing">
        <div className="copy">
          <h2>{loggedIn ? "Ready for the next one?" : "Ready for your first one?"}</h2>
          {actions}
        </div>
      </section>

      {webgl && !still && (
        <button className="pause" onClick={() => setPlaying(!playing)}>
          {playing ? "Pause animation" : "Play animation"}
        </button>
      )}
    </main>
  );
}
