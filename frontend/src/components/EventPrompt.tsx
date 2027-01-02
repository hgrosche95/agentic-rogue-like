import { useState } from "react";
import { motifFor } from "../pixel/anomaly";
import type { PendingEventView } from "../api";
import { pickClass, useOverlayPick } from "../overlayStage";
import { RichText } from "./RichText";
import { RoomHeader } from "./RoomHeader";

export function EventPrompt({
  event,
  onChoose,
  disabled,
  where,
}: {
  event: PendingEventView;
  onChoose: (optionIndex: number) => void;
  disabled: boolean;
  // The layer where the anomaly appeared.
  where?: string;
}) {
  const { picked, pick } = useOverlayPick();
  const [hovered, setHovered] = useState<number | null>(null);
  const [focused, setFocused] = useState<number | null>(null);
  const active = picked ?? hovered ?? focused;
  return (
    <div className="event-prompt">
      <div className="room-heading">
        <h2>Anomaly</h2>
        {where && <b>{where}</b>}
      </div>
      <RoomHeader kind="event" scene={{ motif: motifFor(event.description), state: active === null ? "idle" : "active" }} />
      <p>{event.description}</p>
      <div className="choice-buttons">
        {event.options.map((option) => (
          <button
            key={option.index}
            className={`event-option${pickClass(picked, option.index)}${active === option.index ? " is-scanning" : ""}`}
            disabled={disabled}
            onPointerEnter={(e) => { if (e.pointerType !== "touch") setHovered(option.index); }}
            onPointerLeave={() => setHovered(null)}
            onFocus={() => setFocused(option.index)}
            onBlur={() => setFocused(null)}
            onClick={() => {
              pick(option.index);
              onChoose(option.index);
            }}
          >
            <span className="event-option-label">{option.label}</span>
            <span className="event-option-effects">
              <OptionEffects text={option.effects} />
            </span>
          </button>
        ))}
      </div>
    </div>
  );
}

// The engine separates a chance and its alternative with this delimiter.
// Preserve free-form effects as a single line when no such split exists.
function OptionEffects({ text }: { text: string }) {
  const split = text.indexOf(" - otherwise: ");
  if (split < 0) return <RichText text={text} focusable={false} />;
  return (
    <>
      <span><RichText text={text.slice(0, split)} focusable={false} /></span>
      <span className="event-alternative">Otherwise <RichText text={text.slice(split + " - otherwise: ".length)} focusable={false} /></span>
    </>
  );
}
