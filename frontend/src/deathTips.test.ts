import { describe, expect, it } from "vitest";
import type { KillingBlow } from "./api";
import { deathTip } from "./deathTips";

const blow = (over: Partial<KillingBlow>): KillingBlow => ({
  enemy: "Gargoyle",
  move: "Stone Claw",
  enemy_max_hp: 60,
  enemy_attack: 11,
  final_boss: false,
  ...over,
});

describe("deathTip", () => {
  it("points an event death at the free option", () => {
    expect(deathTip(null, 45)).toContain("event");
  });

  it("picks the tip by what kind of blow it was", () => {
    expect(deathTip(blow({ cause: "malware" }), 45)).toContain("Malware");
    expect(deathTip(blow({ cause: "barrage" }), 45)).toContain("Gargoyle hits several times");
    expect(deathTip(blow({ cause: "overload" }), 45)).toContain("overloaded");
    expect(deathTip(blow({ cause: "mirror" }), 45)).toContain("mirrors");
    expect(deathTip(blow({ cause: "self" }), 45)).toContain("(Stone Claw)");
  });

  it("tells one big hit from being worn down", () => {
    expect(deathTip(blow({ cause: "attack", hit: 20 }), 45)).toContain("Stone Claw hit for 20");
    expect(deathTip(blow({ cause: "attack", hit: 5 }), 45)).toContain("Many small hits");
    expect(deathTip(blow({}), 45)).toContain("Many small hits");
  });
});
