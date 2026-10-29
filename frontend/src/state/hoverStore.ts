import { useSyncExternalStore } from "react";

/**
 * The occurrence hovered in the radial field, shared with View 1 without re-rendering the page on
 * every pointer move: only subscribers (the matrix) update.
 */
let hovered: string | null = null;
const listeners = new Set<() => void>();

export const hoverStore = {
  set(id: string | null) {
    if (id === hovered) return;
    hovered = id;
    for (const listener of listeners) listener();
  },
  subscribe(listener: () => void) {
    listeners.add(listener);
    return () => { listeners.delete(listener); };
  },
  get: () => hovered,
};

export const useHoveredCase = () => useSyncExternalStore(hoverStore.subscribe, hoverStore.get, hoverStore.get);
