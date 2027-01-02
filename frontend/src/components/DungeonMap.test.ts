import { act, createElement } from "react";
import { createRoot } from "react-dom/client";
import { afterEach, expect, it, vi } from "vitest";
import type { MapNode } from "../api";
import { DungeonMap } from "./DungeonMap";

vi.mock("../audio", () => ({ sfx: { play: vi.fn() } }));
const nodes: Record<string, MapNode> = {
  "0-0": { id: "0-0", floor: 0, type: "combat", visited: false, connections: ["1-0", "1-1"] },
  "1-0": { id: "1-0", floor: 1, type: "shop", visited: false, connections: ["2-0"] },
  "1-1": { id: "1-1", floor: 1, type: "rest", visited: false, connections: ["2-0"] },
  "2-0": { id: "2-0", floor: 2, type: "boss", visited: false, connections: [] },
};

afterEach(() => vi.unstubAllGlobals());

it.each([true, false])("preserves map choices and bounds (horizontal: %s)", (horizontal) => {
  vi.stubGlobal("IS_REACT_ACT_ENVIRONMENT", true);
  vi.stubGlobal("matchMedia", () => ({ matches: horizontal, addEventListener() {}, removeEventListener() {} }));
  const host = document.createElement("div");
  const root = createRoot(host);
  const onChoose = vi.fn();
  const onEnter = vi.fn();
  const props = { nodes, currentNodeId: "0-0", reachableIds: [], disabled: false, onChoose, onEnter };
  act(() => root.render(createElement(DungeonMap, props)));
  expect(host.querySelectorAll(".map-path.is-ahead")).toHaveLength(4);
  expect(host.querySelectorAll(".map-node.is-cut")).toHaveLength(0);
  const view = host.querySelector(".dungeon-map-svg")!.getAttribute("viewBox")!.split(" ").map(Number);
  for (const node of host.querySelectorAll(".map-node")) {
    const [x, y] = node.getAttribute("transform")!.match(/[\d.-]+/g)!.map(Number);
    expect(x - 26).toBeGreaterThan(0);
    expect(x + 26).toBeLessThan(view[2]);
    expect(y - 63).toBeGreaterThan(0);
    expect(y + 25).toBeLessThan(view[3]);
  }
  act(() => { host.querySelector(".map-node.is-current")!.dispatchEvent(new MouseEvent("click", { bubbles: true })); });
  expect(onEnter).toHaveBeenCalledOnce();
  const visited = { ...nodes, "0-0": { ...nodes["0-0"], visited: true } };
  act(() => root.render(createElement(DungeonMap, { ...props, nodes: visited, onEnter: undefined,
    act: 2, reachableIds: ["1-0", "1-1"] })));
  expect(host.querySelectorAll(".city-choice")).toHaveLength(2);
  expect(host.querySelectorAll(".map-path.is-next")).toHaveLength(2);
  act(() => { host.querySelector(".map-node.type-shop")!.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true })); });
  expect(onChoose).toHaveBeenCalledWith("1-0");
  act(() => root.unmount());
});
