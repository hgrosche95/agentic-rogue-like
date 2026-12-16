import { beforeEach, describe, expect, it } from "vitest";
import { rememberDifficulty, STORY_DIFFICULTY, MAX_DIFFICULTY } from "./difficulty";
import { bestOn, depthLabel, freshlyUnlocked, isUnlocked, recordRun, seenLevel, unlockedThrough } from "./records";

beforeEach(() => localStorage.clear());

describe("recordRun", () => {
  it("keeps the deepest run per threat level", () => {
    expect(recordRun("a", 0, { act: 1, floor: 3, won: false }).isRecord).toBe(true);
    const shallower = recordRun("b", 0, { act: 1, floor: 2, won: false });
    expect(shallower).toMatchObject({ isRecord: false, previous: { act: 1, floor: 3 } });
    expect(recordRun("c", 0, { act: 2, floor: 0, won: false }).isRecord).toBe(true);
    expect(bestOn(0)).toEqual({ act: 2, floor: 0, won: false });
  });

  it("counts a win above any depth", () => {
    recordRun("a", 1, { act: 2, floor: 6, won: false });
    expect(recordRun("b", 1, { act: 2, floor: 7, won: true }).isRecord).toBe(true);
  });

  it("records a run only once, however often its screen shows", () => {
    const first = recordRun("a", 0, { act: 1, floor: 3, won: false });
    expect(recordRun("a", 0, { act: 1, floor: 3, won: false })).toEqual(first);
  });
});

describe("unlocking threat levels", () => {
  it("opens story and level 0 from the start", () => {
    expect(isUnlocked(STORY_DIFFICULTY)).toBe(true);
    expect(isUnlocked(0)).toBe(true);
    expect(isUnlocked(1)).toBe(false);
  });

  it("opens the next level with a win, and marks it fresh until picked", () => {
    const outcome = recordRun("a", 0, { act: 2, floor: 7, won: true });
    expect(outcome.unlocked).toBe(1);
    expect(unlockedThrough()).toBe(1);
    expect(freshlyUnlocked()).toBe(1);
    seenLevel(1);
    expect(freshlyUnlocked()).toBeNull();
  });

  it("opens nothing for a loss, a story win or a win below the highest open level", () => {
    expect(recordRun("a", 0, { act: 1, floor: 2, won: false }).unlocked).toBeNull();
    expect(recordRun("b", STORY_DIFFICULTY, { act: 2, floor: 7, won: true }).unlocked).toBeNull();
    recordRun("c", 0, { act: 2, floor: 7, won: true });
    recordRun("d", 1, { act: 2, floor: 7, won: true });
    expect(recordRun("e", 0, { act: 2, floor: 7, won: true }).unlocked).toBeNull();
    expect(unlockedThrough()).toBe(2);
  });

  it("never opens past the top level", () => {
    localStorage.setItem("agentic-rogue-like:unlocked-threat", String(MAX_DIFFICULTY));
    expect(recordRun("a", MAX_DIFFICULTY, { act: 2, floor: 7, won: true }).unlocked).toBeNull();
  });

  it("keeps a level open that this browser already played on", () => {
    rememberDifficulty(3);
    expect(isUnlocked(3)).toBe(true);
  });

  it("reads broken storage as nothing recorded", () => {
    localStorage.setItem("agentic-rogue-like:records", "{not json");
    expect(bestOn(0)).toBeNull();
    expect(unlockedThrough()).toBe(0);
  });
});

describe("depthLabel", () => {
  it("names a won run cleared and a lost one by act and layer", () => {
    expect(depthLabel({ act: 2, floor: 7, won: true })).toBe("cleared");
    expect(depthLabel({ act: 1, floor: 6, won: false })).toBe("act 1, layer 7");
  });
});
