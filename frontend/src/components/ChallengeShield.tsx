import { useEffect, useRef } from "react";
import type { ChallengeView } from "../api";
import { sfx } from "../audio";

// The AGI's test for this fight (combat.Challenge) as a narrow plate under
// the enemy's: the condition, how it stands, and the credits it pays.
// Magenta while open, green once met, greyed out and struck through once
// failed - a short sound marks every change.
export function ChallengeShield({ challenge }: { challenge: ChallengeView }) {
  const shown = useRef(challenge.status);
  useEffect(() => {
    if (shown.current === challenge.status) return;
    shown.current = challenge.status;
    sfx.play(challenge.status === "met" ? "reward_pick" : challenge.status === "failed" ? "error" : "select");
  }, [challenge.status]);

  const label = challenge.status === "met" ? "passed" : challenge.status === "failed" ? "failed" : challenge.progress;
  return (
    <div className={`challenge-shield is-${challenge.status}`} role="status" aria-live="polite">
      <span className="challenge-tag">AGI test</span>
      <span className="challenge-text">{challenge.text}</span>
      <span className="challenge-meta">
        {label && <span className="challenge-progress">{label}</span>}
        <span className="challenge-reward">+{challenge.reward} cr</span>
      </span>
    </div>
  );
}
