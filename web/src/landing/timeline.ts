// Pure timing maths for the 3D scene: given a time, where is every tile and
// what is happening in the glass box? No drawing happens here.

export const COLORS = {
  waiting: "#2f4bff",
  good: "#0fa958",
  bad: "#e5344a",
  limit: "#f59a0b",
};

export type Kind = "accepted" | "wrong" | "bomb" | "timeout";
export const KIND_COLOR: Record<Kind, string> = {
  accepted: COLORS.good,
  wrong: COLORS.bad,
  bomb: COLORS.bad,
  timeout: COLORS.limit,
};
export const KIND_MARK: Record<Kind, string> = {
  accepted: "✓",
  wrong: "✕",
  bomb: "✕",
  timeout: "!",
};

export const GLYPHS = ["{ }", "def", "( )", "for", "[ ]", "if", "+=", "::", "λ", "!=", "try", "*"];

const PATTERN: Kind[] = ["accepted", "bomb", "accepted", "timeout", "accepted", "wrong"];
export const TILE_COUNT = 14;
export const PERIOD = 5.6; // seconds for one tile to be judged

const mod = (value: number, by: number) => ((value % by) + by) % by;
export const clamp01 = (value: number) => Math.min(1, Math.max(0, value));
/** 0 before `from`, 1 after `to`, and a smooth curve between. */
export const ramp = (value: number, from: number, to: number) => {
  const t = clamp01((value - from) / (to - from));
  return t * t * t * (t * (t * 6 - 15) + 10);
};

export const kindOf = (tile: number) => PATTERN[mod(tile, PATTERN.length)];

/** One judging round, with `phase` going from 0 to 1. */
export function roundAt(time: number) {
  const round = Math.floor(time / PERIOD);
  const phase = time / PERIOD - round;
  return {
    round,
    phase,
    kind: kindOf(round),
    move: ramp(phase, 0.07, 0.25), // the whole line steps forward
    lift: ramp(phase, 0, 0.09) - ramp(phase, 0.23, 0.34), // the glass opens
    test: clamp01((phase - 0.34) / 0.5), // the program runs
    result: ramp(phase, 0.83, 0.88), // the verdict appears
  };
}

/** Distance from the glass box in steps. Negative is waiting, positive is judged. */
export function tileAt(slot: number, round: number, move: number) {
  // Each mesh is reused: when a tile leaves on the right, it rejoins on the left.
  const first = round - TILE_COUNT / 2;
  const tile = first + mod(slot - first, TILE_COUNT);
  return { tile, step: round - tile - 1 + move };
}

const NEAR = 3.2; // room for the glass box
const GAP = 1.42;
export function stepToX(step: number) {
  const distance = Math.abs(step);
  return Math.sign(step) * (distance <= 1 ? distance * NEAR : NEAR + (distance - 1) * GAP);
}

/** Bounce a moving point back and forth between two walls. */
export function bounce(value: number, wall: number) {
  const span = wall * 4;
  const t = mod(value + wall, span);
  return t < wall * 2 ? t - wall : wall * 3 - t;
}
