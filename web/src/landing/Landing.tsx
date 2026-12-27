import { Component, lazy, Suspense, useState, type ReactNode } from "react";
import { Link } from "react-router";
import { useAuth } from "../auth";
import { VerdictBadge } from "../verdict";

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

const VERDICTS = [
  "Accepted",
  "Wrong Answer",
  "Time Limit Exceeded",
  "Memory Limit Exceeded",
  "Runtime Error",
];

export function Landing() {
  const { loggedIn } = useAuth();
  const [webgl] = useState(canUseWebGL);
  const [still] = useState(() => matchMedia("(prefers-reduced-motion: reduce)").matches);
  const [playing, setPlaying] = useState(true);

  const start = loggedIn ? (
    <Link className="button primary" to="/problems">
      Solve a problem
    </Link>
  ) : (
    <Link className="button primary" to="/login" state={{ isNew: true }}>
      Create an account
    </Link>
  );

  return (
    <main className="landing">
      <div className="scene" aria-hidden="true">
        {webgl && (
          <HideOnError>
            <Suspense fallback={null}>
              <Scene playing={playing} still={still} />
            </Suspense>
          </HideOnError>
        )}
      </div>

      <section className="hero">
        <div className="copy">
          <h1>Your code, judged in a glass box.</h1>
          <p>
            Pick a problem, write Python in your browser and submit. It runs against hidden tests in
            a sealed sandbox, and you get a clear verdict.
          </p>
          <div className="actions">
            {start}
            <Link className="button" to="/problems">
              See the problems
            </Link>
          </div>
        </div>
      </section>

      <section>
        <div className="copy">
          <h2>First, it waits its turn</h2>
          <p>
            Your submission is saved, then joins a queue. Workers take the next one as soon as they
            are free. If a worker crashes, another picks up its work.
          </p>
        </div>
      </section>

      <section>
        <div className="copy">
          <h2>Then the glass comes down</h2>
          <p>
            Every test gets a fresh container that is thrown away afterwards. If your code blows up,
            it only blows up in there.
          </p>
          <dl className="limits">
            <div>
              <dt>Network</dt>
              <dd>none</dd>
            </div>
            <div>
              <dt>Processes</dt>
              <dd>64 at most</dd>
            </div>
            <div>
              <dt>Output</dt>
              <dd>1 MB</dd>
            </div>
            <div>
              <dt>Files</dt>
              <dd>read-only</dd>
            </div>
          </dl>
        </div>
      </section>

      <section>
        <div className="copy">
          <h2>You get a straight answer</h2>
          <p>Judging stops at the first test that fails and tells you which one it was.</p>
          <ul className="verdicts">
            {VERDICTS.map((verdict) => (
              <li key={verdict}>
                <VerdictBadge status="done" verdict={verdict} />
              </li>
            ))}
          </ul>
        </div>
      </section>

      <section className="closing">
        <div className="copy">
          <h2>Put something in the box</h2>
          <div className="actions">{start}</div>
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
