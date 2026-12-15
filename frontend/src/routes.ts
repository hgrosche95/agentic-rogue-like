import type { MapNode, NodeType } from "./api";

// Every room a jump to `startId` can still lead to, the room itself included.
export function reachableFrom(nodes: Record<string, MapNode>, startId: string): Set<string> {
  const seen = new Set<string>([startId]);
  const queue = [startId];
  while (queue.length > 0) {
    const id = queue.pop() as string;
    for (const next of nodes[id]?.connections ?? []) {
      if (!seen.has(next)) {
        seen.add(next);
        queue.push(next);
      }
    }
  }
  return seen;
}

// The rooms that set a route apart, as the jump panel lists them.
export const ROUTE_TYPES = ["elite", "rest", "shop", "event"] as const satisfies readonly NodeType[];
export type RouteType = (typeof ROUTE_TYPES)[number];

// How many rooms of each kind lie beyond `startId` - every one some way from
// there reaches, not those on one single way.
export function routeAhead(nodes: Record<string, MapNode>, startId: string): Record<RouteType, number> {
  const counts: Record<RouteType, number> = { elite: 0, rest: 0, shop: 0, event: 0 };
  for (const id of reachableFrom(nodes, startId)) {
    const type = nodes[id]?.type;
    if (id !== startId && type && (ROUTE_TYPES as readonly string[]).includes(type)) counts[type as RouteType] += 1;
  }
  return counts;
}

// Below this share of max integrity a jump warns about an elite ahead, or a
// route without a safehouse.
export const LOW_HP_SHARE = 0.5;

// The warning under the jump target, or null when the route is fine. A
// route without a safehouse is only worth a warning when another jump from
// here has one (`restElsewhere`) - a map with none at all has no better way.
export function routeWarning(
  target: NodeType,
  ahead: Record<RouteType, number>,
  hp: number,
  maxHp: number,
  restElsewhere: boolean,
): string | null {
  if (maxHp <= 0 || hp / maxHp >= LOW_HP_SHARE || target === "rest") return null;
  if (target === "elite") {
    const after = ahead.rest > 0 ? " - and the safehouse comes only after it." : ", and no safehouse lies beyond it.";
    return `You are at ${hp}/${maxHp} integrity. An elite hits hard${after}`;
  }
  if (ahead.rest === 0 && restElsewhere) return `No safehouse on this route, and you are at ${hp}/${maxHp} integrity.`;
  return null;
}
