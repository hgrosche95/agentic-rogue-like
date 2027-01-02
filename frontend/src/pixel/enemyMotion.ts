import type { BodyShape } from "../components/enemyShape";
import type { EnemySprite } from "./enemySprite";

// A short loop of integer poses. Build it once per encounter, never in draw().
export const POSE_COUNT = 8;
const PERIOD: Record<BodyShape, number> = {
  blob: 9, brute: 14, machine: 12, serpent: 8, swarm: 6, ghost: 11,
};

export function poseIndex(shape: BodyShape, tick: number) {
  return Math.floor(tick / PERIOD[shape]) % POSE_COUNT;
}

// Touching swarm members travel together. Find connected silhouettes once
// so a horn, eyelid or outline never gets left behind when a member moves.
function swarmGroups({ pixels, w, h }: EnemySprite) {
  const groups = new Uint16Array(pixels.length);
  const queue: number[] = [];
  let group = 0;
  for (let start = 0; start < pixels.length; start++) {
    if (!pixels[start] || groups[start]) continue;
    groups[start] = ++group;
    queue.push(start);
    while (queue.length) {
      const i = queue.pop()!;
      const x = i % w;
      const y = Math.floor(i / w);
      for (let dy = -1; dy <= 1; dy++) {
        for (let dx = -1; dx <= 1; dx++) {
          if (x + dx < 0 || x + dx >= w || y + dy < 0 || y + dy >= h) continue;
          const next = i + dy * w + dx;
          if (!pixels[next] || groups[next]) continue;
          groups[next] = group;
          queue.push(next);
        }
      }
    }
  }
  return groups;
}

export function idlePoses(sprite: EnemySprite, shape: BodyShape): EnemySprite[] {
  // Machines use a scanning light instead of breathing. A ghost floats as
  // a whole in the scene, without changing its silhouette.
  if (shape === "machine" || shape === "ghost") return [sprite];
  const { w, h, pixels, eyes } = sprite;
  const groups = shape === "swarm" ? swarmGroups(sprite) : null;
  const waist = Math.min(h - 2, Math.max(...eyes.map(eye => eye.y + eye.s + 1), h - 7));
  return Array.from({ length: POSE_COUNT }, (_, frame) => {
    const phase = frame * Math.PI * 2 / POSE_COUNT;
    const rise = Math.round((1 - Math.cos(phase)) * (shape === "blob" ? 1 : 0.5));
    const lift = (x: number, y: number) => {
      if (groups) return Math.round(2 * Math.sin(phase + groups[y * w + x] * 2.4));
      if (shape === "serpent") {
        // Lift the head as one piece, easing into a planted tail.
        return Math.round(1.5 * (1 - Math.cos(phase)) * Math.min(1, Math.max(0, (46 - x) / 22)));
      }
      return y <= waist ? rise : 0;
    };
    const out = new Uint8Array(pixels.length);
    let top = h;
    for (let y = sprite.top; y < h; y++) {
      for (let x = 0; x < w; x++) {
        const i = y * w + x;
        if (!pixels[i]) continue;
        const row = Math.max(0, Math.min(h - 1, y - lift(x, y)));
        out[row * w + x] = pixels[i];
        top = Math.min(row, top);
        // Fill the extra torso rows while the feet stay on the ground.
        if (y === waist && (shape === "blob" || shape === "brute")) {
          for (let j = row + 1; j <= y; j++) out[j * w + x] = pixels[i];
        }
      }
    }
    return { ...sprite, pixels: out, top, eyes: eyes.map(eye => ({ ...eye, y: eye.y - lift(eye.x, eye.y) })) };
  });
}
