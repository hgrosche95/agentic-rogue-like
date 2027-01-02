import { useRunAction, type ActionAnimation } from "./hooks/useRunAction";
import { useCallback, useEffect, useMemo, useState, type CSSProperties } from "react";
import "./App.css";
import "@fontsource/orbitron/500.css";
import "@fontsource/orbitron/700.css";
import "@fontsource/rajdhani/500.css";
import "@fontsource/rajdhani/600.css";
import "@fontsource/rajdhani/700.css";
// Self-hosted like the two above, not from Google Fonts: no render-blocking
// stylesheet from another host, and the files ride the long asset cache.
import "@fontsource/silkscreen/400.css";
import "@fontsource/silkscreen/700.css";
import "@fontsource/pixelify-sans/400.css";
import "@fontsource/pixelify-sans/500.css";
import "@fontsource/pixelify-sans/600.css";
import "@fontsource/pixelify-sans/700.css";
import "./neon.css";
import "./flair.css";
import "./juice.css";
import "./sockets.css";
import "./faces.css";
import "./table.css";
import "./cardread.css";
import "./alive.css";
import "./nemesis.css";
import "./challenge.css";
import "./scripts.css";
import "./phone.css";
import "./console.css";
import "./tradingCards.css";
import "./rooms.css";
import "./title.css";
import {
  buyShopArtifact,
  buyShopScript,
  runScript,
  removeShopCard,
  buyShopCard,
  chooseArtifact,
  chooseCardReward,
  chooseDeal,
  chooseEventOption,
  chooseKit,
  chooseNextNode,
  createRun,
  moveQueued,
  takeBack,
  endCombatTurn,
  leaveShop,
  listCharacters,
  listSettings,
  ping,
  getRun,
  playCard,
  resolveCurrentNode,
  restHeal,
  restRemove,
  restUpgrade,
  RequestLostError,
  RunLostError,
  type Character,
  type CharacterView,
  type ChallengeView,
  type PendingCombatView,
  type RunView,
} from "./api";
import { FALLBACK_CHARACTERS, ShowTokensContext } from "./characters";
import { music, sfx, type Mood } from "./audio";
import { AgiPanel } from "./components/AgiPanel";
import { ArtifactBar } from "./components/ArtifactBar";
import { ArtifactScreen } from "./components/ArtifactScreen";
import { AudioControls } from "./components/AudioControls";
import { CharacterPicker } from "./components/CharacterPicker";
import { CombatPanel } from "./components/CombatPanel";
import { DeckButton, DeckView } from "./components/DeckView";
import { DungeonMap } from "./components/DungeonMap";
import { EndScreen } from "./components/EndScreen";
import { EventPrompt } from "./components/EventPrompt";
import { EventResult } from "./components/EventResult";
import { eventOutcome, type EventOutcome } from "./eventOutcome";
import { HistoryLog } from "./components/HistoryLog";
import { IntroScreen } from "./components/IntroScreen";
import { LoadingIndicator } from "./components/LoadingIndicator";
import { TopBar } from "./components/PlayerStats";
import { JumpPanel } from "./components/JumpPanel";
import { ScreenWipe } from "./components/ScreenWipe";
import { CloseButton, Overlay } from "./components/Overlay";
import { OverlayStage } from "./components/OverlayStage";
import { RUN_ID_KEY } from "./errors";
import { hasSeenTutorial } from "./tutorial";
import { layerLabel, numFloorsOf } from "./layers";
import { ProgramModeContext } from "./program";
import { RestScreen } from "./components/RestScreen";
import { RewardScreen } from "./components/RewardScreen";
import { ModePicker } from "./components/ModePicker";
import { DifficultyPicker } from "./components/DifficultyPicker";
import { rememberDifficulty, STORY_DIFFICULTY, storedDifficulty } from "./difficulty";
import { SettingPicker } from "./components/SettingPicker";
import { DealScreen, KitScreen } from "./components/StartScreens";
import { FirstTimeHints } from "./components/FirstTimeHints";
import { ShopScreen } from "./components/ShopScreen";
import { TitleBackdrop } from "./components/TitleBackdrop";
import { Tooltips } from "./components/RichText";
import { BestiaryButton, BestiaryView } from "./components/Bestiary";
import { noteEncounter, noteOutcome } from "./bestiary";
import { NemesisHint } from "./components/NemesisHint";
import { ScriptSlots } from "./components/ScriptSlots";
import { clearNemesis, loadNemesis, saveNemesis } from "./nemesis";

const FALLBACK_SETTINGS = ["dungeon"];
const INTRO_SEEN_KEY = "agentic-rogue-like:intro-seen";

// well under the container app's 300 s scale-down cooldown
const KEEP_ALIVE_MS = 2 * 60 * 1000;
const KEEP_ALIVE_IDLE_MS = 30 * 60 * 1000;

// The intro plays once per browser; storage can be blocked (private mode),
// and then it simply plays again next time.
function hasSeenIntro(): boolean {
  try {
    return localStorage.getItem(INTRO_SEEN_KEY) === "1";
  } catch {
    return false;
  }
}

// The run in progress (RUN_ID_KEY), so a reload - or a stuck screen - picks
// it up again instead of starting over, as long as the API still has it.
function storedRunId(): string | null {
  try {
    return localStorage.getItem(RUN_ID_KEY);
  } catch {
    return null;
  }
}

function storeRunId(runId: string | null) {
  try {
    if (runId === null) localStorage.removeItem(RUN_ID_KEY);
    else localStorage.setItem(RUN_ID_KEY, runId);
  } catch {
    // Nothing to do - a reload then starts on the title screen.
  }
}

function rememberIntroSeen() {
  try {
    localStorage.setItem(INTRO_SEEN_KEY, "1");
  } catch {
    // Nothing to do - see hasSeenIntro.
  }
}

function App() {
  const [run, setRun] = useState<RunView | null>(null);
  const [loadingLabel, setLoadingLabel] = useState("Loading...");
  const [error, setError] = useState<string | null>(null);
  const [settings, setSettings] = useState<string[]>(FALLBACK_SETTINGS);
  const [selectedSetting, setSelectedSetting] = useState(FALLBACK_SETTINGS[0]);
  const [characters, setCharacters] = useState<CharacterView[]>(FALLBACK_CHARACTERS);
  const [selectedCharacter, setSelectedCharacter] = useState<Character>("chronos");
  // First runs start with a suggested kit and folded mode and difficulty settings.
  const [isFirstRun] = useState(() => !hasSeenTutorial("classic") && !hasSeenTutorial("program"));
  const [isCustomizing, setIsCustomizing] = useState(!isFirstRun);
  // program mode is the game's own idea - it starts selected once a first
  // fight has been played; a newcomer starts on the plainer classic table
  const [programMode, setProgramMode] = useState(!isFirstRun);
  const [difficulty, setDifficulty] = useState(storedDifficulty);
  const [isMapOpen, setIsMapOpen] = useState(false);
  // Hovering a room on the map previews it in the next-jump panel.
  const [focusedJump, setFocusedJump] = useState<string | null>(null);
  const [isDeckOpen, setIsDeckOpen] = useState(false);
  const [isBestiaryOpen, setIsBestiaryOpen] = useState(false);
  const [isIntroOpen, setIsIntroOpen] = useState(() => !hasSeenIntro());
  // The server closes a won fight in the same response as the killing blow.
  // Keep showing that fight - enemy at 0 HP - so the arena can play the enemy's
  // death and wait for the player to move on instead of cutting away at once.
  const [slainCombat, setSlainCombat] = useState<PendingCombatView | null>(null);
  // what the event just chosen did, shown before the map comes back
  const [eventDone, setEventDone] = useState<{ runId: string; outcome: EventOutcome } | null>(null);
  const combat = run?.pending_combat ?? slainCombat;
  const inCombat = Boolean(combat);
  // Entering or leaving a fight plays a jump through the rift (see
  // .rift-transition); the id restarts it on every switch.
  const [wasInCombat, setWasInCombat] = useState(inCombat);
  const [riftJump, setRiftJump] = useState(0);
  const [riftOrigin, setRiftOrigin] = useState({ x: 50, y: 50 });
  if (inCombat !== wasInCombat) {
    setWasInCombat(inCombat);
    setRiftJump(riftJump + 1);
  }
  const mood: Mood =
    run?.status === "defeat"
      ? "silence"
      : inCombat
        ? run?.current_node.type === "boss"
          ? "boss"
          : "combat"
        : "map";

  useEffect(() => {
    music.setMood(mood);
  }, [mood]);

  // How far down the AGI's code the run is, 0 at the title screen to 1 at the
  // last core: the page's ground darkens with it (see body in neon.css).
  const depth = run ? (run.act - 1 + run.floor / Math.max(1, numFloorsOf(run.nodes) - 1)) / run.num_acts : 0;
  useEffect(() => {
    document.documentElement.style.setProperty("--depth", depth.toFixed(3));
  }, [depth]);

  useEffect(() => {
    if (!inCombat) setIsMapOpen(false);
  }, [inCombat]);

  // A lost run leaves its killer behind, to come back as the next run's
  // nemesis (nemesis.ts) - not the final boss, which the server leaves out.
  const killer = run?.status === "defeat" ? (run.stats.killed_by?.nemesis ?? null) : null;
  useEffect(() => {
    if (killer) saveNemesis(killer);
  }, [killer]);
  // what waits on the title screen - read again each time it comes back
  const waitingNemesis = useMemo(() => (run === null ? loadNemesis() : null), [run]);

  // Every enemy met goes into the bestiary (bestiary.ts) - once per fight,
  // with the move names it shows as the fight goes on.
  const liveFight = run?.pending_combat ?? null;
  const fightId = run && liveFight ? fightKey(run) : null;
  useEffect(() => {
    if (run && liveFight && fightId) noteEncounter(fightId, liveFight, run.setting);
  }, [run, liveFight, fightId]);

  // D opens the deck in a fight and closes it again (the other combat keys
  // are CombatPanel's) - not over another window, nor while typing.
  useEffect(() => {
    if (!inCombat) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key.toLowerCase() !== "d" || event.ctrlKey || event.metaKey || event.altKey) return;
      if (event.target instanceof HTMLElement && event.target.closest("input, textarea, select")) return;
      if (!isDeckOpen && document.querySelector(".overlay-backdrop")) return;
      sfx.play("click");
      setIsDeckOpen(!isDeckOpen);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [inCombat, isDeckOpen]);

  useEffect(() => {
    listSettings()
      .then((fetched) => {
        if (!fetched.length) return;
        setSettings(fetched);
        setSelectedSetting((current) => current === FALLBACK_SETTINGS[0] ? fetched[0] : current);
      })
      .catch(() => {
        // Keep the dungeon-only fallback - createRun still works either way.
      });
    listCharacters()
      .then((available) => {
        if (!available.length) return;
        setCharacters(available);
        setSelectedCharacter((current) => available.some((c) => c.id === current) ? current : available[0].id);
      })
      .catch(() => {
        // Keep both built-in character profiles.
      });
  }, []);

  // Keep the API awake while a run is open: runs only live in its memory, and
  // the container scales to zero after 5 idle minutes - reading a card or the
  // map that long used to lose the run. The ping stops once nobody has touched
  // the page for a while, so a forgotten tab doesn't keep the server up.
  const runOpen = run !== null && run.status === "ongoing";
  useEffect(() => {
    if (!runOpen) return;
    let lastActivity = Date.now();
    const touch = () => {
      lastActivity = Date.now();
    };
    const events = ["pointerdown", "keydown", "pointermove"] as const;
    events.forEach((e) => window.addEventListener(e, touch, { passive: true }));
    const timer = window.setInterval(() => {
      if (Date.now() - lastActivity < KEEP_ALIVE_IDLE_MS) ping().catch(() => {});
    }, KEEP_ALIVE_MS);
    return () => {
      window.clearInterval(timer);
      events.forEach((e) => window.removeEventListener(e, touch));
    };
  }, [runOpen]);

  // Pick up the stored run on load; a run the API no longer knows is dropped.
  useEffect(() => {
    const runId = storedRunId();
    if (!runId) return;
    getRun(runId)
      .then((stored) => {
        // a finished run comes back too: its end screen stays until the
        // player starts a new run
        setRun((current) => current ?? stored);
      })
      .catch(() => storeRunId(null));
  }, []);

  const runId = run?.run_id ?? null;
  useEffect(() => {
    // only forget the stored run once one was open here - not on first load
    if (runId !== null) storeRunId(runId);
  }, [runId]);

  // The server lost this run for good: put the message up and drop back to the
  // title screen - nothing left to retry against. Shared by runAction's catch
  // and the end screen's verdict fetch, whose request is not a runAction and
  // cannot reach this catch.
  // useCallback keeps the handler stable across renders, so the end screen can
  // keep it in its fetch effect's deps without refiring the verdict call
  const handleRunLost = useCallback((err: Error) => {
    setError(err.message);
    sfx.play("error");
    setRun(null);
    setSlainCombat(null);
  }, []);

  const { execute, isLoading, waiting } = useRunAction<RunView>(
    (next) => {
      const fight = run?.pending_combat;
      if (run && fight) {
        // the fight just ended: beaten, or it took the last HP
        if (!next.pending_combat && next.player.hp > 0) {
          noteOutcome(fightKey(run), fight.enemy_name, run.setting, "won");
        } else if (next.status === "defeat") {
          noteOutcome(fightKey(run), next.stats?.killed_by?.enemy ?? fight.enemy_name, run.setting, "lost");
        }
      }
      setSlainCombat(
        fight && !next.pending_combat && next.player.hp > 0
          ? { ...fight, enemy_hp: 0, enemy_block: 0, challenge: settledChallenge(fight, next) }
          : null,
      );
      setRun(next);
    },
    async (err) => {
      if (err instanceof RunLostError) {
        handleRunLost(err);
      } else {
        setError(err instanceof Error ? err.message : String(err));
        sfx.play("error");
      }
      // The move may have gone through without its answer: take the server's
      // word for where the run stands now.
      if (err instanceof RequestLostError && run !== null) {
        try {
          setRun(await getRun(run.run_id));
          setSlainCombat(null);
        } catch {
          // still unreachable - the error stays up and the next click retries
        }
      }
    },
  );

  function runAction(action: () => Promise<RunView>, label = "Loading...", animation?: ActionAnimation) {
    return execute(() => {
      setLoadingLabel(label);
      setError(null);
      return action();
    }, animation);
  }

  if (run === null && isIntroOpen) {
    return (
      <main className="game">
        <AudioControls className="is-floating" />
        <IntroScreen
          onDone={() => {
            rememberIntroSeen();
            setIsIntroOpen(false);
          }}
        />
      </main>
    );
  }

  if (run === null) {
    return (
      <main className="game is-title">
        <Tooltips />
        <AudioControls className="is-floating" />
        <div className="title-layout">
          <header className="title-art">
            <h1 className="title-wordmark">Agentic<span><i>//</i>Rogue</span></h1>
            <p className="title-tagline">Build a deck. Hack the AGI. Reach its core.</p>
            <TitleBackdrop setting={selectedSetting} />
          </header>
          <section className="boot-panel" aria-label="Run setup">
            <CharacterPicker
              characters={characters}
              selected={selectedCharacter}
              onSelect={(character) => {
                sfx.play("select");
                setSelectedCharacter(character);
              }}
              disabled={isLoading}
            />
            <SettingPicker
              settings={settings}
              selected={selectedSetting}
              onSelect={setSelectedSetting}
              disabled={isLoading}
            />
            <button
              type="button"
              className="boot-customize"
              aria-expanded={isCustomizing}
              aria-controls="run-options"
              onClick={() => {
                sfx.play("click");
                setIsCustomizing(!isCustomizing);
              }}
            >
              <span className="boot-customize-label">
                Run settings <span aria-hidden="true">{isCustomizing ? "\u2212" : "+"}</span>
              </span>
              <span className="boot-customize-summary">
                {[
                  programMode ? "Program" : "Classic",
                  difficulty === STORY_DIFFICULTY ? "Story" : `Threat ${difficulty}`,
                ].join(" · ")}
              </span>
            </button>
            {isCustomizing && (
              <div id="run-options" className="boot-options">
                <ModePicker
                  program={programMode}
                  onSelect={(program) => {
                    sfx.play("select");
                    setProgramMode(program);
                  }}
                  disabled={isLoading}
                />
                <DifficultyPicker
                  level={difficulty}
                  onSelect={(level) => {
                    sfx.play("select");
                    setDifficulty(level);
                    rememberDifficulty(level);
                  }}
                  disabled={isLoading}
                />
              </div>
            )}
            {waitingNemesis && <NemesisHint nemesis={waitingNemesis} setting={selectedSetting} />}
            <button
              className="is-primary start-run"
              disabled={isLoading || selectedSetting.trim() === ""}
              onClick={() => {
                sfx.play("select");
                runAction(
                  async () => {
                    // the nemesis goes along once, then it is spent
                    const next = await createRun(
                      selectedSetting,
                      selectedCharacter,
                      programMode,
                      undefined,
                      waitingNemesis,
                      difficulty,
                      isFirstRun,
                    );
                    clearNemesis();
                    return next;
                  },
                  "Building the dungeon...",
                );
              }}
            >
              Start run
            </button>
          </section>
        </div>
        {error && <p className="error toast">{error}</p>}
        <LoadingIndicator active={waiting} label={loadingLabel} />
        <button type="button" className="link-button replay-intro" disabled={isLoading} onClick={() => setIsIntroOpen(true)}>
          Replay intro
        </button>
      </main>
    );
  }

  const numFloors = numFloorsOf(run.nodes);

  function enterRoom() {
    // Capture the station before the map unmounts. The side panel can
    // activate a room even if the player has scrolled the map off screen.
    const station = document.querySelector(".map-layout .map-node.is-current")?.getBoundingClientRect();
    const x = station ? 100 * (station.left + station.width / 2) / window.innerWidth : 50;
    const y = station ? 100 * (station.top + station.height / 2) / window.innerHeight : 50;
    setRiftOrigin(x > 0 && x < 100 && y > 0 && y < 100 ? { x, y } : { x: 50, y: 50 });
    sfx.play("click");
    runAction(
      () => resolveCurrentNode(run!.run_id),
      ["combat", "elite", "boss"].includes(run!.current_node.type) ? "Generating the enemy..." : "Entering the room...",
    );
  }

  const ongoing = run.status === "ongoing";
  // the event just chosen in this run, until its result is dismissed
  const eventResult = eventDone?.runId === run.run_id ? eventDone : null;
  const canJump = ongoing && !slainCombat && run.node_resolved && run.available_choices.length > 0;
  const needsEnter =
    ongoing &&
    !run.pending_event &&
    !run.card_reward &&
    !run.artifact_offer &&
    !run.kit_offer &&
    !run.agi_deals &&
    !run.shop &&
    !run.rest &&
    !run.node_resolved;
  // A jump only commits once its room is entered: until then the player can
  // switch to any other room the jump could have gone to.
  const switchChoices = needsEnter ? (run.switch_choices ?? []) : [];

  function jumpTo(nodeId: string) {
    sfx.play("map_select");
    setFocusedJump(null);
    runAction(
      () => chooseNextNode(run!.run_id, nodeId),
      needsEnter ? "Switching rooms..." : "Going one layer deeper...",
    );
  }

  const mapProps = {
    hero: run.player.character,
    nodes: run.nodes,
    currentNodeId: run.current_node.id,
    reachableIds: (needsEnter ? switchChoices : run.available_choices).map((n) => n.id),
    disabled: isLoading,
    act: run.act,
    numActs: run.num_acts,
    onChoose: jumpTo,
  };

  // cards show their token cost only to a character with a context window
  const showTokens = characters.some((c) => c.id === run.player.character && c.token_limit !== null);

  // what fills the screen, for the wipe between screens
  const screenKind =
    run.status !== "ongoing"
      ? "end"
      : run.shop
        ? "shop"
        : run.rest
          ? "rest"
          : run.pending_event
            ? "event"
            : run.card_reward
              ? "reward"
              : run.artifact_offer
                ? "artifact"
                : inCombat
                  ? "combat"
                  : "map";

  const screen = (
    <main className={`game${inCombat ? " is-combat" : ""}`}>
      <ScreenWipe kind={screenKind} />
      <TopBar
        player={run.player}
        floor={run.floor}
        numFloors={numFloors}
        act={run.act}
        numActs={run.num_acts}
        setting={run.setting}
        difficulty={run.difficulty ?? 0}
      >
        <ScriptSlots
          scripts={run.player.consumables ?? []}
          usable={Boolean(run.pending_combat) && !slainCombat && !isLoading}
          onRun={(index) => runAction(() => runScript(run.run_id, index))}
        />
        <DeckButton
          count={run.player.deck.length}
          onClick={() => {
            sfx.play("click");
            setIsDeckOpen(true);
          }}
        />
        <BestiaryButton
          onClick={() => {
            sfx.play("click");
            setIsBestiaryOpen(true);
          }}
        />
        {inCombat && (
          <button
            type="button"
            className="icon-btn"
            aria-label="Show map"
            onClick={() => {
              sfx.play("click");
              setIsMapOpen(true);
            }}
          >
            <svg viewBox="0 0 20 20" width="18" height="18" aria-hidden="true">
              <circle className="dial" cx="10" cy="10" r="7" />
              <line className="dial" x1="10" y1="3.6" x2="10" y2="5" />
              <line className="dial" x1="10" y1="15" x2="10" y2="16.4" />
              <line className="dial" x1="3.6" y1="10" x2="5" y2="10" />
              <line className="dial" x1="15" y1="10" x2="16.4" y2="10" />
              <line className="needle" x1="10" y1="10" x2="10" y2="5.6" />
              <line className="needle" x1="10" y1="10" x2="12.6" y2="12.6" />
            </svg>
          </button>
        )}
        <AudioControls />
      </TopBar>

      {combat && (ongoing || slainCombat) ? (
        <CombatPanel
          combat={combat}
          setting={run.setting}
          player={run.player}
          era={layerLabel(run.floor, numFloors, run.act)}
          log={run.history}
          disabled={isLoading || slainCombat !== null}
          enemySlain={slainCombat !== null}
          onContinue={() => setSlainCombat(null)}
          onPlayCard={(handIndex, slotIndex, banish, animation) =>
            runAction(() => playCard(run.run_id, handIndex, slotIndex, banish), "Playing card...", animation)
          }
          onEndTurn={(discard, animation) => runAction(() => endCombatTurn(run.run_id, discard), "Ending turn...", animation)}
          onMoveQueued={(fromSlot, toSlot) => runAction(() => moveQueued(run.run_id, fromSlot, toSlot))}
          onTakeBack={(zone, index) => runAction(() => takeBack(run.run_id, zone, index))}
        />
      ) : (
        <div className="map-layout">
          <section className="panel map-panel">
            <div className="panel-head">
              <h2 className="panel-title">Call stack</h2>
              <span className="panel-sub">
                {canJump
                  ? "Select your next jump"
                  : switchChoices.length > 0
                    ? "Switch rooms until you enter"
                    : run.setting}
              </span>
            </div>
            <DungeonMap {...mapProps} onHover={setFocusedJump} onEnter={needsEnter ? enterRoom : undefined} />
          </section>

          <aside className="map-side">
            <JumpPanel
              nodes={run.nodes}
              hp={run.player.hp}
              maxHp={run.player.max_hp}
              current={run.current_node}
              needsEnter={needsEnter}
              choices={run.available_choices}
              switchChoices={switchChoices}
              focusedId={focusedJump}
              numFloors={numFloors}
              act={run.act}
              canJump={canJump}
              disabled={isLoading}
              onEnter={enterRoom}
              onChoose={jumpTo}
            />
            <ArtifactBar artifacts={run.player.artifacts} />
            <AgiPanel style={run.play_style} counts={run.style_counts} />
            <HistoryLog history={run.history} />
          </aside>
        </div>
      )}

      {/* choices open as windows over the map, which stays where it is; the
          stage folds one shut before the next opens */}
      <OverlayStage busy={isLoading}>
      {!combat && !ongoing && (
        <Overlay key="end" label="Run over" className="is-wide">
          <EndScreen
            run={run}
            onRestart={() => {
              storeRunId(null);
              setRun(null);
            }}
            onRunLost={handleRunLost}
          />
        </Overlay>
      )}
      {!combat && ongoing && run.pending_event && (
        <Overlay key={`event:${run.pending_event.description}`} label="Anomaly">
          <EventPrompt
            event={run.pending_event}
            where={layerLabel(run.floor, numFloors, run.act)}
            disabled={isLoading}
            onChoose={(optionIndex) => {
              const before = run;
              const option = run.pending_event?.options.find((o) => o.index === optionIndex);
              runAction(async () => {
                const next = await chooseEventOption(before.run_id, optionIndex);
                if (option) setEventDone({ runId: before.run_id, outcome: eventOutcome(before, next, option) });
                return next;
              });
            }}
          />
        </Overlay>
      )}
      {!combat && ongoing && !run.pending_event && eventResult && (
        <Overlay key="event-result" label="Anomaly resolved">
          <EventResult outcome={eventResult.outcome} onContinue={() => setEventDone(null)} />
        </Overlay>
      )}
      {!combat && ongoing && !eventResult && run.card_reward && !run.artifact_offer && (
        <Overlay key="card" label="Choose a card" className="is-wide">
          <RewardScreen
            offer={run.card_reward}
            deckSize={run.player.deck.length}
            deck={run.player.deck}
            styleCounts={run.style_counts}
            disabled={isLoading}
            onPick={(cardIndex) => runAction(() => chooseCardReward(run.run_id, cardIndex))}
          />
        </Overlay>
      )}
      {/* at the start the artifact comes first, then the kit, then the AGI's deal */}
      {!combat && ongoing && !eventResult && run.kit_offer && !run.artifact_offer && (
        <Overlay key="kit" label="Pack a starter kit" className="is-wide">
          <KitScreen
            offer={run.kit_offer}
            disabled={isLoading}
            onPick={(kitIndex) => runAction(() => chooseKit(run.run_id, kitIndex))}
          />
        </Overlay>
      )}
      {!combat && ongoing && !eventResult && run.agi_deals && !run.card_reward && !run.artifact_offer && (
        <Overlay key="deal" label="The AGI's offer" className="is-wide">
          <DealScreen
            deals={run.agi_deals}
            disabled={isLoading}
            onPick={(dealIndex) => runAction(() => chooseDeal(run.run_id, dealIndex))}
          />
        </Overlay>
      )}
      {!combat && ongoing && !eventResult && run.shop && (
        <Overlay key="shop" label="Black market" className="is-wide">
          <ShopScreen
            shop={run.shop}
            gold={run.player.gold}
            deck={run.player.deck}
            carried={run.player.consumables?.length ?? 0}
            disabled={isLoading}
            onRemoveCard={(index) => runAction(() => removeShopCard(run.run_id, index))}
            onBuyCard={(index) => runAction(() => buyShopCard(run.run_id, index))}
            onBuyArtifact={(index) => runAction(() => buyShopArtifact(run.run_id, index))}
            onBuyScript={(index) => runAction(() => buyShopScript(run.run_id, index))}
            onLeave={() => runAction(() => leaveShop(run.run_id))}
          />
        </Overlay>
      )}
      {!combat && ongoing && !eventResult && run.rest && (
        <Overlay key="rest" label="Safehouse" className="is-wide">
          <RestScreen
            rest={run.rest}
            hp={run.player.hp}
            maxHp={run.player.max_hp}
            deck={run.player.deck}
            disabled={isLoading}
            onHeal={() => runAction(() => restHeal(run.run_id))}
            onUpgrade={(index) => runAction(() => restUpgrade(run.run_id, index))}
            onRemove={(index) => runAction(() => restRemove(run.run_id, index))}
          />
        </Overlay>
      )}
      {!combat && ongoing && !eventResult && run.artifact_offer && (
        <Overlay key="artifact" label="Choose an artifact" className="is-wide">
          <ArtifactScreen
            offer={run.artifact_offer}
            owned={run.player.artifacts.length}
            disabled={isLoading}
            onPick={(artifactIndex) => runAction(() => chooseArtifact(run.run_id, artifactIndex))}
          />
        </Overlay>
      )}
      </OverlayStage>
      {/* what the map and its rooms show for the first time, explained once
          (the fight's own are CombatPanel's) */}
      {!combat && ongoing && !eventResult && (
        <FirstTimeHints
          raised={Boolean(run.shop || run.rest)}
          hints={[
            {
              id: "map",
              when: (needsEnter || canJump) && !slainCombat,
              target: ".dungeon-map",
              title: "The call stack",
              text: "Pick your way down, one room at a time. Elites hit harder but leave an artifact behind; safehouses let you heal; the black market sells cards.",
            },
            {
              id: "shop",
              when: Boolean(run.shop),
              target: ".shop-credits",
              clear: ".shop-screen h2",
              title: "The black market",
              text: "Credits come from won fights and passed AGI tests. Spend them on cards and artifacts - or delete a weak card from your deck. What you don't spend stays with you.",
            },
            {
              id: "rest",
              when: Boolean(run.rest),
              target: ".rest-options",
              clear: ".rest-screen h2",
              title: "A safehouse",
              text: "Pick one: heal, upgrade a card for good, or delete one. A thinner deck draws your best cards more often.",
            },
          ]}
        />
      )}

      {inCombat && isMapOpen && (
        <Overlay label="Call stack" onClose={() => setIsMapOpen(false)} className="is-wide">
          <section className="panel">
            <div className="panel-head">
              <h2 className="panel-title">Call stack</h2>
              <CloseButton onClick={() => setIsMapOpen(false)} label="Close map" />
            </div>
            <DungeonMap {...mapProps} />
          </section>
        </Overlay>
      )}
      {isDeckOpen && <DeckView deck={run.player.deck} onClose={() => setIsDeckOpen(false)} />}
      {isBestiaryOpen && <BestiaryView currentSetting={run.setting} onClose={() => setIsBestiaryOpen(false)} />}

      {riftJump > 0 && (
        <div
          key={riftJump}
          className={`rift-transition ${inCombat ? "is-enter" : "is-exit"}`}
          style={inCombat ? { "--rift-x": `${riftOrigin.x}%`, "--rift-y": `${riftOrigin.y}%` } as CSSProperties : undefined}
          aria-hidden="true"
        />
      )}
      <LoadingIndicator active={waiting} label={loadingLabel} />
      {error && <p className="error toast">{error}</p>}
    </main>
  );

  return (
    <ShowTokensContext.Provider value={showTokens}>
      <ProgramModeContext.Provider value={run.program_mode}>{screen}</ProgramModeContext.Provider>
      <Tooltips />
    </ShowTokensContext.Provider>
  );
}

export default App;

// One fight of one run: the run and the room it is fought in.
function fightKey(run: RunView): string {
  return `${run.run_id}:${run.current_node.id}`;
}

// The server settles the fight's AGI test as the fight closes, in the same
// answer that has no fight left in it - so the test the won fight keeps
// showing takes its outcome from the log line that answer added.
function settledChallenge(fight: PendingCombatView, next: RunView): ChallengeView | null {
  const challenge = fight.challenge ?? null;
  if (!challenge) return null;
  const line = next.history.findLast((entry) => entry.startsWith("AGI test passed") || entry.startsWith("AGI test failed"));
  if (!line) return challenge;
  return { ...challenge, status: line.startsWith("AGI test passed") ? "met" : "failed" };
}
