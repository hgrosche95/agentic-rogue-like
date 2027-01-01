import { afterEach, expect, it, vi } from "vitest";
import { TIMINGS } from "./animationTimings";
import { cardCopy } from "./cardCopy";
import { flyCard } from "./cardFlight";
import { tempoMs } from "./tempo";

vi.mock("./audio", () => ({ sfx: { play: vi.fn() } }));

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  document.body.replaceChildren();
});

it("keeps the sprite through both drag and flight without copying the deal overlay", () => {
  const card = document.createElement("button");
  card.innerHTML = '<canvas></canvas><span class="card-dealt-back"></span>';
  const drawImage = vi.fn();
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue({ drawImage } as unknown as CanvasRenderingContext2D);
  const drag = cardCopy(card);
  const flight = cardCopy(drag);
  expect(drawImage).toHaveBeenNthCalledWith(1, card.querySelector("canvas"), 0, 0);
  expect(drawImage).toHaveBeenNthCalledWith(2, drag.querySelector("canvas"), 0, 0);
  expect(flight.querySelector(".card-dealt-back")).toBeNull();
  expect(flight.inert).toBe(true);
  expect(card.querySelector(".card-dealt-back")).toBeTruthy();
});

it("pulses module contacts at touchdown and removes the flight on cancellation", () => {
  const card = document.createElement("button");
  card.innerHTML = '<span class="card-pins"></span>';
  document.body.append(card);
  const cancel = vi.fn();
  const animate = vi.fn(() => ({ cancel }));
  vi.stubGlobal("matchMedia", () => ({ matches: false }));
  vi.stubGlobal("DOMMatrixReadOnly", class { a = 1; b = 0; });
  vi.spyOn(card, "getBoundingClientRect").mockReturnValue(new DOMRect(10, 200, 132, 182));
  Object.defineProperty(HTMLElement.prototype, "animate", { configurable: true, value: animate });
  try {
    const stop = flyCard(card, document.body, true);
    expect(animate).toHaveBeenCalledWith(
      expect.arrayContaining([expect.objectContaining({ offset: TIMINGS.card.touchdown, filter: expect.stringContaining("drop-shadow") })]),
      { duration: tempoMs(TIMINGS.card.flight) },
    );
    expect(document.querySelector(".card-flight")).toBeTruthy();
    stop?.();
    expect(cancel).toHaveBeenCalled();
    expect(document.querySelector(".card-flight")).toBeNull();
  } finally {
    Reflect.deleteProperty(HTMLElement.prototype, "animate");
  }
});

it("skips flight and contact flash for reduced motion", () => {
  vi.stubGlobal("matchMedia", () => ({ matches: true }));
  expect(flyCard(document.createElement("button"), document.body, true)).toBeUndefined();
  expect(document.querySelector(".card-flight")).toBeNull();
});
