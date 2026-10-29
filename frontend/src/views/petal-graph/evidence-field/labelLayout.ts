import { wrapLabel, type ContextRow } from "../layout/evidenceField";
import {
  BADGE_GAP,
  MAX_BOXES,
  META_CHAR,
  META_LINE,
  NAME_CHAR,
  NAME_LINE,
  type LabelLayout,
  type Region,
} from "./fieldConstants";

/**
 * Group labels: a letter badge, the layout in plain words, and a mini row (one box per column)
 * with the counts. Each label fits the room on its side of the chart, stays inside the frame, and
 * is pushed clear of any label it would overlap.
 */
export function layoutGroupLabels(
  regions: Array<Region | null | undefined>,
  rows: ContextRow[],
  { width, captionHeight, plotHeight }: { width: number; captionHeight: number; plotHeight: number },
): LabelLayout[] {
  const items: LabelLayout[] = [];
  for (const region of regions) {
    if (!region) continue;
    const row = rows[region.index];
    const { anchor, x: ax, y: ay, side } = region.label;
    const room =
      anchor === "end"
        ? ax - 8
        : anchor === "start"
          ? width - 8 - ax
          : 2 * Math.min(ax - 8, width - 8 - ax);
    const badge = Math.max(11, row.letter.length * 4.6 + 4);
    const textRoom = Math.max(60, Math.min(170, room)) - badge - BADGE_GAP;
    const lines = wrapLabel(row.title, textRoom / NAME_CHAR, 2);
    const shown = Math.min(row.layout?.columns ?? 0, MAX_BOXES);
    const box = shown
      ? Math.max(
          2.5,
          Math.min(5, (Math.min(textRoom * 0.62, 92) - (shown - 1)) / shown),
        )
      : 0;
    const rowWidth = shown ? shown * box + (shown - 1) : 0;
    const cellCount = `${row.nodes.length} ${row.nodes.length === 1 ? "cell" : "cells"}`,
      tableCount = `${row.tables} ${row.tables === 1 ? "table" : "tables"}`;
    const countsRoom = textRoom - (rowWidth ? rowWidth + 5 : 0);
    const counts =
      [`${cellCount} · ${tableCount}`, cellCount].find(
        (variant) => variant.length * META_CHAR <= countsRoom,
      ) ?? cellCount;
    const lineWidth = Math.max(
      ...lines.map((text) => text.length * NAME_CHAR),
      (rowWidth ? rowWidth + 5 : 0) + counts.length * META_CHAR,
    );
    const labelWidth = badge + BADGE_GAP + lineWidth;
    const labelHeight = lines.length * NAME_LINE + META_LINE + 1;
    const x0 = Math.max(
      8,
      Math.min(
        width - 8 - labelWidth,
        anchor === "end"
          ? ax - labelWidth
          : anchor === "start"
            ? ax
            : ax - labelWidth / 2,
      ),
    );
    const top =
      side === "above"
        ? ay - labelHeight
        : side === "below"
          ? ay
          : ay - labelHeight / 2;
    items.push({
      index: region.index,
      x0,
      top,
      lines,
      counts,
      width: labelWidth,
      height: labelHeight,
      badge,
      shown,
      box,
      rowWidth,
    });
  }
  items.sort((a, b) => a.top - b.top);
  items.forEach((item, index) => {
    for (const earlier of items.slice(0, index)) {
      const overlapX =
        earlier.x0 < item.x0 + item.width &&
        item.x0 < earlier.x0 + earlier.width;
      if (overlapX && item.top < earlier.top + earlier.height + 2)
        item.top = earlier.top + earlier.height + 2;
    }
  });
  for (const item of items)
    item.top = Math.max(
      captionHeight + 2,
      Math.min(plotHeight - item.height - 2, item.top),
    );
  return items;
}
