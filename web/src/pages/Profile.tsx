import { useEffect, useState } from "react";
import { Link } from "react-router";
import { api, type ActiveDay } from "../api";
import { useAuth } from "../auth";
import { SubmissionTable } from "../SubmissionTable";
import { useLoad } from "../useLoad";

export function Profile() {
  const { logOut } = useAuth();
  const { data: profile, error } = useLoad(api.profile, "profile");
  const { data: recent } = useLoad((signal) => api.submissions(undefined, signal), "recent");

  if (error)
    return (
      <main className="page">
        <p role="alert" className="error">
          {error.message}
        </p>
      </main>
    );
  if (!profile) return <main className="page">Loading profile…</main>;

  const solved = profile.levels.reduce((sum, level) => sum + level.solved, 0);
  const total = profile.levels.reduce((sum, level) => sum + level.total, 0);
  const accepted = profile.submissions
    ? `${Math.round((100 * profile.accepted) / profile.submissions)}%`
    : "–";

  return (
    <main className="page">
      <div className="page-title">
        <h1>{profile.email}</h1>
        <button onClick={logOut}>Log out</button>
      </div>

      <div className="profile-top">
        <section className="panel panel-body" aria-label="Problems solved">
          <p className="big-number">
            <strong>{solved}</strong> of {total} solved
          </p>
          {profile.levels.map(({ level, solved, total }) => (
            <div key={level} className="level">
              <span className={`difficulty ${level}`}>{level}</span>
              <progress className={level} value={solved} max={total || 1} aria-label={level} />
              <span className="muted">
                {solved} / {total}
              </span>
            </div>
          ))}
        </section>
        <dl className="panel facts-grid">
          <Fact name="Points" value={profile.points} />
          <Fact name="Day streak" value={profile.streak} />
          <Fact name="Submissions" value={profile.submissions} />
          <Fact name="Accepted" value={accepted} />
        </dl>
      </div>

      <Activity days={profile.active_days} today={profile.today} />

      <h2 className="section-title">Recent submissions</h2>
      {recent?.length === 0 && (
        <p className="muted">
          Nothing here yet. <Link to="/problems">Pick a problem</Link> to get started.
        </p>
      )}
      {recent && recent.length > 0 && (
        <div className="panel">
          <SubmissionTable items={recent.slice(0, 5)} showProblem />
          <Link className="panel-link" to="/submissions">
            See all submissions
          </Link>
        </div>
      )}
    </main>
  );
}

function Fact({ name, value }: { name: string; value: string | number }) {
  return (
    <div>
      <dt>{name}</dt>
      <dd>{value}</dd>
    </div>
  );
}

const DAY = 24 * 60 * 60 * 1000;
const WEEKS = 53;
const UTC = { timeZone: "UTC" } as const; // the dates have no time, so never shift them
const isoDate = (time: number) => new Date(time).toISOString().slice(0, 10);
const count = (n: number) => `${n} ${n === 1 ? "submission" : "submissions"}`;
const shade = (n: number) => (n === 0 ? 0 : n < 3 ? 1 : n < 6 ? 2 : n < 10 ? 3 : 4);

/** A year of days, one column per week. Darker or brighter means more submissions. */
function Activity({ days, today }: { days: ActiveDay[]; today: string }) {
  const [pointed, setPointed] = useState<{ day: string; x: number; y: number } | null>(null);
  const counts = new Map(days.map((day) => [day.day, day.submissions]));
  const last = Date.parse(today);
  const sunday = last - new Date(last).getUTCDay() * DAY;
  const start = sunday - (WEEKS - 1) * 7 * DAY;
  const cells = Array.from({ length: Math.round((last - start) / DAY) + 1 }, (_, index) =>
    isoDate(start + index * DAY),
  );
  // Write a month's name above the first week that starts in it.
  const months = Array.from({ length: WEEKS }, (_, week) => {
    const date = new Date(start + week * 7 * DAY);
    return date.getUTCDate() <= 7 ? date.toLocaleString(undefined, { ...UTC, month: "short" }) : "";
  });
  const shown = cells.filter((cell) => counts.has(cell));
  const sum = shown.reduce((total, cell) => total + counts.get(cell)!, 0);

  // The tip sits still on the screen, so it must go when the page moves.
  useEffect(() => {
    const hide = () => setPointed(null);
    window.addEventListener("scroll", hide, { passive: true });
    return () => window.removeEventListener("scroll", hide);
  }, []);

  return (
    <section className="panel activity" aria-label="Activity">
      <p>
        <strong>{count(sum)}</strong> in the last year, on {shown.length}{" "}
        {shown.length === 1 ? "day" : "days"}
      </p>
      <div className="calendar-scroll" onScroll={() => setPointed(null)}>
        <div className="calendar" aria-hidden="true" onPointerLeave={() => setPointed(null)}>
          {months.map((month, week) => (
            <span key={week} className="month" style={{ gridColumn: week + 1 }}>
              {month}
            </span>
          ))}
          {cells.map((cell, index) => (
            <span
              key={cell}
              className="day"
              data-shade={shade(counts.get(cell) ?? 0)}
              style={{ gridColumn: Math.floor(index / 7) + 1, gridRow: (index % 7) + 2 }}
              onPointerEnter={(event) => {
                const box = event.currentTarget.getBoundingClientRect();
                setPointed({ day: cell, x: box.left + box.width / 2, y: box.top });
              }}
            />
          ))}
        </div>
      </div>
      {pointed && (
        <div
          className="calendar-tip"
          // Stay on the screen when pointing at the first or last weeks.
          style={{
            left: Math.min(Math.max(pointed.x, 125), document.documentElement.clientWidth - 125),
            top: pointed.y,
          }}
        >
          <strong>{count(counts.get(pointed.day) ?? 0)}</strong> on{" "}
          {new Date(pointed.day).toLocaleDateString(undefined, { ...UTC, dateStyle: "medium" })}
        </div>
      )}
      <p className="calendar-key" aria-hidden="true">
        Less
        {[0, 1, 2, 3, 4].map((level) => (
          <span key={level} className="day" data-shade={level} />
        ))}
        More
      </p>
    </section>
  );
}
