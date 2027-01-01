import { useSequence } from "../hooks/useSequence";
import {
  useCallback,
  useEffect,
  useImperativeHandle,
  useRef,
  useState,
  type CSSProperties,
  type ReactNode,
  type Ref,
} from "react";
import { intentAttacks, type CardType, type EnemyIntentType, type MirrorKind } from "../api";
import { sfx } from "../audio";
import type { HpExchange } from "../hooks/useHpExchange";
import { useCountUp } from "../hooks/useCountUp";
import { ENEMY_HIT_MS, PLAYER_HIT_MS } from "../hooks/useLagged";
import { PLAYER_HEAL_MS } from "../animationTimings";
import { enemySprite } from "../pixel/enemySprite";
import { FINAL_BOSS_INTENT_X } from "../pixel/finalBoss";
import { ENEMY_X, FLOOR, PLAYER_X, pct } from "../pixel/layout";
import { HIT_STOP_MS, KILL_STOP_MS, type Hero, type PixelScene } from "../pixel/scene";
import { overkill } from "../overkill";
import { describeIntent } from "../readouts";
import { tempoMs } from "../tempo";
import { agiWords, isAgiLine, useTyped } from "../typing";
import { PixelStage } from "./PixelStage";
import { type BodyShape, type Feature } from "./enemyShape";

// The combat arena is a pixel-art scene drawn procedurally on a canvas (see
// pixel/scene.ts): Dr. Chronos at his keyboard in the lab, the rift, and the
// enemy - LLM-generated, so its sprite is built from its stats at runtime.
// Every card type has its own animation there. HTML only sits on top where
// text has to stay crisp: the combat log in the monitor, the enemy's intent,
// damage numbers and the victory prompt.

export interface ArenaEnemy {
  name: string;
  maxHp: number;
  attack: number;
  setting: string;
  // what the enemy looks like: the body's shape and its standout feature.
  // Absent for the enemies that predate these fields, which then draw from
  // their name and the setting as before.
  bodyShape?: BodyShape;
  feature?: Feature;
  // what it does next - shown above its head
  intent: EnemyIntentType;
  intentMin: number;
  intentMax: number;
  intentHits: number;
  intentName: string | null;
  // a mirror's card: what it does (see describeIntent)
  mirrorKind?: MirrorKind | null;
  // the run's final boss (hand-drawn), and the boss phase it is in
  finalBoss?: boolean;
  phase?: number;
}

export interface ArenaStatus {
  block: number;
  armor: number;
  enemyBlock: number;
  turrets: number;
  amplifiers: number;
  fortify: number;
}

// One program line landing (CombatPanel plays a program out line by line,
// from the preview's steps): what it did, and how heavy it was - the share of
// the enemy's HP it took.
export interface ProgramHit {
  dealt: number;
  runs: number;
  block: number;
  heal: number;
  weight: number;
  // an interrupt cut the program off here - or, named, what else stopped
  // the line (a Segfault before it, the enemy's garbage collector)
  cut?: boolean;
  cutBy?: string;
  // the named combo the line completed
  combo?: string | null;
}

// What CombatPanel tells the arena as things happen; HP changes it works out
// itself from `exchange`.
export interface ArenaHandle {
  // a program line ran (or was cut off)
  programHit(hit: ProgramHit): void;
  cancelProgram(): void;
  // Enter was hit on a played card
  cardPlayed(type: CardType, value: number): void;
  // the server answered an end of turn
  enemyTurn(turn: { attacked: boolean; blocked: boolean; braced: boolean; daemon: boolean }): void;
  // the pixel scene itself - the HUD cuts the hero's portrait out of it
  scene(): PixelScene | null;
}

// a blade for an attack, a shield for bracing - and a mark for each boss move
export function IntentIcon({ intent }: { intent: EnemyIntentType }) {
  return (
    <svg viewBox="0 0 20 20" aria-hidden="true" className="intent-icon">
      {intent === "attack" && (
        <>
          <path className="fill" d="M16.8 2.2 17.8 3.2 9.2 11.8 8.2 10.8Z" />
          <path d="M5.6 10.4 9.6 14.4M7.6 12.4 3.4 16.6" />
        </>
      )}
      {intent === "defend" && (
        <path className="fill" d="M10 2.5 L16 5 V9.5 C16 13.5 13.2 16.3 10 17.5 C6.8 16.3 4 13.5 4 9.5 V5 Z" />
      )}
      {intent === "barrage" && <path d="M3 15 8 5M8.5 15 13.5 5M14 15 19 5" />}
      {intent === "charge" && <path className="fill" d="M11.5 1.8 4.5 11h4.6l-1.6 7.2L15.5 9h-4.7Z" />}
      {intent === "overload" && (
        <path
          className="fill"
          d="M10 1.5 12 7.2 18 6.5 13.6 10.6 16.6 16.5 10.8 13.6 7.6 18.5 7.3 12.5 1.8 10.6 7 8.3 5 3Z"
        />
      )}
      {intent === "infect" && (
        <>
          <circle className="fill" cx="10" cy="10" r="2.6" />
          <circle cx="10" cy="4.2" r="2.2" />
          <circle cx="4.9" cy="13" r="2.2" />
          <circle cx="15.1" cy="13" r="2.2" />
        </>
      )}
      {intent === "lock" && (
        <>
          <rect className="fill" x="4.5" y="9" width="11" height="8.5" />
          <path d="M7 9V6.5a3 3 0 0 1 6 0V9" />
        </>
      )}
      {intent === "corrupt" && <path d="M2.5 6h4l2 4h3l2-4h4M2.5 14h4l2-4M11.5 10l2 4h4" />}
      {intent === "mirror" && (
        // two halves of a face, mirrored on a line
        <>
          <path d="M10 2.5v15" />
          <path className="fill" d="M8 5 3.5 10 8 15Z" />
          <path d="M12 5 16.5 10 12 15Z" />
        </>
      )}
      {intent === "refactor" && (
        // two arrows turning back on each other
        <path d="M3 7h12l-3-3M17 13H5l3 3" />
      )}
      {intent === "interrupt" && (
        // a line of code, slashed through
        <path d="M2.5 10h5M12.5 10h5M7 16.5 13 3.5" />
      )}
      {intent === "collect" && (
        // a bin with a line going into it
        <>
          <path d="M5 7h10l-1 10H6Z" />
          <path d="M3.5 7h13M8 4.5h4" />
        </>
      )}
      {intent === "race" && (
        // two lines crossing over each other
        <path d="M3 5h4l6 10h4M3 15h4l6-10h4" />
      )}
      {intent === "leak" && (
        // a drop falling out of a line
        <>
          <path d="M3 5h14" />
          <path className="fill" d="M10 8.5c2.4 3 3.4 4.8 3.4 6.3a3.4 3.4 0 0 1-6.8 0c0-1.5 1-3.3 3.4-6.3Z" />
        </>
      )}
      {intent === "purge" && (
        <>
          <rect x="3.5" y="3.5" width="13" height="13" rx="2" />
          <path d="M7 7 13 13M13 7 7 13" />
        </>
      )}
    </svg>
  );
}

// the top of the enemy's sprite, in logical pixels
function enemyTop(enemy: ArenaEnemy): number {
  const sprite = enemySprite(enemy);
  return FLOOR - sprite.h + sprite.top;
}

// The enemy's telegraphed next move, floating over its head - the first
// thing a turn is planned around, so it is the loudest mark in the scene.
function IntentMarker({ enemy }: { enemy: ArenaEnemy }) {
  const { amount, title } = describeIntent(
    enemy.intent,
    enemy.intentMin,
    enemy.intentMax,
    enemy.intentHits,
    enemy.intentName,
    enemy.mirrorKind,
  );
  const kind = intentAttacks(enemy.intent, enemy.intentHits) ? "is-hit" : "is-guard";
  return (
    <div
      className={`arena-intent ${kind} is-${enemy.intent}`}
      style={{ left: pct.x(enemy.finalBoss ? FINAL_BOSS_INTENT_X : ENEMY_X), top: pct.y(enemyTop(enemy) - 2) }}
      tabIndex={0}
      data-tip-term={enemy.intentName ?? enemy.intent}
      data-tip={title}
      aria-label={title}
    >
      <IntentIcon intent={enemy.intent} />
      <b>{amount}</b>
    </div>
  );
}

// A number a program line put up: damage over the enemy, block or healing
// over Dr. Chronos, the fork/loop multiplier, or the interrupt's cut.
interface ProgramFx {
  id: number;
  // guard: block the enemy raised, over the enemy
  kind: "damage" | "combo" | "block" | "guard" | "heal" | "cut";
  text: string;
  // how many of its kind are up already - they stack instead of overlapping
  stack: number;
  // the share of the enemy's HP a hit took: bigger hits, bigger numbers
  weight?: number;
}

const PROGRAM_FX_MS = 2000;


// A hit of this much damage or more shakes the scene and makes the enemy
// jerk back and blink (PixelScene.heavyHit).
const HEAVY_HIT = 10;

// the sign naming a boss's new phase: its pop-in, its fringe flicker and the
// flash on the scene (all at the combat tempo, see tempo.ts) - and how far
// above the sprite's top edge the sign sits, in logical pixels: clear of the
// intent marker that floats over the enemy's head
const PHASE_SIGN_IN_MS = 280;
const PHASE_SIGN_FRINGE_MS = 800;
const PHASE_FLASH_MS = 120;
const PHASE_SIGN_ABOVE = 26;

// Numbers on Dr. Chronos' side go on his body, like the enemy's on its own:
// over his head they would float up into the HUD plate hanging there.
const PLAYER_FX_TOP = FLOOR - 34;

function ProgramFxPopup({ fx, enemyTop }: { fx: ProgramFx; enemyTop: number }) {
  if (fx.kind === "cut") {
    return <span className="arena-cut">{fx.text}</span>;
  }
  const onEnemy = fx.kind === "damage" || fx.kind === "combo" || fx.kind === "guard";
  // on the enemy's body, clear of the intent marker over its head
  const top = onEnemy ? enemyTop + 14 - (fx.kind === "combo" ? 14 : 0) - fx.stack * 9 : PLAYER_FX_TOP - fx.stack * 9;
  return (
    <span
      className={`arena-popup arena-program-fx is-${fx.kind}${heavyClass(fx.weight)}`}
      style={{ left: pct.x(onEnemy ? ENEMY_X : PLAYER_X), top: pct.y(top), "--w": fx.weight ?? 0 } as CSSProperties}
    >
      {fx.kind === "damage" ? <RollingNumber text={fx.text} /> : fx.text}
    </span>
  );
}

// "-12" or "+5" rolled up from zero, sign kept
function RollingNumber({ text, delayMs = 0 }: { text: string; delayMs?: number }) {
  const match = /^([+-]?)(\d+)$/.exec(text);
  const value = useCountUp(match ? Number(match[2]) : 0, { delayMs, durationMs: 340 });
  return <>{match ? `${match[1]}${value}` : text}</>;
}

// a hit that took a big share of the enemy's HP gets a heavier popup
function heavyClass(weight = 0): string {
  return weight >= 0.25 ? " is-heavy" : weight >= 0.12 ? " is-solid" : "";
}

function DamagePopup({
  side,
  delta,
  top,
  weight = 0,
  stopMs = 0,
}: {
  side: "player" | "enemy";
  delta: number;
  top: number;
  weight?: number;
  // the hit-stop it waits out before it jumps up (CombatArena)
  stopMs?: number;
}) {
  const isHeal = delta > 0;
  const delayMs = side === "player"
    ? tempoMs(isHeal ? PLAYER_HEAL_MS : PLAYER_HIT_MS)
    : isHeal ? 200 : tempoMs(ENEMY_HIT_MS + stopMs);
  return (
    <span
      className={`arena-popup is-${side} ${isHeal ? "is-heal" : "is-damage"}${heavyClass(weight)}`}
      style={
        {
          left: pct.x(side === "player" ? PLAYER_X : ENEMY_X),
          top: pct.y(top),
          "--w": weight,
          animationDelay: `${delayMs}ms`,
        } as CSSProperties
      }
    >
      {/* the enemy's number rolls up as the pulse lands (see .arena-popup) */}
      <RollingNumber
        text={isHeal ? `+${delta}` : `${delta}`}
        delayMs={delayMs}
      />
    </span>
  );
}

// A hit felt on the whole stage: a flash in the colour of the side that took
// it, as strong as the hit was heavy (`weight`, 0..1).
interface Jolt {
  id: number;
  side: "player" | "enemy";
  weight: number;
}

// How long the AGI's newest line hangs over the monitor.
const AGI_BUBBLE_MS = 4000;

function AgiBubbleText({ text }: { text: string }) {
  const shown = useTyped(text);
  return (
    <>
      {text.slice(0, shown)}
      {shown < text.length && <span className="monitor-cursor" />}
    </>
  );
}

// The AGI's newest line as a speech bubble at the monitor, for AGI_BUBBLE_MS.
// Only lines that come in while the arena is up - not the ones a resumed
// fight's log already holds. A newer line replaces it at once. Hidden from
// screen readers: the monitor already announces the newest line.
function AgiBubble({ log }: { log: string[] }) {
  const [firstNew] = useState(log.length);
  // the newest line whose time over the monitor is up
  const [expired, setExpired] = useState(-1);
  let latest = -1;
  for (let i = log.length - 1; i >= firstNew; i--) {
    if (isAgiLine(log[i])) {
      latest = i;
      break;
    }
  }

  useEffect(() => {
    if (latest < 0) return;
    const timer = window.setTimeout(() => setExpired(latest), AGI_BUBBLE_MS);
    return () => window.clearTimeout(timer);
  }, [latest]);

  if (latest < 0 || expired >= latest) return null;
  return (
    <div key={latest} className="arena-agi-bubble" aria-hidden="true">
      <span className="arena-agi-who">AGI</span>
      <AgiBubbleText text={agiWords(log[latest])} />
    </div>
  );
}

export function CombatArena({
  enemy,
  status,
  exchange,
  log,
  typing,
  slain = false,
  onContinue,
  hero = "chronos",
  contextFull = false,
  playerMaxHp = 50,
  programMode = false,
  phaseSign = null,
  children,
  ref,
}: {
  enemy: ArenaEnemy;
  status: ArenaStatus;
  exchange: HpExchange | null;
  log: string[];
  typing: boolean;
  slain?: boolean;
  onContinue?: () => void;
  // who stands at the keyboard, and whether the Vibe-Coder's window is full
  hero?: Hero;
  contextFull?: boolean;
  // scales how hard a hit on Dr. Chronos lands on the stage
  playerMaxHp?: number;
  // program mode puts up the player's block per line itself (programHit)
  programMode?: boolean;
  // a boss entering its next phase: the small sign over its head (and the
  // flash with it). CombatPanel shows it keyed by the phase, so a quick
  // second change replaces the running sign instead of queueing one
  phaseSign?: { phase: number; key: number } | null;
  children?: ReactNode;
  ref?: Ref<ArenaHandle>;
}) {
  const sceneRef = useRef<PixelScene | null>(null);
  const programEffects = useSequence();
  const [programFx, setProgramFx] = useState<ProgramFx[]>([]);
  const fxId = useRef(0);
  const showFx = useCallback((kind: ProgramFx["kind"], text: string, weight?: number) => {
    const id = ++fxId.current;
    setProgramFx((shown) => [
      ...shown,
      { id, kind, text, weight, stack: shown.filter((f) => f.kind === kind).length },
    ]);
    window.setTimeout(() => setProgramFx((shown) => shown.filter((f) => f.id !== id)), PROGRAM_FX_MS);
  }, []);
  const [jolt, setJolt] = useState<Jolt | null>(null);
  const joltId = useRef(0);
  const shake = useCallback((side: Jolt["side"], weight: number) => {
    setJolt({ id: ++joltId.current, side, weight: Math.max(0, Math.min(1, weight)) });
  }, []);
  // whether the hit now landing is the killing blow - read by the hit's own
  // effect below, which runs after this one
  const slainRef = useRef(slain);
  useEffect(() => {
    slainRef.current = slain;
  }, [slain]);
  const onScene = useCallback((scene: PixelScene) => {
    sceneRef.current = scene;
  }, []);
  // the OS's own motion switch, read the way CombatPanel reads it: with it
  // on, the phase flash is not mounted at all - the CSS in alive.css hides
  // it there too, and drops the sign's animation to a hard pop
  const [prefersReducedMotion] = useState(
    () => window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false,
  );

  useEffect(() => {
    sceneRef.current?.setHero(hero);
  }, [hero]);

  useEffect(() => {
    sceneRef.current?.setContextFull(contextFull);
  }, [contextFull]);

  const { name, maxHp, attack, setting, bodyShape, feature, finalBoss, phase = 1 } = enemy;
  useEffect(() => {
    sceneRef.current?.setEnemy({ name, maxHp, attack, setting, bodyShape, feature, finalBoss });
  }, [name, maxHp, attack, setting, bodyShape, feature, finalBoss]);
  useEffect(() => {
    sceneRef.current?.setEnemyPhase(phase);
  }, [phase]);

  const { block, armor, enemyBlock, turrets, amplifiers, fortify } = status;
  useEffect(() => {
    sceneRef.current?.setStatus({ typing, block, armor, enemyBlock, turrets, amplifiers, fortify });
  }, [typing, block, armor, enemyBlock, turrets, amplifiers, fortify]);

  useImperativeHandle(ref, () => ({
    scene: () => sceneRef.current,
    cancelProgram() {
      programEffects.cancel();
      setProgramFx([]);
    },
    programHit(hit) {
      const scene = sceneRef.current;
      if (hit.cut) {
        showFx("cut", hit.cutBy ?? "Interrupt");
        scene?.trigger("enemy_brace");
        return;
      }
      if (hit.combo) {
        const name = hit.combo;
        programEffects.after(tempoMs(ENEMY_HIT_MS), () => {
          showFx("combo", `★ ${name}`);
          sfx.play("rare_reveal");
        });
      }
      if (hit.block > 0) showFx("block", `+${hit.block}`);
      if (hit.heal > 0) showFx("heal", `+${hit.heal}`);
      if (hit.dealt <= 0) return;
      // as the line's pulse comes out of the rift - a heavy one holds the
      // scene still first (hit-stop), and the flash and number wait for it
      const heavy = hit.dealt >= HEAVY_HIT;
      programEffects.after(tempoMs(ENEMY_HIT_MS), () => {
        scene?.trigger("enemy_hurt");
        scene?.impact(hit.weight);
        if (heavy) scene?.heavyHit("enemy");
        sfx.play("impact");
        programEffects.after(heavy ? tempoMs(HIT_STOP_MS) : 0, () => {
          shake("enemy", hit.weight);
          showFx("damage", `-${hit.dealt}`, hit.weight);
          if (hit.runs > 1) showFx("combo", `×${hit.runs}`);
        });
      });
    },
    cardPlayed(type, value) {
      sceneRef.current?.trigger(type, 0, value);
    },
    enemyTurn({ attacked, blocked, braced, daemon }) {
      const scene = sceneRef.current;
      if (!scene) return;
      if (daemon) scene.trigger("daemon");
      if (attacked) scene.trigger(blocked ? "enemy_attack_blocked" : "enemy_attack");
      if (braced) scene.trigger("enemy_brace");
    },
  }));

  // hits land with the animations, like the HP bars (hooks/useLagged) - the
  // scene counts its delays in its own time, which already follows the tempo
  useEffect(() => {
    const scene = sceneRef.current;
    if (!scene || !exchange) return;
    const timers: number[] = [];
    if (exchange.enemyDelta < 0) {
      scene.trigger("enemy_hurt", ENEMY_HIT_MS);
      // the heavier the hit, the harder the stage takes it
      const weight = -exchange.enemyDelta / Math.max(1, maxHp);
      // a heavy hit holds the scene still first (hit-stop) - the killing
      // blow longer - and the stage's flash waits for it
      const heavy = -exchange.enemyDelta >= HEAVY_HIT;
      const stop = slainRef.current ? KILL_STOP_MS : heavy ? HIT_STOP_MS : 0;
      timers.push(
        window.setTimeout(() => {
          scene.impact(weight);
          if (heavy) scene.heavyHit("enemy");
          if (slainRef.current) scene.killingBlow();
          timers.push(window.setTimeout(() => shake("enemy", weight), tempoMs(stop)));
        }, tempoMs(ENEMY_HIT_MS)),
      );
    }
    if (exchange.playerDelta < 0) {
      scene.trigger("player_hurt", PLAYER_HIT_MS);
      const weight = -exchange.playerDelta / Math.max(1, playerMaxHp);
      timers.push(
        window.setTimeout(() => {
          if (-exchange.playerDelta >= HEAVY_HIT) scene.heavyHit("player");
          shake("player", weight * 2);
        }, tempoMs(PLAYER_HIT_MS)),
      );
    }
    if (exchange.playerDelta > 0) scene.trigger("player_healed", PLAYER_HEAL_MS);
    return () => timers.forEach((t) => window.clearTimeout(t));
  }, [exchange, maxHp, playerMaxHp, shake]);

  // Block raised shows as a blue number over whoever raised it - the
  // player's only outside program mode, where each line puts up its own.
  const lastBlock = useRef({ player: status.block, enemy: status.enemyBlock });
  useEffect(() => {
    const before = lastBlock.current;
    lastBlock.current = { player: status.block, enemy: status.enemyBlock };
    if (!programMode && status.block > before.player) showFx("block", `+${status.block - before.player}`);
    if (status.enemyBlock > before.enemy) showFx("guard", `+${status.enemyBlock - before.enemy}`);
  }, [status.block, status.enemyBlock, programMode, showFx]);

  // The enemy comes apart once the killing blow has landed.
  useEffect(() => {
    if (!slain) return;
    // after the killing blow's hit-stop (killingBlow, from the hit's effect)
    sceneRef.current?.trigger("enemy_die", ENEMY_HIT_MS + KILL_STOP_MS + 150);
    sfx.play("enemy_defeated", { delayMs: tempoMs(ENEMY_HIT_MS + KILL_STOP_MS + 150) });
  }, [slain]);

  const top = enemyTop(enemy);
  const enemyHit = exchange && exchange.enemyDelta < 0 ? -exchange.enemyDelta : 0;
  const hitStop = slain && enemyHit > 0 ? KILL_STOP_MS : enemyHit >= HEAVY_HIT ? HIT_STOP_MS : 0;
  const over = slain && enemyHit > 0 ? overkill(log, enemyHit) : 0;

  return (
    <div
      className={`arena-stage${slain && !prefersReducedMotion ? " is-killcam" : ""}`}
      style={{ "--kill-at": `${tempoMs(ENEMY_HIT_MS)}ms` } as CSSProperties}
    >
      <PixelStage onScene={onScene} followTempo combatLighting>
        {!slain && <IntentMarker key={`${enemy.intent}-${enemy.intentMin}-${enemy.intentMax}`} enemy={enemy} />}
        <AgiBubble log={log} />
        {exchange && (
          <div key={exchange.id} className="arena-fx" aria-hidden="true">
            {exchange.enemyDelta !== 0 && (
              <DamagePopup
                side="enemy"
                delta={exchange.enemyDelta}
                top={top - 6}
                weight={-exchange.enemyDelta / Math.max(1, maxHp)}
                stopMs={hitStop}
              />
            )}
            {over > 0 && (
              <span
                className="arena-overkill"
                style={{ left: pct.x(ENEMY_X), top: pct.y(top + 12), animationDelay: `${tempoMs(ENEMY_HIT_MS + hitStop + 150)}ms` } as CSSProperties}
              >
                Overkill +{over}
              </span>
            )}
            {exchange.playerDelta !== 0 && <DamagePopup side="player" delta={exchange.playerDelta} top={PLAYER_FX_TOP} />}
          </div>
        )}
        {programFx.map((fx) => (
          <ProgramFxPopup key={fx.id} fx={fx} enemyTop={top} />
        ))}
        {phaseSign && (
          <div
            key={phaseSign.key}
            className="phase-sign"
            data-text={`Phase ${phaseSign.phase}`}
            role="status"
            aria-live="polite"
            style={
              {
                left: pct.x(ENEMY_X),
                top: pct.y(top - PHASE_SIGN_ABOVE),
                "--sign-ms": `${tempoMs(PHASE_SIGN_IN_MS)}ms`,
                "--fringe-ms": `${tempoMs(PHASE_SIGN_FRINGE_MS)}ms`,
              } as CSSProperties
            }
          >
            Phase {phaseSign.phase}
          </div>
        )}
        {phaseSign && !prefersReducedMotion && (
          <div
            key={phaseSign.key}
            className="arena-phase-flash"
            style={{ "--flash-ms": `${tempoMs(PHASE_FLASH_MS)}ms` } as CSSProperties}
            aria-hidden="true"
          />
        )}
        {children}
        {jolt && (
          <span
            key={jolt.id}
            className={`arena-jolt is-${jolt.side}`}
            style={{ "--w": jolt.weight } as CSSProperties}
            aria-hidden="true"
          />
        )}
        {slain && <span className="arena-terminated" aria-hidden="true" />}
        {slain && (
          <div className="arena-victory">
            <span className="arena-victory-title" data-text="Process terminated">
              Process terminated
            </span>
            <span className="arena-victory-sub">{enemy.name} deleted</span>
            <button
              type="button"
              className="is-primary arena-continue"
              onClick={() => {
                sfx.play("click");
                onContinue?.();
              }}
            >
              Continue
            </button>
          </div>
        )}
      </PixelStage>
    </div>
  );
}
