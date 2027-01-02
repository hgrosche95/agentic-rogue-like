import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";
import type { Card } from "../api";
import { CardFace } from "./CardFace";

function face(card: Partial<Card>, onField = false) {
  const box = document.createElement("div");
  box.innerHTML = renderToStaticMarkup(createElement(CardFace, { card: card as Card, onField }));
  return box;
}

it("keeps the complete System Restore effect and its one-shot marker on an action card", () => {
  const effect = "Destroy all permanent cards on the field. Return every banished card (not a restore card) to your hand.";
  const box = face({ name: "System Restore", type: "reboot", rarity: "rare", description: "One-shot. " + effect, exhaust: true });
  expect(box.querySelector(".card-body")?.textContent).toBe(effect);
  expect(box.querySelector(".card-tag")).toBeTruthy();
  expect(box.querySelector(".card-gem.rarity-rare")).toBeTruthy();
  expect(box.querySelector(".card-pins")).toBeNull();
});

it("reserves contacts for full permanent cards and keeps the upgrade sign", () => {
  const card = { name: "Copilot+", type: "chain", description: "Permanent. Test.", upgraded: true } as const;
  const box = face(card);
  expect(box.querySelector(".card-pins")).toBeTruthy();
  expect(box.querySelector(".card-plus")).toBeTruthy();
  expect(box.querySelector(".card-art canvas")).toBeTruthy();
  expect(face(card, true).querySelector(".card-pins, .card-art")).toBeNull();
});
