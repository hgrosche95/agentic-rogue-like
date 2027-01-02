// Normal-speed milliseconds. Scale once, when scheduling an animation.
export const TIMINGS = {
  card: { flight: 250, touchdown: 0.72, snap: 90, discard: 180, slide: 180, deal: 245, stagger: 34, hover: 120 },
  typing: { duration: 250, enterDelay: 30 },
  program: { firstGap: 500, acceleration: 75, minGap: 300, settle: 120 },
} as const;

// The simulation and the HUD share a single impact frame.
export const STEP_MS = 1000 / 60;
export const HIT_AT = 18;
export const ENEMY_HIT_MS = Math.round(HIT_AT * STEP_MS);
// Enemy attacks: 400 ms to read the wind-up, 400 ms to track the shot.
export const ENEMY_RELEASE_AT = 24;
export const ENEMY_RELEASE_MS = Math.round(ENEMY_RELEASE_AT * STEP_MS);
export const PLAYER_HIT_AT = 48;
export const PLAYER_HIT_MS = Math.round(PLAYER_HIT_AT * STEP_MS);
export const PLAYER_HEAL_MS = 350;

// Only visible lines count. The caller handles an empty program immediately.
export function programSchedule(count: number) {
  const { firstGap, acceleration, minGap, settle } = TIMINGS.program;
  const starts: number[] = [];
  let at = 0;
  for (let i = 0; i < count; i++) {
    if (i > 0) at += Math.max(minGap, firstGap - (i - 1) * acceleration);
    starts.push(at);
  }
  return { starts, finish: count ? at + ENEMY_HIT_MS + settle : 0 };
}
