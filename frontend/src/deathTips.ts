// One tip for the next run, picked by what ended this one (KillingBlow.cause,
// combat.KILL_CAUSES) - fixed rules, so it is there at once and never wrong
// about the game.

import type { KillingBlow } from "./api";

// a last hit at least this share of max integrity counts as one big hit;
// anything smaller means the fight wore the player down
const BIG_HIT_SHARE = 0.3;

export function deathTip(killer: KillingBlow | null, maxHp: number): string {
  if (killer === null) {
    return "An event took your last integrity. When you are low, pick the option that costs nothing.";
  }
  const { enemy, move } = killer;
  switch (killer.cause) {
    case "malware":
      return "Malware ticks at the end of every round. Once it stacks up, end the fight fast or block for the turns it needs to run out.";
    case "self":
      return `Your own play took the last integrity (${move}). When you are low, check what a card or the enemy's affix costs you before you play it.`;
    case "barrage":
      return `${enemy} hits several times in one barrage. Armor counts against every hit, so a barrage is the turn to block.`;
    case "overload":
      return `${enemy} charged up first, then overloaded. A charge is a warning: block hard on the turn after it.`;
    case "mirror":
      return "The AGI mirrors the card you just played. Your strongest attack comes back at you, so keep block up when you play it.";
  }
  const hit = killer.hit ?? 0;
  if (hit > 0 && hit >= maxHp * BIG_HIT_SHARE) {
    return `${move} hit for ${hit}. When the enemy's intent shows a big number, block first and attack on the next turn.`;
  }
  return "Many small hits wore you down. Rest before an elite, and take a block card when a reward offers one.";
}
