import type { CardFit, PlayStyle } from "../api";
import { leadingStyles, STYLE_LABEL } from "../playStyles";

// Under a card on offer (reward, black market): how it fits the deck it
// would join (fit.py) - it fits a plan, grows with one, or starts a new one.
export function CardFitTag({ fit }: { fit: CardFit | null | undefined }) {
  if (!fit) return null;
  return (
    <span className={`card-fit is-${fit.kind}`}>
      <b>{fit.label}</b>
      <span>{fit.detail}</span>
    </span>
  );
}

// Above the offer: what the deck leans on so far, so the tags below read
// against it. Nothing while the player has chosen no cards yet.
export function DeckLeaning({ counts }: { counts: Partial<Record<PlayStyle, number>> }) {
  const leading = leadingStyles(counts);
  if (leading.length === 0) return null;
  return (
    <p className="deck-leaning">
      <span>Your deck leans on</span>
      {leading.map(({ style, count }) => (
        <b key={style} className={`deck-leaning-style is-${style}`}>
          {STYLE_LABEL[style]} {count}
        </b>
      ))}
    </p>
  );
}
