// The run's threat level (enemies.MAX_DIFFICULTY and friends), and the
// player's last choice of it, kept in this browser for the next run.

export const MAX_DIFFICULTY = 5;
export const DIFFICULTY_STEP_PERCENT = 8;
export const HARD_HEAL_FROM = 3;
const STORAGE_KEY = "agentic-rogue-like:difficulty";

export function storedDifficulty(): number {
  try {
    const value = Number(localStorage.getItem(STORAGE_KEY));
    return Number.isInteger(value) && value >= 0 && value <= MAX_DIFFICULTY ? value : 0;
  } catch {
    return 0;
  }
}

export function rememberDifficulty(level: number) {
  try {
    localStorage.setItem(STORAGE_KEY, String(level));
  } catch {
    // blocked storage: the picker just starts at 0 next time
  }
}
