import { describe, expect, it } from "vitest";
import type { Card, CardType } from "./api";
import { listDeck, stackDeck } from "./deck";
import { layerLabel, numFloorsOf } from "./layers";
import { leadingStyles } from "./playStyles";

const card = (name: string, type: CardType) => ({ name, type }) as Card;

describe("stackDeck", () => {
  it("stacks copies and lists attacks before defense, then by name", () => {
    const deck = [card("Firewall", "block"), card("Ping", "attack"), card("Exploit", "attack"), card("Ping", "attack")];
    expect(stackDeck(deck).map((s) => `${s.card.name}×${s.count}`)).toEqual(["Exploit×1", "Ping×2", "Firewall×1"]);
  });
});

describe("listDeck", () => {
  it("keeps every copy with its deck index, in the same order", () => {
    const deck = [card("Ping", "attack"), card("Firewall", "block"), card("Ping", "attack")];
    expect(listDeck(deck).map((e) => e.index)).toEqual([0, 2, 1]);
  });
});

describe("layerLabel", () => {
  it("names act 1's layers, act 2's model layers and the core at the bottom", () => {
    expect(layerLabel(0, 8)).toBe("/ui");
    expect(layerLabel(7, 8)).toBe("/core");
    expect(layerLabel(0, 8, 2)).toBe("/tok");
    expect(layerLabel(7, 8, 2)).toBe("/self");
  });

  it("counts the floors of a map", () => {
    expect(numFloorsOf({ a: { floor: 0 }, b: { floor: 7 } })).toBe(8);
  });
});

describe("leadingStyles", () => {
  it("lists the strongest styles first, only those the deck has", () => {
    expect(leadingStyles({ malware: 1, one_shot: 3, aggro: 0, turtle: 2 })).toEqual([
      { style: "one_shot", count: 3 },
      { style: "turtle", count: 2 },
    ]);
  });
});
