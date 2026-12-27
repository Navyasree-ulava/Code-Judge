import { useState } from "react";
import type { Problem, SampleResult } from "./api";
import { verdictHelp } from "./verdict";

type Props = { samples: Problem["samples"]; results: SampleResult[] };

/** What the code printed for each example, next to what it should have printed. */
export function SampleResults({ samples, results }: Props) {
  // Start at the first example that went wrong, since that is what needs a look.
  const [open, setOpen] = useState(() =>
    Math.max(
      0,
      results.findIndex(({ verdict }) => verdict !== "Accepted"),
    ),
  );
  const result = results[open];
  const right = result.verdict === "Accepted";
  return (
    <div className="sample-results" role="group" aria-label="Example results">
      <div className="cases">
        {results.map(({ verdict }, index) => (
          <button
            key={index}
            aria-pressed={index === open}
            className={verdict === "Accepted" ? "good" : "bad"}
            onClick={() => setOpen(index)}
          >
            <span aria-hidden="true">{verdict === "Accepted" ? "✓" : "✕"}</span> Example {index + 1}
            <span className="visually-hidden">{verdict === "Accepted" ? "passed" : "failed"}</span>
          </button>
        ))}
        <span className="muted">
          {right ? `${result.runtime_ms} ms` : `${result.verdict}. ${verdictHelp(result.verdict)}`}
        </span>
      </div>
      <dl>
        <Block name="Input" text={samples[open]?.input ?? ""} />
        <Block name="Your output" text={result.output} />
        <Block name="Expected output" text={samples[open]?.expected_output ?? ""} />
        {result.error && <Block name="Error messages" text={result.error} />}
      </dl>
    </div>
  );
}

function Block({ name, text }: { name: string; text: string }) {
  return (
    <div>
      <dt>{name}</dt>
      <dd>
        <pre>{text.trimEnd() || "(nothing)"}</pre>
      </dd>
    </div>
  );
}
