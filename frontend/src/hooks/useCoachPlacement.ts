import { useLayoutEffect, type RefObject } from "react";

const EDGE_PX = 12;
const GAP_PX = 14;
const RING_PAD_PX = 6;
const AVOID = ".vs-hud.is-enemy";
const PLAYER = ".vs-hud.is-player";

function hits(box: DOMRect | undefined, left: number, top: number, width: number, height: number): boolean {
  return !!box && left < box.right && left + width > box.left && top < box.bottom && top + height > box.top;
}

// A coach mark's ring around `target` (the first match) and its note above
// it (under it where there is no room above), both re-placed every frame:
// the table moves - a hand card lifts, the lines fill. `clear` is a bigger
// box the note keeps clear of. Without its target the note waits
// mid-screen. Where it would sit on the enemy (AVOID: its plate, over its
// figure in the scene), it moves beside it, to the player's side, if there
// is room. Used by the first fight's Tutorial and the FirstTimeHints.
export function useCoachPlacement(
  ring: RefObject<HTMLDivElement | null>,
  bubble: RefObject<HTMLDivElement | null>,
  target: string | null,
  clear?: string,
) {
  useLayoutEffect(() => {
    if (target === null) return;
    let frame = 0;
    const place = () => {
      const box = document.querySelector(target)?.getBoundingClientRect();
      const visible = !!box && box.width > 0 && box.height > 0;
      const r = ring.current;
      const b = bubble.current;
      if (r) {
        r.hidden = !visible;
        if (visible) {
          Object.assign(r.style, {
            left: `${box.left - RING_PAD_PX}px`,
            top: `${box.top - RING_PAD_PX}px`,
            width: `${box.width + 2 * RING_PAD_PX}px`,
            height: `${box.height + 2 * RING_PAD_PX}px`,
          });
        }
      }
      if (b) {
        const { width, height } = b.getBoundingClientRect();
        const vw = window.innerWidth;
        const vh = window.innerHeight;
        let left = (vw - width) / 2;
        let top = vh * 0.3 - height / 2;
        if (visible) {
          const around = (clear && document.querySelector(clear)?.getBoundingClientRect()) || box;
          left = box.left + box.width / 2 - width / 2;
          const above = Math.min(box.top - RING_PAD_PX, around.top) - GAP_PX - height;
          const below = Math.max(box.bottom + RING_PAD_PX, around.bottom) + GAP_PX;
          top = above >= EDGE_PX ? above : below + height <= vh - EDGE_PX ? below : EDGE_PX;
          const enemy = document.querySelector(AVOID)?.getBoundingClientRect();
          if (enemy && hits(enemy, left, top, width, height) && enemy.left - GAP_PX - width >= EDGE_PX) {
            left = enemy.left - GAP_PX - width;
            // ... and under the player's plate, if it would cover that instead
            const player = document.querySelector(PLAYER)?.getBoundingClientRect();
            if (player && hits(player, left, top, width, height) && player.bottom + GAP_PX + height <= vh - EDGE_PX) {
              top = player.bottom + GAP_PX;
            }
          }
        }
        b.style.left = `${Math.max(EDGE_PX, Math.min(vw - width - EDGE_PX, left))}px`;
        b.style.top = `${Math.max(EDGE_PX, Math.min(vh - height - EDGE_PX, top))}px`;
      }
      frame = requestAnimationFrame(place);
    };
    place();
    return () => cancelAnimationFrame(frame);
  }, [ring, bubble, target, clear]);
}
