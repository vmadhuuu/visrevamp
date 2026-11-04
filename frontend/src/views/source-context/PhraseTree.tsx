import { hierarchy, tree as d3tree } from "d3";
import { useEffect, useMemo, useRef } from "react";
import { labelKey } from "../../governance/decisionForm";
import { currentLabel, evidenceRows } from "../../governance/model";
import { phraseTree, type PhraseNode } from "../../governance/textModel";
import { ui } from "../../governance/ui";
import { cx } from "../../styles/boundaryUi";
import type { PlanCase } from "../../types";
import type { OverlayTarget } from "../petal-graph/consequence/consequenceModel";

const COLUMN = 118;
const ROW = 23;
const WIDTH = 4 * COLUMN + 24;

type Props = {
  caseData: PlanCase;
  direction: "after" | "before";
  legend: Map<string, OverlayTarget>;
  highlighted: Set<string>;
  onPick: (ids: string[], phrase: string) => void;
  /** Fill the parent's height instead of a fixed maximum. */
  fill?: boolean;
};

/**
 * A word tree (Wattenberg & Viégas 2008) of the words after (or before) every mention of this
 * population, laid out with d3-hierarchy. Branches merge mentions that share their next words;
 * branch width grows with the number of mentions. Under each word, a thin bar shows the share of
 * each current target among those mentions (View 4's hues), and an amber dot marks branches where
 * a source disagrees. Picking a branch highlights its mentions in Views 2 and 4 and opens the first.
 * Nothing is clustered: branches are literal shared words.
 */
export function PhraseTree({ caseData, direction, legend, highlighted, onPick, fill = false }: Props) {
  const byId = useMemo(() => new Map(caseData.occurrences.map((item) => [item.id, item])), [caseData]);
  const layout = useMemo(() => {
    const root = hierarchy<PhraseNode>(phraseTree(caseData.occurrences, direction, 3, 5), (node) => node.children);
    d3tree<PhraseNode>().nodeSize([ROW, COLUMN])(root);
    const nodes = root.descendants();
    const minX = Math.min(...nodes.map((node) => node.x ?? 0));
    const maxX = Math.max(...nodes.map((node) => node.x ?? 0));
    return { root, nodes, links: root.links(), offset: -minX + ROW, height: maxX - minX + 2 * ROW };
  }, [caseData, direction]);
  const total = caseData.occurrences.length;
  // The tree grows both ways from the mention: open it centred on the mention.
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (box.current) box.current.scrollTop = (layout.root.x ?? 0) + layout.offset - box.current.clientHeight / 2;
  }, [layout]);
  const x = (depth: number) => (direction === "after" ? 12 + depth * COLUMN : WIDTH - 12 - depth * COLUMN);
  const anchor = direction === "after" ? "start" : "end";

  const shares = (ids: string[]) => {
    const counts = new Map<string, number>();
    for (const id of ids) {
      const key = labelKey(currentLabel(caseData, byId.get(id)!));
      counts.set(key, (counts.get(key) ?? 0) + 1);
    }
    return [...counts.entries()].sort((a, b) => b[1] - a[1]);
  };
  const disputed = (ids: string[]) => ids.some((id) => evidenceRows(caseData, byId.get(id)!).some((row) => row.differs));

  return (
    <div ref={box} data-testid="phrase-tree" className={cx("overflow-auto rounded-lg bg-slate-50/60", fill ? "min-h-0 flex-1" : "max-h-[21rem]")}>
      <svg width={WIDTH} height={layout.height} role="group" aria-label={`Words ${direction} the mention`} className="block max-w-none">
        {layout.links.map((link) => {
          const y1 = (link.source.x ?? 0) + layout.offset;
          const y2 = (link.target.x ?? 0) + layout.offset;
          const x1 = x(link.source.depth) + (direction === "after" ? 1 : -1) * Math.min(COLUMN - 34, 8 + link.source.data.word.length * 7.2);
          const x2 = x(link.target.depth) - (direction === "after" ? 4 : -4);
          const mid = (x1 + x2) / 2;
          return <path key={link.target.data.id} d={`M${x1},${y1} C${mid},${y1} ${mid},${y2} ${x2},${y2}`} fill="none" stroke="#cbd5e1"
            strokeWidth={1 + 3 * (link.target.data.occurrenceIds.length / total)} />;
        })}
        {layout.nodes.map((node) => {
          const ids = node.data.occurrenceIds;
          const y = (node.x ?? 0) + layout.offset;
          const left = x(node.depth);
          const lit = ids.length > 0 && ids.every((id) => highlighted.has(id));
          const size = node.depth === 0 ? 15 : 12.5 + 3 * Math.sqrt(ids.length / total);
          const barWidth = Math.min(COLUMN - 30, 10 + node.data.word.length * 6.5);
          let at = direction === "after" ? left : left - barWidth;
          const phrase = phraseOf(node, direction);
          return <g key={node.data.id} role="button" tabIndex={0} data-testid="phrase-node" data-count={ids.length} data-lit={lit || undefined}
            aria-label={`${phrase}: ${ids.length} ${ids.length === 1 ? "mention" : "mentions"}${disputed(ids) ? ", sources disagree" : ""}`}
            className="cursor-pointer outline-none [&:focus-visible_text]:underline" onClick={() => onPick(ids, phrase)}
            onKeyDown={(event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); onPick(ids, phrase); } }}>
            <title>{`${phrase} · ${ids.length} ${ids.length === 1 ? "mention" : "mentions"}`}</title>
            {lit && <rect x={direction === "after" ? left - 4 : left - barWidth - 4} y={y - 13} width={barWidth + 8} height={22} rx={4} fill="#e6f0fa" />}
            <text x={left} y={y} textAnchor={anchor} fontSize={size} fontWeight={node.depth === 0 ? 650 : 500}
              fill={node.data.folded ? "#64748b" : "#1e293b"} fontStyle={node.data.folded ? "italic" : undefined}>{node.data.word}</text>
            {shares(ids).map(([key, count]) => {
              const w = (barWidth * count) / ids.length;
              const rect = <rect key={key} x={at} y={y + 4} width={Math.max(1, w - 1)} height={3} fill={legend.get(key)?.kind === "entity" ? legend.get(key)!.color : "#94a3b8"} />;
              at += w;
              return rect;
            })}
            {disputed(ids) && <circle cx={direction === "after" ? left + barWidth + 5 : left - barWidth - 5} cy={y - 4} r={3} fill={ui.disagree} />}
          </g>;
        })}
      </svg>
    </div>
  );
}

function phraseOf(node: { data: PhraseNode; ancestors: () => Array<{ data: PhraseNode }> }, direction: "after" | "before") {
  const words = node.ancestors().map((item) => item.data.word).reverse();
  return (direction === "after" ? words : words.reverse()).join(" ");
}
