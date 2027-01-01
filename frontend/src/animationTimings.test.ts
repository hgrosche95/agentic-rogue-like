import { afterEach, describe, expect, it } from "vitest";
import { ENEMY_HIT_MS, ENEMY_RELEASE_MS, HIT_AT, PLAYER_HIT_AT, PLAYER_HIT_MS, STEP_MS, TIMINGS, programSchedule } from "./animationTimings";
import { getTempo, setTempo, tempoMs, tempoSpeed } from "./tempo";

describe("combat timeline", () => {
  const initial = getTempo();
  afterEach(() => setTempo(initial));

  it("finishes an empty program immediately and lets a single hit land", () => {
    expect(programSchedule(0)).toEqual({ starts: [], finish: 0 });
    expect(programSchedule(1)).toEqual({ starts: [0], finish: 420 });
  });

  it("allows 400 ms each for the warning and the incoming shot at normal speed", () => {
    expect(ENEMY_RELEASE_MS).toBe(400);
    expect(PLAYER_HIT_MS - ENEMY_RELEASE_MS).toBe(400);
  });

  it("accelerates to a bounded gap and leaves time for the last impact", () => {
    expect(programSchedule(5)).toEqual({ starts: [0, 500, 925, 1275, 1575], finish: 1995 });
    const { starts, finish } = programSchedule(9);
    expect(starts[8] - starts[7]).toBe(TIMINGS.program.minGap);
    expect(finish - starts[8]).toBe(ENEMY_HIT_MS + TIMINGS.program.settle);
  });

  it.each(["normal", "fast", "instant"] as const)("aligns the scene and HUD at %s speed", (speed) => {
    setTempo(speed);
    expect(tempoMs(ENEMY_HIT_MS)).toBe(Math.round(HIT_AT * STEP_MS / tempoSpeed()));
    expect(tempoMs(PLAYER_HIT_MS)).toBe(Math.round(PLAYER_HIT_AT * STEP_MS / tempoSpeed()));
    expect(tempoMs(TIMINGS.card.flight)).toBeLessThan(tempoMs(TIMINGS.typing.duration + TIMINGS.typing.enterDelay));
    const { starts, finish } = programSchedule(5);
    expect(tempoMs(finish)).toBeGreaterThan(tempoMs(starts[4] + ENEMY_HIT_MS));
  });
});
