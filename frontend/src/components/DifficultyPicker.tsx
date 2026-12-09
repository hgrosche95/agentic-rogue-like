// How hard the run is (enemies.difficulty_percent): Story below the standard
// level 0 for learning the game, every level above it stronger enemies, and
// from HARD_HEAL_FROM on the break between acts heals less
// (engine.act_heal_percent). The choice is remembered in this browser.
// Levels above 0 open one by one, by winning on the level below (records.ts):
// a locked one shows what opens it instead of being picked.

import { useState } from "react";
import { levelName, MAX_DIFFICULTY, MIN_DIFFICULTY, STORY_DIFFICULTY, threatHint } from "../difficulty";
import { bestOn, depthLabel, freshlyUnlocked, isUnlocked, seenLevel } from "../records";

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
  // a locked level the player clicked: the hint says what opens it
  const [peek, setPeek] = useState<number | null>(null);
  const fresh = freshlyUnlocked();
  const best = bestOn(level);
  return (
    <div className="setting-picker mode-picker difficulty-picker">
      <p className="setting-picker-label">Pick a threat level</p>
      <div className="choice-buttons" role="group" aria-label="Threat level">
        {LEVELS.map((value) => {
          const locked = !isUnlocked(value);
          const classes = [value === level ? "is-selected" : "", locked ? "is-locked" : "", value === peek ? "is-peeked" : ""]
            .join(" ")
            .trim();
          return (
            <button
              key={value}
              disabled={disabled}
              aria-pressed={value === level}
              aria-disabled={locked || undefined}
              aria-label={locked ? `${levelName(value)}, locked` : levelName(value)}
              className={classes || undefined}
              onClick={() => {
                if (locked) {
                  setPeek(value);
                  return;
                }
                setPeek(null);
                seenLevel(value);
                onSelect(value);
              }}
            >
              {locked && (
                <svg aria-hidden="true" width="12" height="12" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="2.6">
                  <rect x="4" y="9" width="12" height="9" />
                  <path d="M7 9V6a3 3 0 0 1 6 0v3" />
                </svg>
              )}
              {value === STORY_DIFFICULTY ? "Story" : value}
              {value === fresh && !locked && <span className="threat-new">new</span>}
            </button>
          );
        })}
      </div>
      {peek !== null ? (
        <p className="mode-hint is-locked-hint">
          {levelName(peek)} is locked: win a run on {levelName(peek - 1)} to open it.
        </p>
      ) : (
        <p className="mode-hint">{threatHint(level)}</p>
      )}
      {best && peek === null && (
        <p className="mode-hint threat-best">
          Your best on {levelName(level)}: <b>{depthLabel(best)}</b>
        </p>
      )}
    </div>
  );
}
