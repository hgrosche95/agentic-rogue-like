import type { PlayStyle } from "./api";

// The play styles the AGI reads off the deck (style.py), as the UI names them.
export const STYLE_LABEL: Record<PlayStyle, string> = {
  permanents: "Permanents",
  graveyard: "Graveyard",
  one_shot: "One-shots",
  aggro: "Attacks",
  turtle: "Blocking",
  malware: "Malware",
  program: "Control flow",
};

// The styles the deck leans on most, strongest first - only those it has.
export function leadingStyles(
  counts: Partial<Record<PlayStyle, number>>,
  limit = 2,
): { style: PlayStyle; count: number }[] {
  return (Object.entries(counts) as [PlayStyle, number][])
    .filter(([, count]) => count > 0)
    .sort((a, b) => b[1] - a[1])
    .slice(0, limit)
    .map(([style, count]) => ({ style, count }));
}
