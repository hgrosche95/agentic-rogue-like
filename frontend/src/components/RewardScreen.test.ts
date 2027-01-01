import { act, createElement } from "react";
import { createRoot } from "react-dom/client";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import type { Card } from "../api";
import { sfx } from "../audio";
import { getTempo, setTempo } from "../tempo";
import { OverlayStageContext, type Pick } from "../overlayStage";
import { ArtifactScreen } from "./ArtifactScreen";
import { RewardScreen } from "./RewardScreen";

vi.mock("../audio", () => ({ sfx: { play: vi.fn() } }));
vi.mock("./CardFace", () => ({ CardFace: ({ card }: { card: Card }) => card.name }));

const initialTempo = getTempo();
const cards = [
  { id: "a", name: "Firewall", type: "block", rarity: "common" },
  { id: "b", name: "Undelete", type: "restore", rarity: "rare" },
] as Card[];
let root: ReturnType<typeof createRoot>;
let host: HTMLDivElement;
const onPick = vi.fn();

function render(picked: Pick | null = null) {
  act(() => root.render(createElement(
    OverlayStageContext.Provider,
    { value: { id: "card", phase: "open", pick: vi.fn(), picked } },
    createElement(RewardScreen, { offer: cards, deckSize: 10, disabled: false, onPick }),
  )));
}

beforeEach(() => {
  vi.useFakeTimers();
  vi.stubGlobal("IS_REACT_ACT_ENVIRONMENT", true);
  host = document.createElement("div");
  root = createRoot(host);
  setTempo("normal");
});

afterEach(() => {
  act(() => root.unmount());
  vi.unstubAllGlobals();
  vi.clearAllMocks();
  vi.useRealTimers();
  setTempo(initialTempo);
});

it.each(["normal", "fast", "instant"] as const)("matches flip sounds to the rendered %s timings", speed => {
  setTempo(speed);
  render();
  const slots = host.querySelectorAll<HTMLElement>(".reward-slot");
  const at = (index: number) => {
    const style = slots[index].style;
    return Math.floor(parseFloat(style.getPropertyValue("--flip-at")) + parseFloat(style.getPropertyValue("--flip-ms")) / 2);
  };
  vi.advanceTimersByTime(at(0) - 1);
  expect(sfx.play).not.toHaveBeenCalledWith("card_flip");
  vi.advanceTimersByTime(1);
  expect(sfx.play).toHaveBeenLastCalledWith("card_flip");
  vi.advanceTimersByTime(at(1) - at(0));
  expect(sfx.play).toHaveBeenLastCalledWith("rare_reveal", expect.any(Object));
});

it("cancels the remaining sounds after a quick choice", () => {
  render();
  act(() => host.querySelector("button")!.click());
  expect(onPick).toHaveBeenCalledWith(0);
  render(0);
  vi.runAllTimers();
  expect(sfx.play).not.toHaveBeenCalledWith("card_flip");
});

it("skips the flip sequence for reduced motion", () => {
  vi.stubGlobal("matchMedia", () => ({ matches: true, addEventListener() {}, removeEventListener() {} }));
  render();
  vi.runAllTimers();
  expect(sfx.play).toHaveBeenCalledTimes(1);
  expect(sfx.play).toHaveBeenCalledWith("reward_open");
});

it("shows rarity and counts upgraded copies without changing the skip action", () => {
  act(() => root.render(createElement(RewardScreen, {
    offer: cards, deckSize: 2, deck: [cards[0], { ...cards[0], id: "c", name: "Firewall+" }],
    disabled: false, onPick,
  })));
  const info = host.querySelectorAll(".reward-owned");
  expect(info[0].textContent).toContain("2 in deck");
  expect(info[1].querySelector("b")?.textContent).toBe("rare");
  expect(info[1].querySelector("span")?.textContent).toBe("New");
  act(() => host.querySelector<HTMLButtonElement>(".reward-skip")!.click());
  expect(onPick).toHaveBeenCalledWith(null);
});

it("shows the installed total and passes the chosen artifact index", () => {
  act(() => root.render(createElement(ArtifactScreen, {
    offer: ["cache-line", "overclocked-cpu"].map(id => ({
      id, name: id, description: "Test effect", hot_path: 0,
    })),
    owned: 2, disabled: false, onPick,
  })));
  expect(host.querySelector(".room-heading b")?.textContent).toBe("2 installed");
  expect(host.querySelectorAll(".artifact-module .artifact-icon")).toHaveLength(2);
  act(() => host.querySelectorAll("button")[1].click());
  expect(onPick).toHaveBeenCalledWith(1);
});
