import { useRef, useState } from "react";

export interface ActionAnimation {
  play(done: () => void): void;
  confirm(): void;
  cancel(): void;
}

// One mutation at a time. A skip completes only the visual part of a move.
export function useRunAction<T>(apply: (next: T) => void, recover: (err: unknown) => Promise<void>) {
  const locked = useRef(false);
  const [phase, setPhase] = useState<"idle" | "animating" | "waiting">("idle");

  async function execute(request: () => Promise<T>, animation?: ActionAnimation) {
    // Events can arrive before React has rendered the disabled controls.
    if (locked.current) return;
    locked.current = true;
    setPhase(animation ? "animating" : "waiting");
    let active = true;
    try {
      // Set up the preview synchronously before sending the mutation. If
      // setup throws, the server hasn't changed. Never await it before POST.
      let playback: Promise<void> | undefined;
      if (animation) {
        let finish!: () => void;
        playback = new Promise<void>((resolve) => { finish = resolve; });
        animation.play(finish);
      }
      const response = request();
      const [next] = await Promise.all([
        response,
        playback?.then(() => {
          if (active) setPhase("waiting");
        }),
      ]);
      animation?.confirm();
      apply(next);
    } catch (err) {
      active = false;
      animation?.cancel();
      setPhase("waiting");
      await recover(err);
    } finally {
      locked.current = false;
      setPhase("idle");
    }
  }

  return { execute, isLoading: phase !== "idle", waiting: phase === "waiting" };
}
