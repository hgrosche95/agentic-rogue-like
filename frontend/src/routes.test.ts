import { describe, expect, it } from "vitest";
import type { MapNode, NodeType } from "./api";
import { reachableFrom, routeAhead, routeWarning } from "./routes";

function map(edges: Record<string, [NodeType, string[]]>): Record<string, MapNode> {
  return Object.fromEntries(
    Object.entries(edges).map(([id, [type, connections]]) => [
      id,
      { id, floor: Number(id.split("-")[0]), type, connections, visited: false },
    ]),
  );
}

//   0-0 ─┬─ 1-0 (elite) ── 2-0 (rest) ── 3-0 (boss)
//        └─ 1-1 (shop) ─── 2-1 (event) ─┘
const nodes = map({
  "0-0": ["combat", ["1-0", "1-1"]],
  "1-0": ["elite", ["2-0"]],
  "1-1": ["shop", ["2-1"]],
  "2-0": ["rest", ["3-0"]],
  "2-1": ["event", ["3-0"]],
  "3-0": ["boss", []],
});

describe("reachableFrom", () => {
  it("holds the room itself and every room some way reaches", () => {
    expect([...reachableFrom(nodes, "1-0")].sort()).toEqual(["1-0", "2-0", "3-0"]);
    expect(reachableFrom(nodes, "0-0").size).toBe(6);
  });
});

describe("routeAhead", () => {
  it("counts the rooms beyond the start, not the start itself", () => {
    expect(routeAhead(nodes, "1-0")).toEqual({ elite: 0, rest: 1, shop: 0, event: 0 });
    expect(routeAhead(nodes, "0-0")).toEqual({ elite: 1, rest: 1, shop: 1, event: 1 });
  });
});

describe("routeWarning", () => {
  const none = { elite: 0, rest: 0, shop: 0, event: 0 };
  const rest = { ...none, rest: 1 };

  it("warns below half integrity and stays quiet from half up", () => {
    expect(routeWarning("elite", none, 24, 50, true)).not.toBeNull();
    expect(routeWarning("elite", none, 25, 50, true)).toBeNull();
  });

  it("warns about an elite when low, and says whether a safehouse follows", () => {
    expect(routeWarning("elite", rest, 10, 50, false)).toContain("the safehouse comes only after it");
    expect(routeWarning("elite", none, 10, 50, false)).toContain("no safehouse lies beyond it");
  });

  it("warns about a route without a safehouse only if another jump has one", () => {
    expect(routeWarning("combat", none, 10, 50, true)).toContain("No safehouse on this route");
    expect(routeWarning("combat", none, 10, 50, false)).toBeNull();
    expect(routeWarning("combat", rest, 10, 50, true)).toBeNull();
  });

  it("never warns about jumping into a safehouse", () => {
    expect(routeWarning("rest", none, 1, 50, true)).toBeNull();
  });
});
