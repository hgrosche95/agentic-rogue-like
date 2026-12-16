import { describe, expect, it } from "vitest";
import { overkill } from "./overkill";

// the lines come from combat.py's play log; the end of the fight is the
// line that reports the enemy "at 0 integrity"
describe("overkill", () => {
  it("is the card's damage past the HP the enemy had left", () => {
    expect(overkill(["You play Exploit, dealing 18 damage. Gremlin at 0 integrity."], 9)).toBe(9);
  });

  it("counts every hit of a multi-hit attack", () => {
    expect(overkill(["You play DDoS, dealing 4x 3 damage. Gremlin at 0 integrity."], 5)).toBe(7);
  });

  it("counts only what got past the block", () => {
    const line = "You play Zero-Day, dealing 22 damage - Gremlin's block absorbs 4, 18 gets through. Gremlin at 0 integrity.";
    expect(overkill([line], 10)).toBe(8);
  });

  it("reads Kernel Panic's line, block included", () => {
    expect(
      overkill(["You play Kernel Panic, destroying 2 permanent card(s) for 11 damage. Cave Slime at 0 integrity.", "Victory!"], 5),
    ).toBe(6);
    const blocked =
      "You play Kernel Panic, destroying 1 permanent card(s) for 5 damage - Foe's block absorbs 3, 2 gets through. Foe at 0 integrity.";
    expect(overkill([blocked], 1)).toBe(1);
  });

  it("says nothing when the card did not end the fight", () => {
    expect(overkill(["You play Exploit, dealing 7 damage. Gremlin at 3 integrity.", "Malware eats 3."], 3)).toBe(0);
  });

  it("says nothing for a daemon's or malware's finishing blow", () => {
    expect(overkill(["Your daemons hit Gremlin for 6 damage. Gremlin at 0 integrity."], 3)).toBe(0);
  });

  it("is never negative", () => {
    expect(overkill(["You play Ping, dealing 2 damage. Gremlin at 0 integrity."], 2)).toBe(0);
  });
});
