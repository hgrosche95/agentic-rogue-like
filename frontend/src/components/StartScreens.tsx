import { useEffect } from "react";
import type { AgiDeal, StarterKit } from "../api";
import { sfx } from "../audio";
import { pickClass, useOverlayPick } from "../overlayStage";
import { CardFace } from "./CardFace";
import { TextWithCards } from "./CardMention";
import { RichText } from "./RichText";

// The start of a run (see the backend's starts.py):
// a starter kit that sets the deck's direction, then the AGI's deal.

export function KitScreen({
  offer,
  disabled,
  onPick,
}: {
  offer: StarterKit[];
  disabled: boolean;
  onPick: (kitIndex: number) => void;
}) {
  const { picked, pick } = useOverlayPick();
  useEffect(() => {
    sfx.play("reward_open");
  }, []);
  // only a first run's offer suggests a kit - and skips the AGI's deal
  const firstRun = offer.some((kit) => kit.recommended);

  return (
    <div className="reward-screen kit-screen">
      <h2>Pack a starter kit</h2>
      <p className="reward-hint">Two cards of one strategy take the place of basic ones. Pick your way in.</p>
      <div className="kit-options">
        {offer.map((kit, index) => (
          <button
            key={kit.id}
            className={`kit-option${pickClass(picked, index)}`}
            style={{ animationDelay: `${index * 90}ms` }}
            disabled={disabled}
            onMouseEnter={() => sfx.play("hover")}
            onClick={() => {
              sfx.play("reward_pick");
              pick(index);
              onPick(index);
            }}
          >
            <span className="kit-name">
              {kit.name}
              {kit.recommended && <span className="kit-badge">Good for your first run</span>}
            </span>
            <span className="kit-blurb">
              <RichText text={kit.blurb} />
            </span>
            <span className="kit-cards">
              {kit.cards.map((card) => (
                <span key={card.id} className={`hand-card reward-card type-${card.type} rarity-${card.rarity}`}>
                  <CardFace card={card} />
                </span>
              ))}
            </span>
          </button>
        ))}
      </div>
      {firstRun && (
        <p className="kit-agi-note">
          <span>The AGI is watching.</span> From your second run on it will offer you a deal before you start.
        </p>
      )}
    </div>
  );
}

export function DealScreen({
  deals,
  disabled,
  onPick,
}: {
  deals: AgiDeal[];
  disabled: boolean;
  onPick: (dealIndex: number | null) => void;
}) {
  const { picked, pick } = useOverlayPick();
  useEffect(() => {
    sfx.play("reward_open");
  }, []);
  const forged = deals.find((deal) => deal.kind === "forged");

  return (
    <div className={`deal-screen${forged ? " is-forged" : ""}`}>
      <div className="intro-terminal-head">
        <span>Incoming transmission · AGI</span>
        <i aria-hidden="true" />
      </div>
      {/* a forged deal (mid-run) brings its own lines; the opening offer has these */}
      <p className="deal-greeting">{forged?.greeting || "I SEE YOU HAVE PACKED YOUR TOOLS, HUMAN."}</p>
      <p className="deal-pitch">
        {forged?.pitch ||
          "Before you enter my code, a deal. Take one - every gift of mine comes with a price. Or refuse, and come in as you are."}
      </p>
      {forged && forged.cards[0] && (
        // the card it compiled, up front: the whole point of the offer
        <div className="deal-forged-card">
          <span className={`hand-card reward-card type-${forged.cards[0].type} rarity-${forged.cards[0].rarity}`}>
            <CardFace card={forged.cards[0]} />
          </span>
        </div>
      )}
      <div className="deal-options">
        {deals.map((deal, index) => (
          <button
            key={deal.kind}
            className={`deal-option kind-${deal.kind}${pickClass(picked, index)}`}
            disabled={disabled}
            onMouseEnter={() => sfx.play("hover")}
            onClick={() => {
              sfx.play("reward_pick");
              pick(index);
              onPick(index);
            }}
          >
            <span className="deal-name">{deal.name}</span>
            <span className="deal-text">
              <TextWithCards text={deal.description} cards={deal.mentions} />
            </span>
          </button>
        ))}
      </div>
      <button
        className={`reward-skip${pickClass(picked, "refuse")}`}
        disabled={disabled}
        onClick={() => {
          sfx.play("click");
          pick("refuse");
          onPick(null);
        }}
      >
        Refuse
      </button>
    </div>
  );
}
