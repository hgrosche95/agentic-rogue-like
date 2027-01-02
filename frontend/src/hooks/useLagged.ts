import { useEffect, useState } from "react";
import { PLAYER_HEAL_MS, PLAYER_HIT_MS } from "../animationTimings";
import { tempoMs } from "../tempo";

// The server answers with the new HP right away, but the hit that caused it
// is still flying across the arena. Displays follow a value `delayMs` late,
// so bars and numbers change the moment the animation lands. The durations
// are for the normal tempo - pass them through tempoMs (tempo.ts).
export { ENEMY_HIT_MS, PLAYER_HIT_MS } from "../animationTimings";

export function usePlayerHp(hp: number) {
  return useLagged(hp, tempoMs(PLAYER_HIT_MS), tempoMs(PLAYER_HEAL_MS));
}

export function useLagged<T>(value: T, delayMs: number, increaseMs = delayMs): T {
  const [shown, setShown] = useState(value);
  useEffect(() => {
    if (Object.is(value, shown)) return;
    const healing = typeof value === "number" && typeof shown === "number" && value > shown;
    const timer = window.setTimeout(() => setShown(value), healing ? increaseMs : delayMs);
    return () => window.clearTimeout(timer);
  }, [value, shown, delayMs, increaseMs]);
  return shown;
}
