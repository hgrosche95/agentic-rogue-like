import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { sfx } from "../audio";
import { hasSeenHint, rememberHintSeen, turnHintsOff } from "../hints";
import { useCoachPlacement } from "../hooks/useCoachPlacement";
import { RichText } from "./RichText";

// Coach marks for things met after the first fight's tutorial - the map, a
// permanent in hand, an elite, a shop, ... - each shown once per browser, the
// first time its `when` holds. They look like the Tutorial's and block
// nothing either. One at a time, in the order given: a hint that comes up
// stays until it is dismissed, even once its `when` no longer holds (the
// card got played), and counts as seen from the moment it shows.

export interface Hint {
  id: string;
  when: boolean;
  // what the ring goes around (the first match) - and the bigger box the
  // note keeps clear of, if any
  target: string;
  clear?: string;
  title: string;
  text: string;
}

export function FirstTimeHints({
  hints,
  paused = false,
  raised = false,
}: {
  hints: Hint[];
  // nothing new comes up meanwhile (the tutorial is on); one already up stays
  paused?: boolean;
  // over the overlays (a shop, a safehouse), not under them
  raised?: boolean;
}) {
  // the hint up, as it read when it came up
  const [hint, setHint] = useState<Hint | null>(null);
  if (hint === null && !paused) {
    const next = hints.find((h) => h.when && !hasSeenHint(h.id));
    if (next) setHint(next);
  }
  const activeId = hint?.id ?? null;

  useEffect(() => {
    if (activeId !== null) rememberHintSeen(activeId);
  }, [activeId]);

  const ring = useRef<HTMLDivElement>(null);
  const bubble = useRef<HTMLDivElement>(null);
  useCoachPlacement(ring, bubble, hint?.target ?? null, hint?.clear);

  if (!hint) return null;
  const raisedClass = raised ? " is-raised" : "";
  return createPortal(
    <>
      <div ref={ring} className={`coach-ring${raisedClass}`} aria-hidden="true" />
      <div ref={bubble} className={`coach-bubble${raisedClass}`} role="region" aria-label="Hint">
        <div className="coach-head">
          <b className="coach-title">{hint.title}</b>
        </div>
        <p className="coach-text" aria-live="polite">
          <RichText text={hint.text} />
        </p>
        <div className="coach-actions">
          <button
            type="button"
            className="coach-skip"
            onClick={() => {
              sfx.play("click");
              turnHintsOff();
              setHint(null);
            }}
          >
            No more hints
          </button>
          <button
            type="button"
            className="coach-next"
            onClick={() => {
              sfx.play("click");
              setHint(null);
            }}
          >
            Got it
          </button>
        </div>
      </div>
    </>,
    document.body,
  );
}
