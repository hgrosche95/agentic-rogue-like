import { afterEach, expect, it, vi } from "vitest";
import { ENEMY_RELEASE_AT, PLAYER_HIT_AT } from "../animationTimings";
import { idlePoses, poseIndex } from "./enemyMotion";
import { enemySprite } from "./enemySprite";
import { PixelScene } from "./scene";

const shapes = ["swarm", "serpent", "blob", "brute", "machine", "ghost"] as const;

it.each(shapes)("preserves the base sprite and eye positions on %s frames", (bodyShape) => {
  for (const [maxHp, attack] of [[38, 9], [130, 18]]) {
    const sprite = enemySprite({ name: "Sentinel", setting: "cyberpunk", maxHp, attack, bodyShape });
    const pixels = sprite.pixels.slice();
    const poses = idlePoses(sprite, bodyShape);
    expect(sprite.pixels).toEqual(pixels);
    for (const frame of poses) {
      expect(Math.floor(frame.pixels.findIndex(Boolean) / frame.w)).toBe(frame.top);
      for (const eye of frame.eyes) {
        expect(frame.pixels[eye.y * frame.w + eye.x]).toBeGreaterThan(0);
      }
      if (bodyShape === "brute" || bodyShape === "blob") {
        expect(frame.pixels.slice(-frame.w)).toEqual(pixels.slice(-frame.w));
      }
    }
    if (poses.length > 1) {
      expect(poses[0].pixels).not.toEqual(poses[4].pixels);
      expect(poses[poseIndex(bodyShape, 499)]).toBeDefined();
    }
  }
});

afterEach(() => vi.restoreAllMocks());

it.each(shapes)("lands the %s volley exactly on the health update", (bodyShape) => {
  const ctx = new Proxy({}, { get: () => () => null }) as CanvasRenderingContext2D;
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(ctx);
  const scene = new PixelScene(true);
  scene.setEnemy({ name: "Sentinel", setting: "cyberpunk", maxHp: 60, attack: 12, bodyShape });
  scene.trigger("enemy_attack");
  for (let age = 0; age < PLAYER_HIT_AT; age++) {
    scene.step();
    scene.draw();
    if (age === ENEMY_RELEASE_AT - 1) expect(scene["jlive"].some(Boolean)).toBe(false);
    if (age === ENEMY_RELEASE_AT) expect(scene["jlive"].some(Boolean)).toBe(true);
  }
  expect(scene["jlive"].filter(Boolean)).toHaveLength(bodyShape === "swarm" ? 3 : 1);
  scene.step();
  expect(scene["jlive"].some(Boolean)).toBe(false);
  expect(scene["impactLight"]).toBeGreaterThan(0);
});
