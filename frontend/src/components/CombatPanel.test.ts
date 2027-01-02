import { act, createElement } from "react";
import { createRoot } from "react-dom/client";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import type { HandCardView, PendingCombatView, PlayerState } from "../api";
import type { ActionAnimation } from "../hooks/useRunAction";
import { CombatPanel } from "./CombatPanel";

vi.mock("../audio", () => ({ sfx: { play: vi.fn() }, cardSound: vi.fn(), hitsOf: vi.fn() }));
vi.mock("../cardFlight", () => ({ flyCard: vi.fn(), dissolveToBanished: vi.fn() }));
vi.mock("../tutorial", () => ({ hasSeenTutorial: () => true }));
vi.mock("./CombatArena", () => ({ CombatArena: ({ children }: { children: unknown }) => children, IntentIcon: () => null }));
vi.mock("./CardFace", () => ({ CardFace: ({ card }: { card: HandCardView }) => card.id, CardTypeIcon: () => null }));

let root: ReturnType<typeof createRoot>;
let host: HTMLDivElement;
beforeEach(() => {
  vi.useFakeTimers();
  vi.stubGlobal("IS_REACT_ACT_ENVIRONMENT", true);
  host = document.createElement("div");
  document.body.appendChild(host);
  root = createRoot(host);
});
afterEach(() => {
  act(() => root.unmount());
  host.remove();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

function fight(program = true, banish = 0) {
  const card = (id: string, hand_index: number) => ({
    id, hand_index, type: "attack", name: "Exploit", value: 7, preview: [7, 7],
    banish: id === "a" ? banish : 0, description: "Deal 7 damage.",
  } as HandCardView);
  const combat = {
    hand: ["a", "b", "c"].map(card), turn: 1, max_hand_size: 8, program_mode: program,
    program: [null, null], program_preview: null, program_glitched: [false, false], locked_slots: [], field: [null, null],
    enemy_name: "Bot", enemy_hp: 40, enemy_max_hp: 40, enemy_intent: "attack", enemy_status: {}, incoming_min: 7, incoming_max: 12,
    player_status: {}, token_limit: null, enemy_interrupt_after: null, enemy_affix: null,
    draw_count: 0, discard_count: 0, banished_count: 0,
  } as unknown as PendingCombatView;
  const player = { hp: 45, max_hp: 45, character: "chronos", artifacts: [] } as unknown as PlayerState;
  const play = vi.fn((_index: number, _slot: number, _banish: number[] | undefined, animation: ActionAnimation) => {
    animation.play(() => {});
  });
  const end = vi.fn();
  const render = (state: PendingCombatView, disabled: boolean) => root.render(createElement(CombatPanel, {
    combat: state, player, era: "1", setting: "test", log: [], disabled, onPlayCard: play, onEndTurn: end,
  }));
  act(() => render(combat, false));
  return {
    play, end,
    wait: () => act(() => render(combat, true)),
    finish: (ids: string[]) => act(() => {
      play.mock.calls[0][3].confirm();
      render({ ...combat, hand: ids.map(card), program: program ? [combat.hand[0], null] : combat.program }, false);
    }),
    cancel: () => act(() => {
      play.mock.calls[0][3].cancel();
      render(combat, false);
    }),
  };
}

const hand = (i: number) => host.querySelector<HTMLButtonElement>(`[data-hand-index="${i}"]`)!;
const slot = () => host.querySelector<HTMLButtonElement>(".field-slot.is-empty")!;
const click = (button: HTMLElement) => act(() => button.click());
const key = (key: string) => act(() => { window.dispatchEvent(new KeyboardEvent("keydown", { key })); });

it("preselects without quick-playing and uses the new index of the same copy", () => {
  const h = fight();
  click(hand(0));
  h.wait();
  click(hand(2));
  expect(hand(2).getAttribute("aria-pressed")).toBe("true");
  expect(slot().disabled).toBe(true);
  expect(slot().classList.contains("is-targetable")).toBe(true);
  expect(slot().querySelector(".slot-preview")).toBeNull();
  key("Enter");
  key(" ");
  expect(h.end).not.toHaveBeenCalled();
  expect(h.play).toHaveBeenCalledOnce();
  h.finish(["b", "c"]);
  expect(hand(1).getAttribute("aria-pressed")).toBe("true");
  expect(slot().disabled).toBe(false);
  click(slot());
  expect(h.play.mock.calls[1].slice(0, 2)).toEqual([1, 1]);
});

it("uses visible hand numbers in classic mode and supports Escape and rollback", () => {
  const h = fight(false);
  click(hand(0));
  click(slot());
  h.wait();
  key("1");
  expect(hand(1).classList.contains("is-selected")).toBe(true);
  key("Escape");
  expect(host.querySelector(".hand .is-selected")).toBeNull();
  key("2");
  expect(hand(2).classList.contains("is-selected")).toBe(true);
  h.cancel();
  expect(host.querySelector(".hand .is-selected")).toBeNull();
  expect(hand(0).disabled).toBe(false);
});

it("drops a removed selection instead of selecting the new card at that index", () => {
  const h = fight();
  click(hand(0));
  h.wait();
  click(hand(1));
  h.finish(["c", "d"]);
  expect(host.querySelector(".hand .is-selected")).toBeNull();
  expect(h.play).toHaveBeenCalledOnce();
});

it("excludes cards paid as banish costs from preselection", () => {
  const h = fight(true, 1);
  click(hand(0));
  expect(h.play).not.toHaveBeenCalled();
  click(hand(1));
  h.wait();
  expect(hand(1).disabled).toBe(true);
  key("1");
  expect(hand(2).classList.contains("is-selected")).toBe(true);
  expect(h.play.mock.calls[0][2]).toEqual([1]);
});

it("does not quick-play a card pressed before confirmation and released after it", () => {
  const h = fight();
  click(hand(0));
  h.wait();
  key(" ");
  const pressed = hand(2);
  act(() => { pressed.dispatchEvent(new PointerEvent("pointerdown", { bubbles: true })); });
  h.finish(["b", "c"]);
  act(() => { pressed.dispatchEvent(new MouseEvent("click", { bubbles: true, detail: 1 })); });
  expect(h.play).toHaveBeenCalledOnce();
  expect(hand(1).classList.contains("is-selected")).toBe(true);
});

it("keeps the hand inspectable but prevents selection during turn resolution", () => {
  const h = fight();
  h.wait();
  expect(hand(1).disabled).toBe(false);
  expect(hand(1).getAttribute("aria-disabled")).toBe("true");
  click(hand(1));
  key("2");
  expect(host.querySelector(".hand .is-selected")).toBeNull();
  expect(h.play).not.toHaveBeenCalled();
});

it("keeps both HP bars and the combat log accessible while the program changes", () => {
  const h = fight();
  const display = () => host.querySelector<HTMLButtonElement>(".monitor-readout")!;
  expect(host.querySelectorAll(".fighter-health .hp-trail")).toHaveLength(2);
  expect(display().textContent).toContain("YOUR TURN");
  expect(display().textContent).toMatch(/INCOMING 7[-\u2013]12/);
  click(display());
  expect(host.querySelector(".monitor-lines")?.hasAttribute("hidden")).toBe(false);
  click(host.querySelector<HTMLButtonElement>(".monitor-toggle")!);
  click(hand(0));
  click(slot());
  h.finish(["b", "c"]);
  expect(display().textContent).toContain("READY TO RUN");
});
