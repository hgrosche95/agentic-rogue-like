// How hard the run is (enemies.difficulty_percent): Story below the standard
// level 0 for learning the game, every level above it stronger enemies, and
// from HARD_HEAL_FROM on the break between acts heals less
// (engine.act_heal_percent). The choice is remembered in this browser.

import {
  enemyPercent,
  HARD_HEAL_FROM,
  MAX_DIFFICULTY,
  MIN_DIFFICULTY,
  STORY_DIFFICULTY,
} from "../difficulty";

// enemies' integrity and attack against the standard level, in percent
function againstStandard(level: number): number {
  return Math.round((enemyPercent(level) / enemyPercent(0) - 1) * 100);
}

function hint(level: number): string {
  if (level === STORY_DIFFICULTY) {
    return `For your first runs: enemies have ${-againstStandard(level)}% less integrity and attack.`;
  }
  if (level === 0) return "The standard challenge: hard, but beatable.";
  const stronger = `Enemies have ${againstStandard(level)}% more integrity and attack`;
  return level >= HARD_HEAL_FROM
    ? `${stronger}, and beating an act heals 25% instead of 40%.`
    : `${stronger}.`;
}

const LEVELS = Array.from(
  { length: MAX_DIFFICULTY - MIN_DIFFICULTY + 1 },
  (_, i) => MIN_DIFFICULTY + i,
);

export function DifficultyPicker({
  level,
  onSelect,
  disabled,
}: {
  level: number;
  onSelect: (level: number) => void;
  disabled: boolean;
}) {
  return (
    <div className="setting-picker mode-picker difficulty-picker">
      <p className="setting-picker-label">Pick a threat level</p>
      <div className="choice-buttons" role="group" aria-label="Threat level">
        {LEVELS.map((value) => (
          <button
            key={value}
            disabled={disabled}
            aria-pressed={value === level}
            className={value === level ? "is-selected" : undefined}
            onClick={() => onSelect(value)}
          >
            {value === STORY_DIFFICULTY ? "Story" : value}
          </button>
        ))}
      </div>
      <p className="mode-hint">{hint(level)}</p>
    </div>
  );
}
