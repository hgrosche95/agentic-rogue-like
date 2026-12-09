// What a lost run still leaves behind, kept in this browser: the deepest each
// threat level was played to, and which threat levels are open.
//
// Story and the standard level 0 are open from the start; winning a run on a
// level from 0 up opens the one above it. A level a browser already played
// on (its last choice, any record) stays open, so nobody loses a level they
// had before unlocking existed.

import { MAX_DIFFICULTY, STORY_DIFFICULTY, storedDifficulty } from "./difficulty";

const RECORDS_KEY = "agentic-rogue-like:records";
const UNLOCKED_KEY = "agentic-rogue-like:unlocked-threat";
// a level opened by a win and not picked since: the picker marks it "new"
const FRESH_KEY = "agentic-rogue-like:fresh-threat";

// how far a run got: act and layer (0-based floor), or all the way
export interface Depth {
  act: number;
  floor: number;
  won: boolean;
}

// what the end screen shows for one finished run
export interface RunOutcome {
  previous: Depth | null;
  isRecord: boolean;
  // the threat level this run's win opened, if it opened one
  unlocked: number | null;
}

interface Store {
  best: Record<string, Depth>;
  // the run last recorded and what it came to: a screen shown twice for the
  // same run (a remount, StrictMode) reads that back instead of recording it again
  last?: { runId: string; level: number; outcome: RunOutcome };
}

function readStore(): Store {
  try {
    const parsed = JSON.parse(localStorage.getItem(RECORDS_KEY) ?? "null") as Store | null;
    return parsed && typeof parsed.best === "object" && parsed.best !== null ? parsed : { best: {} };
  } catch {
    return { best: {} };
  }
}

function write(key: string, value: string) {
  try {
    localStorage.setItem(key, value);
  } catch {
    // blocked storage: records and unlocks simply don't stick
  }
}

function deeper(a: Depth, b: Depth | null): boolean {
  if (b === null) return true;
  if (a.won !== b.won) return a.won;
  return a.act !== b.act ? a.act > b.act : a.floor > b.floor;
}

export function bestOn(level: number): Depth | null {
  return readStore().best[String(level)] ?? null;
}

// The highest threat level open in this browser.
export function unlockedThrough(): number {
  let stored = 0;
  try {
    const value = Number(localStorage.getItem(UNLOCKED_KEY));
    if (Number.isInteger(value)) stored = value;
  } catch {
    // blocked storage: only the levels below count
  }
  const played = Object.keys(readStore().best).map(Number).filter(Number.isInteger);
  return Math.min(MAX_DIFFICULTY, Math.max(0, stored, storedDifficulty(), ...played));
}

export function isUnlocked(level: number): boolean {
  return level <= unlockedThrough();
}

export function freshlyUnlocked(): number | null {
  try {
    const stored = localStorage.getItem(FRESH_KEY);
    return stored === null ? null : Number(stored);
  } catch {
    return null;
  }
}

// The player picked `level`: a "new" mark on it has done its job.
export function seenLevel(level: number) {
  if (freshlyUnlocked() !== level) return;
  try {
    localStorage.removeItem(FRESH_KEY);
  } catch {
    // nothing to clear then
  }
}

// Record a finished run on `level` - once per run id - and say what it came to.
export function recordRun(runId: string, level: number, depth: Depth): RunOutcome {
  const store = readStore();
  if (store.last?.runId === runId) return store.last.outcome;
  const key = String(level);
  const previous = store.best[key] ?? null;
  const isRecord = deeper(depth, previous);
  if (isRecord) store.best[key] = depth;
  let unlocked: number | null = null;
  const next = level + 1;
  if (depth.won && level !== STORY_DIFFICULTY && next <= MAX_DIFFICULTY && next > unlockedThrough()) {
    unlocked = next;
    write(UNLOCKED_KEY, String(next));
    write(FRESH_KEY, String(next));
  }
  const outcome = { previous, isRecord, unlocked };
  store.last = { runId, level, outcome };
  write(RECORDS_KEY, JSON.stringify(store));
  return outcome;
}

export function depthLabel(depth: Depth): string {
  return depth.won ? "cleared" : `act ${depth.act}, layer ${depth.floor + 1}`;
}
