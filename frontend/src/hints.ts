// Which one-time hints (components/FirstTimeHints) this browser has seen, and
// whether the player turned them off. Storage can be blocked (private mode):
// a hint then simply shows again next time.

const SEEN_KEY = "agentic-rogue-like:hint-seen:";
const OFF_KEY = "agentic-rogue-like:hints-off";

export function hasSeenHint(id: string): boolean {
  try {
    return localStorage.getItem(OFF_KEY) === "1" || localStorage.getItem(SEEN_KEY + id) === "1";
  } catch {
    return false;
  }
}

export function rememberHintSeen(id: string) {
  try {
    localStorage.setItem(SEEN_KEY + id, "1");
  } catch {
    // Nothing to do - see the top of the file.
  }
}

export function turnHintsOff() {
  try {
    localStorage.setItem(OFF_KEY, "1");
  } catch {
    // Nothing to do - see the top of the file.
  }
}
