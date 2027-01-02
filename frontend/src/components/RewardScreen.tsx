import { useEffect, type CSSProperties } from "react";
import type { Card, PlayStyle } from "../api";
import { sfx } from "../audio";
import { pickClass, useOverlayPick } from "../overlayStage";
import { CardFace } from "./CardFace";
import { CardFitTag, DeckLeaning } from "./CardFitTag";
import { useMediaQuery } from "../hooks/useMediaQuery";
import { tempoMs } from "../tempo";

// The cards are dealt face down and turned over one after another (the
// timings match .reward-slot in neon.css): each flip is heard as it passes
// edge-on, and a rare card shines as it comes up.
const FLIP_START_MS = 300;
const FLIP_STAGGER_MS = 150;
const FLIP_MS = 420;

function flipAt(index: number) {
  return tempoMs(FLIP_START_MS + index * FLIP_STAGGER_MS);
}

function CardBack() {
  return (
    <span className="reward-card-back" aria-hidden="true">
      <svg viewBox="0 0 40 48" width="64" shapeRendering="crispEdges" fill="currentColor">
        <path opacity=".6" d="M0 10h6v4h5v2H4v-4H0zM40 10h-6v4h-5v2h7v-4h4zM0 38h6v-4h5v-2H4v4H0zM40 38h-6v-4h-5v-2h7v4h4z" />
        <path d="M8 6h24v3H8zM8 39h24v3H8zM10 10h2v7l7 7-7 7v7h-2v-8l6-6-6-6zM30 10h-2v7l-7 7 7 7v7h2v-8l-6-6 6-6z" />
        <path fill="#ffe59a" d="M14 15h12v2l-6 6-6-6zM19 25h2v3h-2zM14 35l6-5 6 5v2H14z" />
      </svg>
    </span>
  );
}

// Count upgraded copies with their base card.
function owned(deck: Card[], card: Card): string {
  const base = card.name.replace(/\+$/, "");
  const copies = deck.filter((c) => c.name.replace(/\+$/, "") === base).length;
  return copies > 0 ? `${copies} in deck` : "New";
}

export function RewardScreen({
  offer,
  deckSize,
  deck = [],
  styleCounts = {},
  disabled,
  onPick,
}: {
  offer: Card[];
  deckSize: number;
  // the deck it would join - each offer says how many copies it already has
  deck?: Card[];
  // what the deck leans on so far (RunView.style_counts)
  styleCounts?: Partial<Record<PlayStyle, number>>;
  disabled: boolean;
  onPick: (cardIndex: number | null) => void;
}) {
  const { picked, pick } = useOverlayPick();
  const reduced = useMediaQuery("(prefers-reduced-motion: reduce)");
  const duration = tempoMs(FLIP_MS);
  useEffect(() => {
    sfx.play("reward_open");
  }, []);

  const rarities = offer.map((card) => card.rarity).join(" ");
  useEffect(() => {
    if (reduced || picked !== null || !rarities) return;
    const timers = rarities.split(" ").map((rarity, index) =>
      window.setTimeout(
        () => {
          sfx.play("card_flip");
          if (rarity === "rare") sfx.play("rare_reveal", { delayMs: Math.round(duration / 4) });
        },
        flipAt(index) + duration / 2,
      ),
    );
    return () => timers.forEach((timer) => window.clearTimeout(timer));
  }, [rarities, picked, duration, reduced]);

  return (
    <div className="reward-screen card-offer-screen">
      <div className="room-heading">
        <h2>Choose a card</h2>
        <b>{deckSize} in deck</b>
      </div>
      <DeckLeaning counts={styleCounts} />
      <div className="reward-cards">
        {offer.map((card, index) => (
          <div key={card.id} className={`reward-slot is-${card.rarity}`} style={{
            "--flip-at": `${flipAt(index)}ms`,
            "--flip-ms": `${duration}ms`,
            "--deal-at": `${tempoMs(index * 70)}ms`,
          } as CSSProperties}>
            <button
              aria-describedby={`offer-info-${index}`}
              className={`hand-card reward-card type-${card.type} rarity-${card.rarity}${pickClass(picked, index)}`}
              disabled={disabled}
              onMouseEnter={() => sfx.play("hover")}
              onClick={() => {
                sfx.play("reward_pick");
                pick(index);
                onPick(index);
              }}
            >
              <CardFace card={card} />
              <CardBack />
              {card.rarity === "rare" && <span className="reward-card-shine" aria-hidden="true" />}
            </button>
            {card.rarity === "rare" && <span className="reward-glow" aria-hidden="true" />}
            <div id={`offer-info-${index}`}>
              <span className="reward-owned">
                <b>{card.rarity}</b>
                <span>{owned(deck, card)}</span>
              </span>
              <CardFitTag fit={card.fit} />
            </div>
          </div>
        ))}
      </div>
      <button
        className={`reward-skip${pickClass(picked, "skip")}`}
        disabled={disabled}
        onClick={() => {
          sfx.play("click");
          pick("skip");
          onPick(null);
        }}
      >
        Skip reward
      </button>
    </div>
  );
}
