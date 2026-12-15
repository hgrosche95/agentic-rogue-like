import type { MapNode } from "../api";
import { layerLabel } from "../layers";
import { NODE_STYLE } from "../nodeTypes";
import { ROUTE_TYPES, routeAhead, routeWarning, type RouteType } from "../routes";
import { NodeBadge } from "./DungeonMap";

const ROUTE_NAMES: Record<RouteType, [string, string]> = {
  elite: ["elite", "elites"],
  rest: ["safehouse", "safehouses"],
  shop: ["black market", "black markets"],
  event: ["anomaly", "anomalies"],
};

// Where a jump to `target` can still lead before the act's boss, and a
// warning when the player is low for it (routes.ts).
function RouteAhead({ nodes, target, others, hp, maxHp }: {
  nodes: Record<string, MapNode>;
  target: MapNode;
  // the other rooms this jump could go to
  others: MapNode[];
  hp: number;
  maxHp: number;
}) {
  if (target.type === "boss") return null;
  const ahead = routeAhead(nodes, target.id);
  const restElsewhere = others.some(
    (other) => other.id !== target.id && (other.type === "rest" || routeAhead(nodes, other.id).rest > 0),
  );
  const warning = routeWarning(target.type, ahead, hp, maxHp, restElsewhere);
  return (
    <>
      <div className="route-ahead">
        <span className="route-ahead-label">This route can still reach</span>
        <ul>
          {ROUTE_TYPES.map((type) => {
            const n = ahead[type];
            return (
              <li key={type} className={`type-${type}${n === 0 ? " is-none" : ""}`}>
                {n === 0 ? `no ${ROUTE_NAMES[type][1]}` : `${n} ${ROUTE_NAMES[type][n === 1 ? 0 : 1]}`}
              </li>
            );
          })}
        </ul>
      </div>
      {warning && (
        <p className="route-warning" role="note">
          <svg aria-hidden="true" width="18" height="18" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="2">
            <path d="M10 3l8 14H2z M10 8v4 M10 14.5v.5" />
          </svg>
          <span>{warning}</span>
        </p>
      )}
    </>
  );
}

// The side column's first panel - always in the same place, so the map never
// moves: before a room is entered it offers to enter it (or to switch to
// another room the jump could have gone to), afterwards it previews the next
// jump (the room under the pointer, else the first route). Jumping itself is
// one click, on the map or on the button here. While the server builds the
// room, a scanline runs over the panel (is-busy).
export function JumpPanel({
  nodes,
  hp,
  maxHp,
  current,
  needsEnter,
  choices,
  switchChoices,
  focusedId,
  numFloors,
  act,
  canJump,
  disabled,
  onEnter,
  onChoose,
}: {
  // the whole map, for where a route leads, and the player's integrity
  nodes: Record<string, MapNode>;
  hp: number;
  maxHp: number;
  current: MapNode;
  needsEnter: boolean;
  choices: MapNode[];
  switchChoices: MapNode[];
  focusedId: string | null;
  numFloors: number;
  act: number;
  canJump: boolean;
  disabled: boolean;
  onEnter: () => void;
  onChoose: (nodeId: string) => void;
}) {
  if (needsEnter) {
    const room = NODE_STYLE[current.type];
    // in map order, so the row reads like the layer it picks from
    const rooms = [current, ...switchChoices].sort((a, b) => a.id.localeCompare(b.id, "en", { numeric: true }));
    return (
      <section className={`panel jump-panel is-arrived${disabled ? " is-busy" : ""}`}>
        <div className="panel-head">
          <h2 className="panel-title">{switchChoices.length > 0 ? "Jump target" : "Arrived"}</h2>
          <span className="panel-sub">{layerLabel(current.floor, numFloors, act)}</span>
        </div>
        {/* keyed by room: switching slides the new one in */}
        <div key={current.id} className="jump-target is-picked">
          <NodeBadge type={current.type} size={40} />
          <div>
            <b>{room.label}</b>
            <span>{room.blurb}</span>
          </div>
        </div>
        {switchChoices.length > 0 && (
          <div className="jump-options">
            {rooms.map((n) =>
              n.id === current.id ? (
                <span key={n.id} className="is-focused">
                  <NodeBadge type={n.type} size={18} />
                </span>
              ) : (
                <button
                  key={n.id}
                  type="button"
                  className="jump-option"
                  disabled={disabled}
                  aria-label={`Switch to ${NODE_STYLE[n.type].label}`}
                  title={`Switch to ${NODE_STYLE[n.type].label}`}
                  onClick={() => onChoose(n.id)}
                >
                  <NodeBadge type={n.type} size={18} />
                </button>
              ),
            )}
            <em>switch rooms until you enter</em>
          </div>
        )}
        <RouteAhead nodes={nodes} target={current} others={switchChoices} hp={hp} maxHp={maxHp} />
        <button type="button" className="is-primary jump-button" disabled={disabled} onClick={onEnter}>
          {["combat", "elite", "boss"].includes(current.type) ? "Engage" : "Enter"}
        </button>
      </section>
    );
  }

  const target = choices.find((n) => n.id === focusedId) ?? choices[0];
  return (
    <section className={`panel jump-panel${disabled ? " is-busy" : ""}`}>
      <div className="panel-head">
        <h2 className="panel-title">Next jump</h2>
        {target && canJump && <span className="panel-sub">{layerLabel(target.floor, numFloors, act)}</span>}
      </div>
      {target && canJump ? (
        <>
          <div className="jump-target">
            <NodeBadge type={target.type} size={40} />
            <div>
              <b>{NODE_STYLE[target.type].label}</b>
              <span>{NODE_STYLE[target.type].blurb}</span>
            </div>
          </div>
          <div className="jump-options">
            {choices.map((n) => (
              <span key={n.id} className={n.id === target.id ? "is-focused" : undefined}>
                <NodeBadge type={n.type} size={18} />
              </span>
            ))}
            <em>{choices.length === 1 ? "1 route" : `${choices.length} routes`} · click a room to jump</em>
          </div>
          <RouteAhead nodes={nodes} target={target} others={choices} hp={hp} maxHp={maxHp} />
          <button
            type="button"
            className="is-primary jump-button"
            disabled={disabled}
            onClick={() => onChoose(target.id)}
          >
            Initiate jump
          </button>
        </>
      ) : (
        <p className="muted">{canJump ? "No route leads further." : "Clear this layer before you go deeper."}</p>
      )}
    </section>
  );
}
