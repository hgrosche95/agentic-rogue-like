import { act, createElement } from "react";
import { createRoot } from "react-dom/client";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import type { Card } from "../api";
import { RestScreen } from "./RestScreen";
import { EventPrompt } from "./EventPrompt";
import { EventResult } from "./EventResult";
import { motifFor } from "../pixel/anomaly";
import { ShopScreen } from "./ShopScreen";

vi.mock("../audio", () => ({ sfx: { play: vi.fn() } }));
vi.mock("../cardFlight", () => ({ flyInto: vi.fn() }));
vi.mock("./CardFace", () => ({ CardFace: ({ card }: { card: Card }) => card.name }));

const deck = [
  { id: "a", type: "block", name: "Firewall", value: 5 },
  { id: "b", type: "attack", name: "Ping", value: 4 },
] as Card[];
let root: ReturnType<typeof createRoot>;
let host: HTMLDivElement;
beforeEach(() => {
  vi.stubGlobal("IS_REACT_ACT_ENVIRONMENT", true);
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue({
    clearRect: vi.fn(), fillRect: vi.fn(),
  } as unknown as CanvasRenderingContext2D);
  host = document.createElement("div");
  document.body.appendChild(host);
  root = createRoot(host);
});
afterEach(() => {
  act(() => root.unmount());
  host.remove();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

it("shows capped healing and preserves deck indices when choosing an upgrade", () => {
  const onUpgrade = vi.fn();
  act(() => root.render(createElement(RestScreen, {
    rest: { heal_amount: 15, min_deck_size: 1, can_remove: true,
      upgrades: [{ deck_index: 1, card: deck[1], upgraded: { ...deck[1], value: 6 } }] },
    deck, hp: 36, maxHp: 45, disabled: false, onUpgrade, onHeal: vi.fn(), onRemove: vi.fn(),
  })));
  expect(host.querySelector(".is-heal .rest-figure")?.textContent).toBe("+9 HP");
  act(() => host.querySelector<HTMLButtonElement>(".is-upgrade")!.click());
  act(() => host.querySelector<HTMLButtonElement>(".deck-card")!.click());
  expect(onUpgrade).toHaveBeenCalledWith(1);
});

it("distinguishes affordable, sold and out-of-budget offers", () => {
  const onBuyCard = vi.fn();
  act(() => root.render(createElement(ShopScreen, {
    shop: { cards: [20, 40, 60].map((price, i) => ({
      card: { ...deck[0], id: String(i) }, price, sold: i === 1,
    })), artifacts: [], removal_price: 70, removal_used: false, min_deck_size: 1 },
    gold: 50, deck, carried: 0, disabled: false, onBuyCard, onBuyArtifact: vi.fn(),
    onBuyScript: vi.fn(), onRemoveCard: vi.fn(), onLeave: vi.fn(),
  })));
  expect(host.querySelector(".shop-credits")?.textContent).toBe("50 credits");
  expect(host.querySelector(".price-tag.is-sold")?.textContent).toBe("Sold");
  expect(host.querySelector(".shop-cards .price-tag.is-short")?.textContent).toContain("60");
  act(() => host.querySelector<HTMLButtonElement>(".shop-cards button")!.click());
  expect(onBuyCard).toHaveBeenCalledWith(0);
});

it.each([
  ["A dusty chest", "chest"], ["A shortcut", "path"], ["Wounded traveler", "traveler"],
  ["A red altar", "altar"], ["An overturned cart", "cart"], ["A hermit", "hermit"],
  ["Cracked mirror", "mirror"], ["A quiet clearing", "clearing"], ["A strange echo", "rift"],
])("shows the anomaly for %s", (description, motif) => {
  expect(motifFor(description)).toBe(motif);
});

it("scans on focus, separates chance outcomes and submits the actual option index", () => {
  const onChoose = vi.fn();
  const event = { description: "A dusty chest.", options: [
    { index: 4, label: "Open", effects: "60%: +25 credits - otherwise: -6 HP" },
    { index: 9, label: "Leave", effects: "Nothing happens." },
  ] };
  act(() => root.render(createElement(EventPrompt, { event, onChoose, disabled: false })));
  const scene = host.querySelector<HTMLElement>(".room-header")!;
  expect(scene.dataset.motif).toBe("chest");
  expect(scene.dataset.state).toBe("idle");
  const button = host.querySelector("button")!;
  act(() => button.focus());
  expect(scene.dataset.state).toBe("active");
  expect(button.querySelector(".event-alternative")?.textContent).toContain("-6 HP");
  expect(onChoose).not.toHaveBeenCalled();
  act(() => button.click());
  expect(onChoose).toHaveBeenCalledWith(4);
});

it("keeps the original scene and shows both sides of a trade until continued", () => {
  const onContinue = vi.fn();
  act(() => root.render(createElement(EventResult, { onContinue, outcome: {
    motif: "altar", label: "Offer blood", text: "The altar hums.",
    changes: [{ label: "-5 integrity", tone: "loss" }, { label: "+ Ping", tone: "card" }],
  } })));
  expect(host.querySelector('[data-motif="altar"][data-state="mixed"]')).not.toBeNull();
  expect(host.querySelectorAll(".event-change")).toHaveLength(2);
  act(() => { window.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", repeat: true })); });
  expect(onContinue).not.toHaveBeenCalled();
  act(() => { window.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter" })); });
  expect(onContinue).toHaveBeenCalledTimes(1);
});
