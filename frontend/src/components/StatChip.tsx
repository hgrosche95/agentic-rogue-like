import { useEffect, useState } from "react";

export type ChipIcon = "block" | "armor" | "malware" | "exposed" | "throttled";

function ChipGlyph({ icon }: { icon: ChipIcon }) {
  return (
    <svg viewBox="0 0 10 10" aria-hidden="true" className="chip-icon" shapeRendering="crispEdges">
      <path fill="currentColor" stroke="none" fillRule="evenodd" d={{
        block: "M1 2H4V1H6V2H9V6H8V7H7V8H6V9H4V8H3V7H2V6H1Z",
        armor: "M1 1H3V3H7V1H9V5H8V9H2V5H1ZM3 5V6H7V5Z",
        malware: "M2 1H3V2H7V1H8V3H9V8H7V6H6V8H4V6H3V8H1V3H2ZM3 3V5H4V3ZM6 3V5H7V3Z",
        exposed: "M0 4H2V3H3V2H7V3H8V4H10V6H8V7H7V8H3V7H2V6H0ZM3 3V7H7V3ZM4 4H6V6H4Z",
        throttled: "M1 1H9V3H8V4H7V6H8V7H9V9H1V7H2V6H3V4H2V3H1ZM3 2V3H4V4H6V3H7V2Z",
      }[icon]} />
    </svg>
  );
}

// A chip for a number that comes and goes: an icon and the value, which
// pops when it grows and ticks down when it shrinks. Gone to zero, it stays
// a moment to break apart (`is-breaking`) instead of just vanishing.
const BREAK_MS = 520;

export function StatChip({
  className,
  icon,
  label,
  value,
  tip,
  tipTerm,
}: {
  className: string;
  icon: ChipIcon;
  label: string;
  value: number;
  tip?: string;
  tipTerm?: string;
}) {
  const [last, setLast] = useState(value);
  const [change, setChange] = useState<{ dir: "up" | "down"; id: number; from: number } | null>(null);
  if (value !== last) {
    // derived during render: the change since the last value
    setLast(value);
    setChange({ dir: value > last ? "up" : "down", id: (change?.id ?? 0) + 1, from: last });
  }
  const breaking = value <= 0 && change?.dir === "down";
  // the change whose break has played out
  const [brokenId, setBrokenId] = useState(0);
  const changeId = change?.id ?? 0;
  useEffect(() => {
    if (!breaking) return;
    const timer = window.setTimeout(() => setBrokenId(changeId), BREAK_MS);
    return () => window.clearTimeout(timer);
  }, [breaking, changeId]);
  const gone = brokenId === changeId;
  if (value <= 0 && (!breaking || gone)) return null;
  const shown = breaking ? (change?.from ?? 0) : value;
  return (
    <span
      key={change?.id ?? 0}
      className={`${className} stat-chip${change ? ` is-${change.dir}` : ""}${breaking ? " is-breaking" : ""}`}
      tabIndex={tip ? 0 : undefined}
      data-tip={tip}
      data-tip-term={tipTerm}
    >
      <ChipGlyph icon={icon} />
      <span className="chip-label">{label}</span> <b>{shown}</b>
    </span>
  );
}
