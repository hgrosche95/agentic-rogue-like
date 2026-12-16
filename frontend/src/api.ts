// Types mirror the Pydantic response models in src/agentic_rogue_like/api.py -
// keep the two in sync by hand for now, there's no shared schema generation yet.

import { type BodyShape, type Feature } from "./components/enemyShape";

export const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000";

export type RunStatus = "ongoing" | "victory" | "defeat";
export type NodeType = "combat" | "elite" | "event" | "shop" | "rest" | "boss";
export type CardType =
  | "attack"
  | "block"
  | "heal"
  | "final_strike"
  | "draw"
  | "retrieve"
  | "restore"
  | "reboot"
  | "amplifier"
  | "armor"
  | "draw_bonus"
  | "damage_boost"
  | "turret"
  | "fortify"
  // the Vibe-Coder's cards
  | "compact"
  | "free_play"
  | "chain"
  | "token_regen"
  | "safeguard"
  | "opener"
  // bridges between play styles
  | "quarantine"
  | "recycle"
  // junk an enemy's corrupt move shuffles in
  | "glitch"
  // control flow - program mode only
  | "fork"
  | "loop"
  | "if_wounded"
  // the Vibe-Coder's control flow
  | "pipe"
  | "batch"
  // registers and exceptions
  | "try_catch"
  | "buffer"
  | "flush"
  | "guard"
  | "goto";

export const PERMANENT_CARD_TYPES: readonly CardType[] = [
  "amplifier",
  "armor",
  "draw_bonus",
  "damage_boost",
  "turret",
  "fortify",
  "chain",
  "token_regen",
  "safeguard",
  "opener",
  "quarantine",
  "recycle",
];

// Program mode: what queues into the program instead of resolving on the
// spot (combat.QUEUED_TYPES), and the control flow among it.
export const CONTROL_FLOW_TYPES: readonly CardType[] = [
  "fork",
  "loop",
  "if_wounded",
  "pipe",
  "batch",
  "try_catch",
  "buffer",
  "flush",
  "guard",
  "goto",
];
export const QUEUED_TYPES: readonly CardType[] = [
  "attack",
  "block",
  "heal",
  "final_strike",
  // Undo, Rollback: run as a line, they fetch back what ran before them
  "retrieve",
  ...CONTROL_FLOW_TYPES,
];

export type Rarity = "starter" | "common" | "uncommon" | "rare";

export interface Card {
  id: string;
  name: string;
  type: CardType;
  value: number;
  description: string;
  rarity: Rarity;
  // one-shot: banished for the rest of the fight after it is played
  exhaust: boolean;
  // hand cards it banishes when played - the player picks them (Banish)
  banish: number;
  // attacks only: the damage is dealt this many times
  hits: number;
  // scaling attacks: the bonus per permanent / graveyard / banished card
  scale_value: number;
  // a status it puts on the enemy, and how much (stacks or turns)
  applies: Status | null;
  applies_amount: number;
  // reworked once at a safehouse - its name carries a "+"
  upgraded: boolean;
  // what it takes from a context window - only the Vibe-Coder has one
  token_cost: number;
  // program mode: the program ends after its line (Segfault)
  halts: boolean;
  // on offer (reward, black market): how it fits the deck (fit.py)
  fit?: CardFit | null;
}

// fit.CardFit: the hint under a card on offer - it fits a style the deck
// has, grows with one (scales off it), or feeds none of them yet.
export interface CardFit {
  kind: "fits" | "grows" | "new";
  style: PlayStyle | null;
  label: string;
  detail: string;
}

// Who a run is played as - see characters.py.
export type Character = "chronos" | "vibe_coder";

export interface CharacterView {
  id: Character;
  name: string;
  title: string;
  description: string;
  hp: number;
  // tokens per context window, null for characters without one
  token_limit: number | null;
}

// A passive bonus for the rest of the run. Only the text is shown - the
// numbers behind it are applied server-side (see artifacts.py).
export interface Artifact {
  id: string;
  name: string;
  description: string;
  // program mode: the line (1-based) whose card runs upgraded - 0 if none
  hot_path: number;
  // the effects that work every Nth turn only (models.Artifact, artifactTimers.ts)
  extra_draw?: number;
  extra_draw_every?: number;
  turn_block?: number;
  turn_block_every?: number;
  tail_call?: number;
  tail_call_every?: number;
}

export interface PlayerState {
  character: Character;
  hp: number;
  max_hp: number;
  attack: number;
  gold: number;
  artifacts: Artifact[];
  deck: Card[];
  // the scripts carried (consumables.py), at most MAX_SCRIPTS - absent in
  // runs from before they existed
  consumables?: Consumable[];
}

// models.ConsumableKind / Consumable: a one-use script, run in a fight on
// the player's own turn - no slot, no tokens (consumables.py).
export type ConsumableKind = "heal" | "block" | "draw" | "damage" | "purge";

export interface Consumable {
  kind: ConsumableKind;
  name: string;
  description: string;
}

// models.MAX_CONSUMABLES: how many scripts the bag holds
export const MAX_SCRIPTS = 3;

export interface MapNode {
  id: string;
  floor: number;
  type: NodeType;
  connections: string[];
  visited: boolean;
}

export interface EventOptionView {
  index: number;
  label: string;
  // what it does in game terms, e.g. "+50 gold, -6 HP" - the price is visible up front
  effects: string;
}

export interface PendingEventView {
  description: string;
  options: EventOptionView[];
}

export interface HandCardView extends Card {
  hand_index: number;
  // what the card comes out with in each field slot (damage per hit, block,
  // healing) - null for occupied slots and cards without such a number
  preview: (number | null)[];
  // playing it now would push past the context window - it may hallucinate
  overflows: boolean;
  // HP playing it costs in the final fight (OMEGA's tax, its toll on the AGI's card)
  toll: number;
  // program mode, per line it could go into: what every line would then come
  // out with (combat.program_what_if) - null where it can't go
  what_if: ((number | null)[] | null)[];
}

// attack/defend for every enemy, the rest only for bosses
export type EnemyIntentType =
  | "attack"
  | "defend"
  | "barrage"
  | "charge"
  | "overload"
  | "purge"
  | "infect"
  | "lock"
  | "corrupt"
  // program mode: cuts the program off after a few lines
  | "interrupt"
  // program mode, bosses: the program runs right to left
  | "refactor"
  // program mode: the last line is thrown away unrun
  | "collect"
  // program mode: the first two lines to run swap places
  | "race"
  // program mode: the first line to run stays locked next turn
  | "leak"
  // the final boss: replays the action card you played last turn
  | "mirror";

// What a mirrored card does (combat.MirrorCopy): an attack card hits with its
// own damage, a block card shields the boss, a heal heals it, "other" is a
// plain attack.
export type MirrorKind = "attack" | "block" | "heal" | "other";

// How the player plays, read from their chosen cards - see style.py.
export type PlayStyle = "permanents" | "graveyard" | "one_shot" | "aggro" | "turtle" | "malware" | "program";

// Lasting effects on either side of a fight - see models.Status.
export type Status = "malware" | "exposed" | "throttled";

// intents that hit the player
export const ATTACKING_INTENTS: EnemyIntentType[] = [
  "attack",
  "barrage",
  "overload",
  "purge",
  "infect",
  "lock",
  "corrupt",
  "interrupt",
  "refactor",
  "collect",
  "race",
  "leak",
];

// Whether the enemy's next move hits the player - a mirror only when the card
// it replays does (a mirrored block or heal has no hits).
export function intentAttacks(intent: EnemyIntentType, hits: number): boolean {
  return intent === "mirror" ? hits > 0 : ATTACKING_INTENTS.includes(intent);
}

// api.ChallengeView: the AGI's test for this fight (combat.Challenge) -
// status "open" while it runs, "met" or "failed" once settled
export interface ChallengeView {
  text: string;
  progress: string;
  status: "open" | "met" | "failed";
  reward: number;
}

export interface PendingCombatView {
  enemy_name: string;
  // one line of flavor text, may be empty
  enemy_description: string;
  // the line it opens the fight with ("" if none), and a boss's line for
  // each phase from the second on
  enemy_taunt: string;
  // what the enemy looks like (BodyShape / Feature), null if unknown
  enemy_body_shape?: BodyShape | null;
  enemy_feature?: Feature | null;
  // last run's killer, back for revenge - the enemy plate badges it
  enemy_nemesis?: boolean;
  enemy_phase_taunts: string[];
  enemy_attack_name: string;
  // the base attack stat - what the enemy's look is built from
  enemy_attack: number;
  enemy_hp: number;
  enemy_max_hp: number;
  enemy_block: number;
  enemy_intent: EnemyIntentType;
  // program mode: an interrupt lets this many queued lines run, else null
  enemy_interrupt_after: number | null;
  // the move's own name if its move set gave it one, else null
  enemy_intent_name: string | null;
  enemy_intent_value: number;
  // a mirror's card: what it does (its name is enemy_intent_name), else null
  enemy_mirror_kind?: MirrorKind | null;
  // the AGI's test for this fight, if it set one
  challenge?: ChallengeView | null;
  // one hit's range and the number of hits, and what of all of them gets
  // through block and armor if the turn ended now (both 0 while the enemy
  // isn't attacking). For block-raising intents min = max = the block and
  // hits = 0.
  enemy_intent_min: number;
  enemy_intent_max: number;
  enemy_intent_hits: number;
  incoming_min: number;
  incoming_max: number;
  // boss fights: phase 2 starts at half HP, phase 3 (later acts) at a
  // quarter - each adds strength
  boss: boolean;
  enemy_phase: number;
  enemy_phases: number;
  // the final boss: the law it rewrote (from phase 3 on), the style it answers
  omega_law: string | null;
  omega_style: string | null;
  enemy_strength: number;
  // the run's final boss, the AGI itself - drawn with its own sprite
  final_boss: boolean;
  // elites: their affix and what it does, else null; whether rage is on
  enemy_affix: "armored" | "regenerating" | "enraged" | "thorny" | null;
  enemy_affix_description: string | null;
  enemy_enraged: boolean;
  // statuses on either side and their stacks / turns left
  enemy_status: Partial<Record<Status, number>>;
  player_status: Partial<Record<Status, number>>;
  // field slots an enemy's lock has shut for this turn
  locked_slots: number[];
  hand: HandCardView[];
  field: (Card | null)[];
  // per field slot: taking it back banishes it (it has run since an earlier
  // turn) instead of returning it to the hand
  field_uninstalls: boolean[];
  // the piles' cards by name: Graveyard and Banished in order (latest last), the
  // Source pile sorted
  draw_names: string[];
  discard_names: string[];
  banished_names: string[];
  // the cards themselves, for a look into a pile (same order)
  draw_cards: Card[];
  discard_cards: Card[];
  banished_cards: Card[];
  player_block: number;
  armor: number;
  max_hand_size: number;
  draw_count: number;
  discard_count: number;
  banished_count: number;
  // the character's context window - null (and 0s) for characters without one
  token_limit: number | null;
  tokens_used: number;
  // used tokens freed at the end of the turn
  token_regen: number;
  // the player's turn in this fight, from 1
  turn: number;
  // Program mode: queued actions per line (may be longer than `field`),
  // which of them will hallucinate, and where the fight will stand once the
  // program has run. Null / empty in a classic run.
  program_mode: boolean;
  program: (Card | null)[];
  program_glitched: boolean[];
  program_preview: ProgramPreview | null;
}

export interface ProgramPreview {
  enemy_hp: number;
  enemy_block: number;
  player_hp: number;
  player_block: number;
  // line by line, in the order they run
  steps: ProgramStep[];
}

// What one queued line does when the program runs (the backend's
// combat.ProgramStep): ran, cut by an interrupt, or skipped (enemy down).
export interface ProgramStep {
  slot: number;
  name: string;
  type: CardType;
  outcome: "ran" | "cut" | "collected" | "skipped";
  // how often its action ran - a fork's target twice, a loop its repeats
  runs: number;
  damage: number;
  dealt: number;
  block: number;
  heal: number;
  hurt: number;
  enemy_hp: number;
  enemy_block: number;
  // the named combo it completed (combat.COMBOS)
  combo: string | null;
  // a retrieve line (Undo): the cards it fetched back to the hand
  retrieved: string[];
  // attacks and blocks: how its first run reaches its number, e.g.
  // "3 +2 ATK +7 first = 12" (combat.action_formula)
  formula: string | null;
}

export interface ShopCard {
  card: Card;
  price: number;
  sold: boolean;
}

export interface ShopArtifact {
  artifact: Artifact;
  price: number;
  sold: boolean;
}

// api.ShopScriptView: a script on offer, its effect flattened in
export interface ShopScript {
  name: string;
  kind: ConsumableKind;
  description: string;
  price: number;
  sold: boolean;
}

// What a black market room sells, until the player leaves it.
// A safehouse: heal, upgrade a card, or remove one - one of the three.
export interface RestUpgrade {
  deck_index: number;
  card: Card;
  upgraded: Card;
}

export interface RestView {
  heal_amount: number;
  upgrades: RestUpgrade[];
  can_remove: boolean;
  min_deck_size: number;
}

export interface ShopView {
  cards: ShopCard[];
  artifacts: ShopArtifact[];
  scripts?: ShopScript[];
  // removing one card from the deck: once per shop, pricier every time
  removal_price: number;
  removal_used: boolean;
  min_deck_size: number;
}

export interface RunView {
  run_id: string;
  // The run's seed, added to the view so the end screen can offer to copy it
  // and replay the same run. models.RunState.seed is a required int and
  // RunView.seed follows it (api.py), so a current server always sends one;
  // the type stays nullable here for a server that predates the field, whose
  // answer has none - the end screen then leaves the "Copy seed" button out
  // rather than copying `undefined`.
  seed: number | null;
  status: RunStatus;
  act: number;
  num_acts: number;
  floor: number;
  setting: string;
  player: PlayerState;
  history: string[];
  current_node: MapNode;
  node_resolved: boolean;
  available_choices: MapNode[];
  // until the room just jumped into is entered: the other rooms that jump
  // could have gone to - chooseNextNode switches to one of them
  switch_choices: MapNode[];
  pending_event: PendingEventView | null;
  pending_combat: PendingCombatView | null;
  card_reward: Card[] | null;
  artifact_offer: Artifact[] | null;
  // program mode for the whole run - card texts read differently there
  program_mode: boolean;
  // how hard the run is, MIN_DIFFICULTY (story) to MAX_DIFFICULTY (absent in older answers)
  difficulty?: number;
  // the start of the run: a kit, then the AGI's deal
  kit_offer: StarterKit[] | null;
  agi_deals: AgiDeal[] | null;
  shop: ShopView | null;
  rest: RestView | null;
  // what the AGI has read from the cards the player chose
  play_style: PlayStyle | null;
  style_counts: Partial<Record<PlayStyle, number>>;
  nodes: Record<string, MapNode>;
  // the run in numbers as it stands right now (models.RunStats, kept by
  // stats.py) - live in every response, so fights_won / turns / damage /
  // defeated / killed_by can be shown mid-run, not only on the end screen
  stats: RunStats;
  // once the run is over (victory or defeat): the run in numbers
  summary: RunSummary | null;
}

// The best stretch of damage: one program run in program mode, one turn's
// cards in classic play (`runs`: actions run, or cards played).
export interface Combo {
  damage: number;
  runs: number;
  cards: string[];
}

// The run in numbers, kept as it went (the backend's stats.py).
export interface RunSummary {
  // null for a run started before the server kept stats
  duration_seconds: number | null;
  fights_won: number;
  elites_defeated: number;
  bosses_defeated: number;
  turns: number;
  damage_dealt: number;
  damage_taken: number;
  biggest_hit: number;
  best_combo: Combo | null;
  cards_played: number;
  // the card played most, and how often
  mvp_card: Card | null;
  mvp_plays: number;
  cards_added: number;
  cards_removed: number;
  cards_upgraded: number;
  credits_earned: number;
  credits_spent: number;
  artifacts_collected: number;
  // a defeat: the enemy, and the move (or Malware, Thorns, ...) that took the last HP
  killed_by: KillingBlow | null;
}

// models.NemesisSpec: what the client keeps of last run's killer and sends
// with the next new run, to return as the first elite of act 1. The moves
// stay as the server sent them - the client never builds or changes one.
export interface NemesisSpec {
  name: string;
  description: string;
  attack_name: string;
  moves: Record<string, unknown>[];
  body_shape?: BodyShape | null;
  feature?: Feature | null;
}

// models.KillingBlow. HP and attack let the end screen draw the killer as it
// stood in the fight (they are 0 for a run from before the stats were kept).
export interface KillingBlow {
  enemy: string;
  move: string;
  enemy_max_hp: number;
  enemy_attack: number;
  final_boss: boolean;
  // what kind of blow it was (combat.KILL_CAUSES: attack, barrage, overload,
  // mirror, malware, self) and the damage it did - absent in older answers
  cause?: string;
  hit?: number;
  // the killer as it can come back next run (nemesis.ts) - null for the
  // final boss and for runs from before the nemesis existed
  nemesis?: NemesisSpec | null;
}

// models.DefeatedEnemy: an enemy the run beat, the tier it was fought at
// (stats.TIERS: "early", "mid", "elite", "boss") and its act.
export interface DefeatedEnemy {
  name: string;
  tier: string;
  act: number;
  // the run's last boss, drawn hand-made (an act's boss is a "boss" tier too)
  final_boss?: boolean;
}

// models.RunStats: what the run collected as it went (stats.py). `seen_deck`
// and `seen_gold` are left out - they are the ledger note_changes compares
// the deck and the credits against, and mean nothing to the client. The other
// fields the model carries (timestamps, combo, deck deltas, credits) are not
// read here either, so they are left out too.
export interface RunStats {
  fights_won: number;
  elites_defeated: number;
  bosses_defeated: number;
  turns: number;
  damage_dealt: number;
  damage_taken: number;
  biggest_hit: number;
  cards_played: number;
  // plays per card name - the end screen ranks the three most-played off this
  play_counts: Record<string, number>;
  // the card played most: models.RunStats keeps the Card itself (mvp_card:
  // Card | None), and api.py's RunView puts that very model in `stats`
  // unconverted - so the wire shape here is the Card, not a bare name. (The
  // summary's mvp_card is the other thing: RunSummaryView rebuilds it as a
  // CardView and adds mvp_plays, which the model has no room for.)
  mvp_card: Card | null;
  defeated: DefeatedEnemy[];
  killed_by: KillingBlow | null;
}

// Runs only live in the API's memory (sessions.py): a restart or an idle
// timeout loses them, and every request for that run answers 404.
export class RunLostError extends Error {
  constructor() {
    super("The server lost this run (it was restarted or idle too long). Start a new one.");
  }
}

// One of the starter kits (starts.py): two cards of one strategy that
// replace basic cards.
export interface StarterKit {
  id: string;
  name: string;
  blurb: string;
  cards: Card[];
  // the kit a first run suggests (absent in older answers)
  recommended?: boolean;
}

// One of the AGI's opening deals; `cards` is what taking it adds to the deck,
// `mentions` every card its description names (an upgrade as it will be).
export interface AgiDeal {
  // "forged": mid-run, a card the AGI compiled for the player's style (forge.py)
  kind: "strip" | "mutate" | "forbidden" | "trojan" | "hotfix" | "bribe" | "forged";
  name: string;
  description: string;
  cards: Card[];
  mentions: Card[];
  // a forged deal's own opening lines, empty for the opening offer
  greeting: string;
  pitch: string;
}

// The server's answer never arrived (or the network dropped it). The move
// itself may well have gone through, so the caller re-reads the run (getRun)
// instead of trusting its own state - without this the game waited forever.
export class RequestLostError extends Error {
  constructor(what: string) {
    super(`${what} got no answer - the game re-synced with the server.`);
  }
}

// Most moves answer in well under a second; creating a run and entering a
// room may wait on the encounter agent (up to three LLM calls) and a cold start.
const TIMEOUT_MS = 20_000;
const SLOW_TIMEOUT_MS = 90_000;

async function request<T>(path: string, init?: RequestInit, timeoutMs = TIMEOUT_MS): Promise<T> {
  const what = `${init?.method ?? "GET"} ${path}`;
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      headers: { "Content-Type": "application/json" },
      ...init,
      signal: AbortSignal.timeout(timeoutMs),
    });
  } catch (err) {
    // a timeout, or the connection failing outright (fetch's TypeError)
    if (err instanceof TypeError || (err instanceof DOMException && err.name === "TimeoutError")) {
      throw new RequestLostError(what);
    }
    throw err;
  }
  if (!response.ok) {
    const body = await response.text();
    if (response.status === 404 && path.startsWith("/runs/") && body.includes("run not found")) {
      throw new RunLostError();
    }
    throw new Error(`${what} failed: ${response.status} ${body}`);
  }
  return response.json() as Promise<T>;
}

export function ping(): Promise<{ status: string }> {
  return request<{ status: string }>("/health");
}

export function listSettings(): Promise<string[]> {
  return request<string[]>("/settings");
}

export function listCharacters(): Promise<CharacterView[]> {
  return request<CharacterView[]>("/characters");
}

export function getRun(runId: string): Promise<RunView> {
  return request<RunView>(`/runs/${runId}`);
}

// The AGI's verdict on a finished run (agent/verdict.py). A run still underway
// answers 409, and the text is only made on the first call - the end screen
// treats 409 (and every other failure bar the 404) as "no verdict", so the
// caller catches instead of showing an error screen.
export function getVerdict(runId: string): Promise<{ verdict: string }> {
  // with the agent gate on this is one model call (verdict.generate_verdict),
  // which can take as long as the encounter agent's waits
  return request<{ verdict: string }>(`/runs/${runId}/verdict`, undefined, SLOW_TIMEOUT_MS);
}

export function createRun(
  setting: string,
  character: Character,
  programMode = false,
  seed?: number,
  nemesis?: NemesisSpec | null,
  difficulty = 0,
  firstRun = false,
): Promise<RunView> {
  return request<RunView>("/runs", {
    method: "POST",
    body: JSON.stringify({
      seed: seed ?? null,
      setting,
      character,
      program_mode: programMode,
      nemesis: nemesis ?? null,
      difficulty,
      first_run: firstRun,
    }),
  }, SLOW_TIMEOUT_MS);
}

export function resolveCurrentNode(runId: string): Promise<RunView> {
  return request<RunView>(`/runs/${runId}/resolve`, { method: "POST" }, SLOW_TIMEOUT_MS);
}

export function chooseEventOption(runId: string, optionIndex: number): Promise<RunView> {
  return request<RunView>(`/runs/${runId}/event-choice`, {
    method: "POST",
    body: JSON.stringify({ option_index: optionIndex }),
  });
}

export function chooseNextNode(runId: string, nodeId: string): Promise<RunView> {
  return request<RunView>(`/runs/${runId}/choose-node`, {
    method: "POST",
    body: JSON.stringify({ node_id: nodeId }),
  });
}

export function chooseCardReward(runId: string, cardIndex: number | null): Promise<RunView> {
  return request<RunView>(`/runs/${runId}/card-reward`, {
    method: "POST",
    body: JSON.stringify({ card_index: cardIndex }),
  });
}

export function chooseKit(runId: string, kitIndex: number): Promise<RunView> {
  return request<RunView>(`/runs/${runId}/kit`, {
    method: "POST",
    body: JSON.stringify({ kit_index: kitIndex }),
  });
}

// null turns every deal down
export function chooseDeal(runId: string, dealIndex: number | null): Promise<RunView> {
  return request<RunView>(`/runs/${runId}/agi-deal`, {
    method: "POST",
    body: JSON.stringify({ deal_index: dealIndex }),
  });
}

export function chooseArtifact(runId: string, artifactIndex: number): Promise<RunView> {
  return request<RunView>(`/runs/${runId}/artifact`, {
    method: "POST",
    body: JSON.stringify({ artifact_index: artifactIndex }),
  });
}

export function buyShopCard(runId: string, index: number): Promise<RunView> {
  return request<RunView>(`/runs/${runId}/shop/buy-card`, {
    method: "POST",
    body: JSON.stringify({ index }),
  });
}

export function buyShopArtifact(runId: string, index: number): Promise<RunView> {
  return request<RunView>(`/runs/${runId}/shop/buy-artifact`, {
    method: "POST",
    body: JSON.stringify({ index }),
  });
}

// `index` is the script's place in the shop's offer (shop.scripts)
export function buyShopScript(runId: string, index: number): Promise<RunView> {
  return request<RunView>(`/runs/${runId}/shop/buy-script`, {
    method: "POST",
    body: JSON.stringify({ index }),
  });
}

// Run a carried script in the fight - `index` is its place in
// player.consumables. 409 outside a fight.
export function runScript(runId: string, index: number): Promise<RunView> {
  return request<RunView>(`/runs/${runId}/combat/use-item`, {
    method: "POST",
    body: JSON.stringify({ index }),
  });
}

// `index` is the card's position in the deck (player.deck)
export function removeShopCard(runId: string, index: number): Promise<RunView> {
  return request<RunView>(`/runs/${runId}/shop/remove-card`, {
    method: "POST",
    body: JSON.stringify({ index }),
  });
}

export function leaveShop(runId: string): Promise<RunView> {
  return request<RunView>(`/runs/${runId}/shop/leave`, { method: "POST" });
}

export function restHeal(runId: string): Promise<RunView> {
  return request<RunView>(`/runs/${runId}/rest/heal`, { method: "POST" });
}

export function restUpgrade(runId: string, index: number): Promise<RunView> {
  return request<RunView>(`/runs/${runId}/rest/upgrade`, {
    method: "POST",
    body: JSON.stringify({ index }),
  });
}

export function restRemove(runId: string, index: number): Promise<RunView> {
  return request<RunView>(`/runs/${runId}/rest/remove`, {
    method: "POST",
    body: JSON.stringify({ index }),
  });
}

// `banishIndices`: the hand cards a banishing card (Banish) takes - exactly
// banishCount of them (program.ts).
export function playCard(
  runId: string,
  handIndex: number,
  slotIndex: number,
  banishIndices: number[] = [],
): Promise<RunView> {
  return request<RunView>(`/runs/${runId}/combat/play-card`, {
    method: "POST",
    body: JSON.stringify({ hand_index: handIndex, slot_index: slotIndex, banish_indices: banishIndices }),
  });
}

export function endCombatTurn(runId: string, discardIndices: number[] = []): Promise<RunView> {
  return request<RunView>(`/runs/${runId}/combat/end-turn`, {
    method: "POST",
    body: JSON.stringify({ discard_indices: discardIndices }),
  });
}

// Take a card off the field back into the hand: a queued line ("program") or
// a permanent ("field": its slot, or its place in the background).
export function takeBack(runId: string, zone: "program" | "field", index: number): Promise<RunView> {
  return request<RunView>(`/runs/${runId}/combat/take-back`, {
    method: "POST",
    body: JSON.stringify({ zone, index }),
  });
}

// Program mode: move a queued action to another line (swaps with what waits there).
export function moveQueued(runId: string, fromSlot: number, toSlot: number): Promise<RunView> {
  return request<RunView>(`/runs/${runId}/combat/move-queued`, {
    method: "POST",
    body: JSON.stringify({ from_slot: fromSlot, to_slot: toSlot }),
  });
}
