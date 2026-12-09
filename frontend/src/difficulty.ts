// The run's threat level (enemies.MIN_DIFFICULTY..MAX_DIFFICULTY and
// friends), and the player's last choice of it, kept in this browser for the
// next run. A browser that never picked one starts at the story level.

export const STORY_DIFFICULTY = -1;
export const MIN_DIFFICULTY = STORY_DIFFICULTY;
export const MAX_DIFFICULTY = 5;
// enemies.difficulty_percent: the share of their HP and attack enemies fight with
export const STORY_ENEMY_PERCENT = 70;
export const BASE_ENEMY_PERCENT = 83;
export const DIFFICULTY_STEP_PERCENT = 8;
export const HARD_HEAL_FROM = 3;
const STORAGE_KEY = "agentic-rogue-like:difficulty";

export function enemyPercent(level: number): number {
  return level === STORY_DIFFICULTY
    ? STORY_ENEMY_PERCENT
    : BASE_ENEMY_PERCENT + DIFFICULTY_STEP_PERCENT * level;
}

export function storedDifficulty(): number {
  try {
    const stored = localStorage.getItem(STORAGE_KEY);
    // Number(null) is 0: a first visit has to be told apart explicitly
    if (stored === null) return STORY_DIFFICULTY;
    const value = Number(stored);
    return Number.isInteger(value) && value >= MIN_DIFFICULTY && value <= MAX_DIFFICULTY
      ? value
      : STORY_DIFFICULTY;
  } catch {
    return STORY_DIFFICULTY;
  }
}

export function rememberDifficulty(level: number) {
  try {
    localStorage.setItem(STORAGE_KEY, String(level));
  } catch {
    // blocked storage: the picker just starts at the story level next time
  }
}

// enemies' integrity and attack against the standard level, in percent
function againstStandard(level: number): number {
  return Math.round((enemyPercent(level) / enemyPercent(0) - 1) * 100);
}

export function threatHint(level: number): string {
  if (level === STORY_DIFFICULTY) {
    return `For your first runs: enemies have ${-againstStandard(level)}% less integrity and attack.`;
  }
  if (level === 0) return "The standard challenge: hard, but beatable.";
  const stronger = `Enemies have ${againstStandard(level)}% more integrity and attack`;
  return level >= HARD_HEAL_FROM
    ? `${stronger}, and beating an act heals 25% instead of 40%.`
    : `${stronger}.`;
}

export function levelName(level: number): string {
  return level === STORY_DIFFICULTY ? "Story" : `Threat ${level}`;
}
