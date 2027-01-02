import { act, createElement } from "react";
import { createRoot } from "react-dom/client";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import App from "./App";
import * as api from "./api";
import { FALLBACK_CHARACTERS } from "./characters";
import { SETTING_LABELS } from "./settings";
import { sfx } from "./audio";

vi.mock("./components/PixelStage", () => ({ PixelStage: () => null }));

let root: ReturnType<typeof createRoot>;
let host: HTMLDivElement;
const draw = vi.fn();
const button = (selector: string) => host.querySelector<HTMLButtonElement>(selector)!;
const click = (selector: string) => act(() => button(selector).click());

beforeEach(async () => {
  vi.stubGlobal("IS_REACT_ACT_ENVIRONMENT", true);
  localStorage.setItem("agentic-rogue-like:intro-seen", "1");
  vi.spyOn(sfx, "play").mockImplementation(() => {});
  vi.spyOn(api, "listSettings").mockResolvedValue(Object.keys(SETTING_LABELS));
  vi.spyOn(api, "listCharacters").mockResolvedValue(FALLBACK_CHARACTERS);
  vi.spyOn(api, "createRun").mockImplementation(() => new Promise(() => {}));
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue({
    fillRect: draw,
  } as unknown as CanvasRenderingContext2D);
  host = document.createElement("div");
  document.body.appendChild(host);
  root = createRoot(host);
  await act(async () => root.render(createElement(App)));
});

afterEach(() => {
  act(() => root.unmount());
  host.remove();
  localStorage.removeItem("agentic-rogue-like:intro-seen");
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

it("allows a first-time player to pick either hacker before opening advanced settings", async () => {
  expect(host.querySelector("#run-options")).toBeNull();
  expect(host.querySelectorAll(".character-card")).toHaveLength(2);
  click(".character-card:last-child");
  expect(button(".character-card:last-child").getAttribute("aria-pressed")).toBe("true");
  expect(host.querySelector(".character-blurb")?.textContent).toContain("4-token");
  click(".boot-customize");
  click(".mode-picker button:first-child");
  click(".boot-customize");
  await act(async () => button(".start-run").click());
  expect(api.createRun).toHaveBeenCalledWith("dungeon", "vibe_coder", true, undefined, null, -1, true);
});

it("redraws the lab for each world and prevents launching a blank custom world", () => {
  for (const [index, setting] of Object.keys(SETTING_LABELS).entries()) {
    draw.mockClear();
    const selector = `.world-picker button:nth-child(${index + 1})`;
    click(selector);
    expect(button(selector).getAttribute("aria-pressed")).toBe("true");
    if (index) expect(draw, setting).toHaveBeenCalled();
  }
  click(".world-picker button:last-child");
  expect(button(".start-run").disabled).toBe(true);
  click(".world-picker button:first-child");
  expect(button(".start-run").disabled).toBe(false);
});
