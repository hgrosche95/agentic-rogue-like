import { beforeEach, describe, expect, it } from "vitest";
import { enemyPercent, levelName, rememberDifficulty, storedDifficulty, STORY_DIFFICULTY, threatHint } from "./difficulty";

beforeEach(() => localStorage.clear());

describe("threat levels", () => {
  it("scales enemies like enemies.difficulty_percent", () => {
    expect(enemyPercent(STORY_DIFFICULTY)).toBe(70);
    expect(enemyPercent(0)).toBe(83);
    expect(enemyPercent(2)).toBe(99);
  });

  it("starts a first visit on the story level and remembers a pick", () => {
    expect(storedDifficulty()).toBe(STORY_DIFFICULTY);
    rememberDifficulty(2);
    expect(storedDifficulty()).toBe(2);
  });

  it("falls back to story for a stored value out of range", () => {
    localStorage.setItem("agentic-rogue-like:difficulty", "9");
    expect(storedDifficulty()).toBe(STORY_DIFFICULTY);
  });

  it("names and explains each level", () => {
    expect(levelName(STORY_DIFFICULTY)).toBe("Story");
    expect(levelName(3)).toBe("Threat 3");
    expect(threatHint(STORY_DIFFICULTY)).toContain("16% less");
    expect(threatHint(1)).toBe("Enemies have 10% more integrity and attack.");
    expect(threatHint(3)).toContain("heals 25% instead of 40%");
  });
});
