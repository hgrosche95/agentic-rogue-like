import { useEffect, useState } from "react";
import { MAX_SCRIPTS, type Consumable, type ConsumableKind } from "../api";
import { sfx } from "../audio";

// The scripts the player carries (consumables.py) as three slots in the top
// bar. In a fight, on the player's own turn, a script is run with two clicks:
// the first arms it (it says "Run?"), the second runs it - a click anywhere
// else or Esc disarms. Outside a fight the slots only show what is carried.

// Each script's look: an 8x8 pixel grid in the palette (pixel/palette.ts),
// "#" the main colour, "+" its highlight.
const ICONS: Record<ConsumableKind, { grid: string[]; main: string; hi: string }> = {
  heal: {
    main: "#3ee08a",
    hi: "#b6ffcf",
    grid: ["..####..", "..#++#..", "###++###", "#++++++#", "#++++++#", "###++###", "..#++#..", "..####.."],
  },
  block: {
    main: "#3fd6e8",
    hi: "#bff8ff",
    grid: ["########", "#++++++#", "#++++++#", "#++++++#", ".#++++#.", ".#++++#.", "..#++#..", "...##..."],
  },
  draw: {
    main: "#e0ad52",
    hi: "#ffe29a",
    grid: ["..#####.", "..#+++#.", "#####+#.", "#+++#+#.", "#+++#+#.", "#+++###.", "#+++#...", "#####..."],
  },
  damage: {
    main: "#ff4f8b",
    hi: "#ffd36b",
    grid: ["....##..", "...#+#..", "..#+#...", ".#++####", "####++#.", "...#+#..", "..#+#...", "..##...."],
  },
  purge: {
    main: "#d13cbe",
    hi: "#ff8ae6",
    grid: ["#......#", ".#.##.#.", "..#++#..", ".##++##.", "#.#++#.#", "..#++#..", ".#.##.#.", "#......#"],
  },
};

export function ScriptIcon({ kind, size = 20 }: { kind: ConsumableKind; size?: number }) {
  const icon = ICONS[kind];
  return (
    <svg className="script-icon" viewBox="0 0 8 8" width={size} height={size} shapeRendering="crispEdges" aria-hidden="true">
      {icon.grid.flatMap((row, y) =>
        [...row].map((cell, x) =>
          cell === "." ? null : (
            <rect key={`${x}-${y}`} x={x} y={y} width="1" height="1" fill={cell === "+" ? icon.hi : icon.main} />
          ),
        ),
      )}
    </svg>
  );
}

export function ScriptSlots({
  scripts,
  usable,
  onRun,
}: {
  scripts: Consumable[];
  // a fight on the player's own turn, with nothing in progress
  usable: boolean;
  onRun: (index: number) => void;
}) {
  const [armed, setArmed] = useState<number | null>(null);
  // nothing stays armed once it can't run (the fight ended, a request is out)
  const shown = usable ? armed : null;

  useEffect(() => {
    if (shown === null) return;
    const disarm = (event: Event) => {
      if (event instanceof KeyboardEvent && event.key !== "Escape") return;
      if (event.target instanceof Element && event.target.closest(".script-slot.is-armed")) return;
      setArmed(null);
    };
    window.addEventListener("pointerdown", disarm);
    window.addEventListener("keydown", disarm);
    return () => {
      window.removeEventListener("pointerdown", disarm);
      window.removeEventListener("keydown", disarm);
    };
  }, [shown]);

  return (
    <div className="script-slots" role="group" aria-label="Scripts">
      {Array.from({ length: MAX_SCRIPTS }, (_, index) => {
        const script = scripts[index];
        if (!script) return <span key={`empty-${index}`} className="script-slot is-empty" aria-hidden="true" />;
        const isArmed = shown === index;
        return (
          <button
            key={`${script.name}-${index}`}
            type="button"
            className={`script-slot type-${script.kind}${isArmed ? " is-armed" : ""}`}
            disabled={!usable}
            data-tip-term={script.name}
            data-tip={`${script.description}${usable ? (isArmed ? " Click again to run it." : " Click twice to run it - no slot, no tokens.") : " Run it in a fight, on your turn."}`}
            aria-label={`${script.name}: ${script.description}${isArmed ? " - click again to run" : ""}`}
            onClick={() => {
              if (!usable) return;
              if (isArmed) {
                sfx.play("reward_pick");
                setArmed(null);
                onRun(index);
              } else {
                sfx.play("click");
                setArmed(index);
              }
            }}
          >
            <ScriptIcon kind={script.kind} />
            {isArmed && <span className="script-run">Run?</span>}
          </button>
        );
      })}
    </div>
  );
}
