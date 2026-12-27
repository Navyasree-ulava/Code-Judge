const SHORT_HELP: Record<string, string> = {
  Accepted: "Your output matched on every test.",
  "Wrong Answer": "Your output differed from the expected output.",
  "Time Limit Exceeded": "Your program ran too long. Look for an endless loop or slow step.",
  "Memory Limit Exceeded": "Your program used too much memory.",
  "Output Limit Exceeded": "Your program printed too much.",
  "Compilation Error": "Your code did not compile. The compiler says why.",
  "Runtime Error": "Your program crashed before finishing.",
  "System Error": "This one is our fault, not yours. Please submit again.",
};

export const verdictHelp = (verdict: string) => SHORT_HELP[verdict] ?? "";

function tone(status: string, verdict: string | null) {
  if (status !== "done") return "waiting";
  if (verdict === "Accepted") return "good";
  if (verdict?.includes("Limit")) return "limit";
  return verdict === "System Error" ? "neutral" : "bad";
}

const MARKS = { waiting: "", good: "✓", limit: "!", bad: "✕", neutral: "?" };

/** A small tile and the verdict's name, both in the verdict's colour. */
export function VerdictBadge({ status, verdict }: { status: string; verdict: string | null }) {
  const kind = tone(status, verdict);
  const label = status === "done" ? verdict : status === "running" ? "Running" : "Queued";
  return (
    <span className={`verdict ${kind}`}>
      <span className="tile" aria-hidden="true">
        {MARKS[kind]}
      </span>
      {label}
    </span>
  );
}
