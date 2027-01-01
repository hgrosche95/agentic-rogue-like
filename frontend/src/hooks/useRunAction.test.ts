import { act, createElement, useLayoutEffect } from "react";
import { createRoot } from "react-dom/client";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { useRunAction } from "./useRunAction";
import { useSequence } from "./useSequence";

function deferred() {
  let resolve!: (value: number) => void;
  let reject!: (error: Error) => void;
  const promise = new Promise<number>((ok, fail) => {
    resolve = ok;
    reject = fail;
  });
  return { promise, resolve, reject };
}

let root: ReturnType<typeof createRoot>;

beforeEach(() => {
  vi.useFakeTimers();
  vi.stubGlobal("IS_REACT_ACT_ENVIRONMENT", true);
  root = createRoot(document.createElement("div"));
});

afterEach(() => {
  act(() => root.unmount());
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

function setup() {
  const response = deferred();
  const request = vi.fn(() => response.promise);
  const apply = vi.fn();
  const recover = vi.fn(async (_error: unknown) => {});
  let action!: ReturnType<typeof useRunAction<number>>;
  let sequence!: ReturnType<typeof useSequence>;
  function Probe() {
    const currentAction = useRunAction<number>(apply, recover);
    const currentSequence = useSequence();
    useLayoutEffect(() => {
      action = currentAction;
      sequence = currentSequence;
    });
    return null;
  }
  act(() => root.render(createElement(Probe)));
  const animation = {
    play: vi.fn((done: () => void) => sequence.after(280, done)),
    confirm: vi.fn(),
    cancel: vi.fn(() => sequence.cancel()),
  };
  const play = () => action.execute(request, animation);
  return { response, request, apply, recover, animation, play, state: () => action, skip: () => sequence.skip() };
}

it("starts the request immediately but holds an early result until Enter", async () => {
  const h = setup();
  await act(async () => {
    void h.play();
    void h.play();
    expect(h.request).toHaveBeenCalledTimes(1);
    expect(h.animation.play).toHaveBeenCalledTimes(1);
    h.response.resolve(42);
    await vi.advanceTimersByTimeAsync(279);
  });
  expect(h.state().isLoading).toBe(true);
  expect(h.state().waiting).toBe(false);
  expect(h.apply).not.toHaveBeenCalled();
  await act(async () => { await vi.advanceTimersByTimeAsync(1); });
  expect(h.animation.confirm).toHaveBeenCalledTimes(1);
  expect(h.apply).toHaveBeenCalledWith(42);
  expect(h.state().isLoading).toBe(false);
});

it("skipping a slow action never resends it or releases input early", async () => {
  const h = setup();
  await act(async () => {
    void h.play();
    expect(h.skip()).toBe(true);
    expect(h.skip()).toBe(false);
  });
  expect(h.state().waiting).toBe(true);
  expect(h.animation.confirm).not.toHaveBeenCalled();
  await act(async () => {
    await h.play();
    h.response.resolve(7);
    await vi.advanceTimersByTimeAsync(500);
  });
  expect(h.request).toHaveBeenCalledTimes(1);
  expect(h.apply).toHaveBeenCalledTimes(1);
  expect(h.state().isLoading).toBe(false);
});

it("cancels the preview on rejection and keeps the lock during resync", async () => {
  const h = setup();
  const sync = deferred();
  h.recover.mockImplementationOnce(async () => { await sync.promise; });
  const error = new Error("lost response");
  await act(async () => {
    void h.play();
    h.response.reject(error);
    await vi.advanceTimersByTimeAsync(500);
  });
  expect(h.animation.cancel).toHaveBeenCalledOnce();
  expect(h.skip()).toBe(false);
  expect(h.recover).toHaveBeenCalledWith(error);
  expect(h.state().isLoading).toBe(true);
  await act(async () => {
    await h.play();
    sync.resolve(0);
  });
  expect(h.request).toHaveBeenCalledOnce();
  expect(h.animation.confirm).not.toHaveBeenCalled();
  expect(h.apply).not.toHaveBeenCalled();
  expect(h.state().isLoading).toBe(false);
  await act(async () => { await h.state().execute(async () => 55); });
  expect(h.apply).toHaveBeenCalledWith(55);
});

it("releases an early answer on skip without waiting for the timer", async () => {
  const h = setup();
  await act(async () => {
    void h.play();
    h.response.resolve(12);
  });
  expect(h.apply).not.toHaveBeenCalled();
  await act(async () => { h.skip(); });
  expect(h.apply).toHaveBeenCalledWith(12);
  expect(h.animation.confirm).toHaveBeenCalledOnce();
});

it("rolls back a completed preview if the server rejects the move late", async () => {
  const h = setup();
  await act(async () => {
    void h.play();
    await vi.advanceTimersByTimeAsync(300);
  });
  expect(h.state().waiting).toBe(true);
  expect(h.apply).not.toHaveBeenCalled();
  await act(async () => { h.response.reject(new Error("invalid slot")); });
  expect(h.animation.cancel).toHaveBeenCalledOnce();
  expect(h.animation.confirm).not.toHaveBeenCalled();
  expect(h.recover).toHaveBeenCalledOnce();
  expect(h.state().isLoading).toBe(false);
});

it("does not submit a move if the animation cannot be set up", async () => {
  const h = setup();
  h.animation.play.mockImplementationOnce(() => { throw new Error("failed preview"); });
  await act(async () => { await h.play(); });
  expect(h.request).not.toHaveBeenCalled();
  expect(h.animation.cancel).toHaveBeenCalledOnce();
  expect(h.state().isLoading).toBe(false);
});
