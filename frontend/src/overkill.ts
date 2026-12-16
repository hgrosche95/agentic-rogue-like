// How much of the killing blow went past the enemy's last integrity: the
// card's damage as the log tells it ("You play X, dealing 2x 9 damage", "...
// destroying 2 permanent card(s) for 12 damage" - or "... 12 gets through"
// past its block) less the HP it still had. Only for a card played; malware
// or a daemon finishing it off says no number.
export function overkill(log: string[], lastHp: number): number {
  for (let i = log.length - 1; i >= 0; i--) {
    const line = log[i];
    const hit = /^You play .*?(?:dealing|for) (?:(\d+)x )?(\d+) damage/.exec(line);
    if (!hit) continue;
    if (!/ at 0 integrity/.test(line)) return 0;
    const through = /(\d+) gets through/.exec(line);
    const damage = through ? Number(through[1]) : Number(hit[1] ?? 1) * Number(hit[2]);
    return Math.max(0, damage - lastHp);
  }
  return 0;
}
