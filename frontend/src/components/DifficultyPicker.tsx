// How hard the run is (enemies.MAX_DIFFICULTY): every level above 0 gives
// enemies DIFFICULTY_STEP_PERCENT more integrity and attack, and from
// HARD_HEAL_FROM on the break between acts heals less (engine.act_heal_percent).
// The choice is remembered in this browser for the next run.

import { DIFFICULTY_STEP_PERCENT, HARD_HEAL_FROM, MAX_DIFFICULTY } from "../difficulty";

function hint(level: number): string {
  if (level === 0) return "Enemies as the AGI designed them.";
  const stronger = `Enemies have ${DIFFICULTY_STEP_PERCENT * level}% more integrity and attack`;
  return level >= HARD_HEAL_FROM
    ? `${stronger}, and beating an act heals 25% instead of 40%.`
    : `${stronger}.`;
}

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
        {Array.from({ length: MAX_DIFFICULTY + 1 }, (_, value) => (
          <button
            key={value}
            disabled={disabled}
            aria-pressed={value === level}
            className={value === level ? "is-selected" : undefined}
            onClick={() => onSelect(value)}
          >
            {value}
          </button>
        ))}
      </div>
      <p className="mode-hint">{hint(level)}</p>
    </div>
  );
}
