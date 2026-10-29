import { easeCubicInOut } from "d3";
import { useLayoutEffect, useRef, useState } from "react";

export type MotionValues = Map<string, number[]>;

/**
 * Tweens a keyed set of numeric tuples (positions, radii, spans) towards `target` whenever it
 * changes, starting from what is on screen at that moment, so an update glides instead of
 * jumping — including when a new update interrupts one still in flight. Keys that are new start
 * from `enter(key, target)`; a key whose tuple changes length starts from `enter(key, target,
 * shown)`, so it can grow out of what is on screen; keys that disappear simply leave. With reduced motion requested, or
 * without requestAnimationFrame (tests, SSR), the target is shown immediately.
 */
export function useMotion(target: MotionValues, enter: (key: string, to: number[], shown?: number[]) => number[], duration = 700) {
  const [progress, setProgress] = useState(1);
  const from = useRef<MotionValues>(target);
  const to = useRef<MotionValues>(target);
  const shown = useRef<MotionValues>(target);
  const entering = useRef<Set<string>>(new Set());
  const enterRef = useRef(enter);
  enterRef.current = enter;

  useLayoutEffect(() => {
    if (to.current === target) return;
    const start: MotionValues = new Map();
    const fresh = new Set<string>();
    for (const [key, value] of target) {
      const current = shown.current.get(key);
      if (current && current.length === value.length) start.set(key, current);
      else { start.set(key, enterRef.current(key, value, current)); fresh.add(key); }
    }
    from.current = start;
    to.current = target;
    entering.current = fresh;
    const animate = typeof window !== "undefined" && typeof window.requestAnimationFrame === "function"
      && !window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    if (!animate) { from.current = target; setProgress(1); return; }
    let frame = 0;
    const begin = performance.now();
    const tick = (now: number) => {
      const t = Math.min(1, (now - begin) / duration);
      setProgress(t);
      if (t < 1) frame = window.requestAnimationFrame(tick);
    };
    setProgress(0);
    frame = window.requestAnimationFrame(tick);
    return () => window.cancelAnimationFrame(frame);
  }, [target, duration]);

  const eased = easeCubicInOut(progress);
  const values: MotionValues = new Map();
  for (const [key, goal] of to.current) {
    const origin = from.current.get(key) ?? goal;
    values.set(key, goal.map((value, index) => origin[index] + (value - origin[index]) * eased));
  }
  shown.current = values;
  return { values, progress: eased, entering: entering.current };
}
