import { useEffect, useId, useMemo, useRef, useState } from "react";
import {
  arc,
  brush,
  line,
  pointer,
  select,
  zoom,
  zoomIdentity,
  type ZoomBehavior,
  type ZoomTransform,
} from "d3";
import type {
  AnnotationCase,
  BoundaryInference,
  BoundaryInferenceNode,
  BoundaryMembershipDecision,
} from "../../../types";
import {
  caseBoundaryState,
  type WorkingBoundary,
} from "../../../state/boundaryState";
import {
  connectionGates,
  contextLean,
  fieldMode,
  harmonyGates,
  columnOutliers,
  leanFill,
  leanInk,
  leanText,
  neighbourhoodAgreement,
  pathDistance,
  proposalColor,
  proposalWord,
  witnessEdges,
  type ContextRow,
} from "../layout/evidenceField";
import { Info, X } from "lucide-react";
import { Tooltip } from "@mui/material";
import {
  direction,
  divergingLean,
  evidencePath,
  hoverFocus,
  attention,
  selection,
  undecidedStroke,
} from "../../../styles/semanticColors";
import { useMotion } from "../../../hooks/useMotion";
import { useSvgSize } from "../../../hooks/useSvgSize";
import {
  INK,
  humanWord,
  humanFill,
  AGREEMENT,
  DIFFERS,
  LEAN_LEGEND_W,
  suggestions,
  rowValues,
  fmt,
  clip,
  INK_2,
  MUTED,
  GRID,
  AXIS,
  SURFACE,
  LEAN_LEGEND_BESIDE,
  NAME_LINE,
  BADGE_GAP,
  type Placed,
  type Card,
  type Region,
  type LabelLayout,
} from "./fieldConstants";
import { computeFieldLayout } from "./fieldLayout";
import { layoutGroupLabels } from "./labelLayout";
import { contextRegions } from "./petalRegions";
import { LeanLegend } from "./LeanLegend";

/**
 * Evidence field: the machine's repair boundary drawn in its own terms. Each teaching example is
 * a pole; every occurrence sits at its true graph path distance from the poles (−ln of its stored
 * connection strength), so the machine's connection gate becomes a visible circle.
 *  · One kind of example → radial field. Radius is the path distance on a square-root scale (the
 *    labelled rings stay exact); contexts are petals, and within a petal occurrences spiral out
 *    from the closest to the farthest. Only the angle is layout.
 *  · Both kinds → bipolar field. Distance to each pole is preserved; above/below the axis only
 *    separates contexts, which are drawn as soft hulls. The two gate circles overlap like a Venn
 *    diagram: occurrences inside both are pulled by both examples.
 * The stored witness paths are drawn as the two evidence trees. The ring is the backend proposal
 * (split into support shares when both kinds of evidence conflict), the core the human decision.
 * Brushing, clicking a context or a gate only selects; decisions stay explicit human actions.
 */
export function EvidenceField({
  inference,
  cases,
  rows,
  working,
  selectedCaseId,
  selectedIds,
  onCaseSelect,
  onGroupSelect,
  previewChangedIds,
  highlightIds,
  onDecide,
  decisionsDisabled = false,
  editableIds,
  onHoverCase,
  onClearSelection,
  seedId = null,
}: {
  inference: BoundaryInference;
  cases: Map<string, AnnotationCase>;
  rows: ContextRow[];
  working: WorkingBoundary;
  selectedCaseId: string | null;
  selectedIds: Set<string>;
  onCaseSelect: (id: string) => void;
  onGroupSelect?: (key: string, label: string, ids: string[]) => void;
  previewChangedIds?: Set<string>;
  highlightIds?: Set<string> | null;
  onDecide?: (ids: string[], membership: BoundaryMembershipDecision) => void;
  decisionsDisabled?: boolean;
  editableIds: Set<string>;
  /** Reports the hovered occurrence so linked views can light it up too. */
  onHoverCase?: (id: string | null) => void;
  /** Releases a group selection when empty space is clicked. */
  onClearSelection?: () => void;
  /** The seed of the current correction; when it teaches, it carries a dashed seed ring. */
  seedId?: string | null;
}) {
  const clipId = useId().replace(/:/g, "");
  const { svgRef, width: measuredWidth, height: measuredHeight } = useSvgSize();
  const width = Math.max(320, measuredWidth);
  const height = Math.max(220, measuredHeight);
  const mode = fieldMode(inference);
  // The layout-tint colour bar sits top right beside the caption when there is room, else it
  // sits below the compact legend.
  const leanBeside = width >= LEAN_LEGEND_BESIDE;
  const legendHeight = leanBeside
    ? 40
    : mode === "untaught"
      ? 55
      : mode === "bipolar"
        ? 100
        : 84;
  const plotHeight = height - legendHeight;
  const brushRef = useRef<SVGGElement>(null);
  const containerRef = useRef<HTMLDivElement>(null);
  const [hovered, setHovered] = useState<{
    id: string;
    x: number;
    y: number;
  } | null>(null);
  const [hoverRow, setHoverRow] = useState<number | null>(null);
  const [card, setCard] = useState<Card | null>(null);
  // Zoom without controls: wheel or pinch zooms at the cursor, double-click on empty space resets.
  // Occurrence glyphs magnify with the zoom so their rings, agreement arcs and cores become
  // readable; layout labels keep their screen size.
  const [view, setView] = useState<ZoomTransform>(zoomIdentity);
  const viewRef = useRef(view);
  viewRef.current = view;
  const zoomRef = useRef<ZoomBehavior<SVGSVGElement, unknown> | null>(null);

  // The caption lives behind an info icon; the top strip only holds that icon, plus the colour bar
  // when it sits beside it.
  const captionHeight = leanBeside && mode !== "untaught" ? 30 : 20;
  const gates = connectionGates(inference);
  const population = inference.nodes.length;
  const radius = Math.max(
    2.6,
    Math.min(
      6.2,
      Math.sqrt(
        (width * plotHeight * 0.085) / (Math.PI * Math.max(1, population)),
      ),
    ),
  );

  const layout = useMemo(
    () => computeFieldLayout({ inference, rows, width, plotHeight, captionHeight, radius, mode, gates }),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [
    inference,
    rows,
    width,
    plotHeight,
    captionHeight,
    radius,
    mode,
    gates.change,
    gates.keep,
  ],
  );

  // Motion: occurrences glide from where they are on screen to their new place whenever the
  // inference changes; new ones bloom out from the pole. Poles and gate radii glide too.
  const targetPositions = useMemo(
    () =>
      new Map(
        layout.placed.map((item) => [item.node.case_id, [item.x, item.y]]),
      ),
    [layout],
  );
  const bloomOrigin =
    layout.radialPole ??
    (layout.polePx.supporting && layout.polePx.counter
      ? {
          x: (layout.polePx.supporting.x + layout.polePx.counter.x) / 2,
          y: layout.polePx.supporting.y,
        }
      : (layout.polePx.supporting ??
        layout.polePx.counter ?? { x: width / 2, y: plotHeight / 2 }));
  const nodeMotion = useMotion(targetPositions, () => [
    bloomOrigin.x,
    bloomOrigin.y,
  ]);
  const targetChrome = useMemo(() => {
    const map = new Map<string, number[]>();
    for (const kind of ["supporting", "counter"] as const) {
      const pole = layout.polePx[kind];
      if (pole) map.set(`pole:${kind}`, [pole.x, pole.y]);
      if (layout.gatePx[kind]) map.set(`gate:${kind}`, [layout.gatePx[kind]]);
    }
    return map;
  }, [layout]);
  const chromeMotion = useMotion(targetChrome, (key, to) =>
    key.startsWith("gate") ? [0] : to,
  );
  const shownPole = (kind: "supporting" | "counter") => {
    const value = chromeMotion.values.get(`pole:${kind}`);
    return value ? { x: value[0], y: value[1] } : null;
  };
  const shownGate = (kind: "supporting" | "counter") =>
    chromeMotion.values.get(`gate:${kind}`)?.[0] ?? 0;
  const shownRadialPole = layout.radialPole
    ? ((mode === "counter"
        ? shownPole("counter")
        : mode === "supporting"
          ? shownPole("supporting")
          : null) ?? layout.radialPole)
    : null;
  const shownPlaced = layout.placed.map((item) => {
    const at = nodeMotion.values.get(item.node.case_id);
    return at ? { ...item, x: at[0], y: at[1] } : item;
  });
  const byId = new Map(shownPlaced.map((item) => [item.node.case_id, item]));
  // Each context's tint comes from its own outcomes (see contextLean), linking it to the threads.
  const leans = useMemo(
    () => rows.map((row) => contextLean(row.nodes, mode)),
    [rows, mode],
  );
  // Cells whose link differs from most of their own table column (observed links, no model).
  // Each cell's table family (its petal), the fallback group for columns too small to judge.
  const familyOf = useMemo(
    () =>
      new Map(
        rows.flatMap((row) =>
          row.nodes.map((node) => [node.case_id, row.key] as const),
        ),
      ),
    [rows],
  );
  const outliers = useMemo(
    () =>
      columnOutliers(
        [...cases.values()].filter((item) => familyOf.has(item.annotation_id)),
        familyOf,
      ),
    [cases, familyOf],
  );
  // A suspected error counts as handled once the reviewer has included or excluded it.
  const handled = (id: string) => {
    const membership = caseBoundaryState(working, id).membership;
    return membership === "included" || membership === "excluded";
  };
  const handledCount = [...outliers.keys()].filter(handled).length;
  const edges = useMemo(() => witnessEdges(inference.nodes), [inference]);
  const maxUses = Math.max(1, ...edges.map((edge) => edge.uses));

  // Context regions: petals around a radial pole, smoothed hulls in the bipolar field.
  const regions: Array<Region | null> = contextRegions({
    rows,
    placed: shownPlaced,
    radialPole: shownRadialPole,
    sectors: layout.sectors,
    radius,
    axisY: shownPole("supporting")?.y ?? plotHeight / 2,
  });

  // The brush handler reads the latest regions through a ref, so animation frames never rebind it.
  const regionsRef = useRef(regions);
  regionsRef.current = regions;

  const selectInside = (kind: "supporting" | "counter") => {
    const gate = kind === "supporting" ? gates.change : gates.keep;
    if (gate === null) return [];
    return inference.nodes
      .filter(
        (node) =>
          (kind === "supporting"
            ? node.positive_connection
            : node.negative_connection) >= gate,
      )
      .map((node) => node.case_id);
  };
  const openCard = (
    ids: string[],
    label: string,
    x: number,
    y: number,
    key: string,
  ) => {
    if (!ids.length) return;
    onGroupSelect?.(key, label, ids);
    setCard({
      ids,
      label,
      x: viewRef.current.applyX(x),
      y: viewRef.current.applyY(y),
    });
  };

  // The brush handler is bound once per layout, so it reads the live selection through refs.
  const selectedRef = useRef(selectedIds);
  selectedRef.current = selectedIds;
  const clearRef = useRef(onClearSelection);
  clearRef.current = onClearSelection;

  // One brush overlay: drag selects a rectangle. A plain click first releases a group selection
  // (anywhere that is not an occurrence); otherwise it selects the gate or context under it.
  useEffect(() => {
    const node = brushRef.current;
    if (!node) return;
    const behaviour = brush()
      .extent([
        [0, captionHeight],
        [width, plotHeight],
      ])
      .on("end", (event) => {
        const source = event.sourceEvent as MouseEvent | undefined;
        if (!source) return;
        const toLocal = (event: MouseEvent) => {
          const [x, y] = pointer(event, node);
          return { x, y };
        };
        const selection = event.selection as
          | [[number, number], [number, number]]
          | null;
        if (selection) {
          const [[bx0, by0], [bx1, by1]] = selection;
          const ids = layout.placed
            .filter(
              (item) =>
                item.x >= bx0 &&
                item.x <= bx1 &&
                item.y >= by0 &&
                item.y <= by1,
            )
            .map((item) => item.node.case_id);
          select(node).call(behaviour.move, null);
          openCard(
            ids,
            `Brushed region · ${ids.length} ${ids.length === 1 ? "occurrence" : "occurrences"}`,
            bx1,
            by0,
            `field-brush-${Math.round(bx0)}-${Math.round(by0)}-${Math.round(bx1)}-${Math.round(by1)}`,
          );
          return;
        }
        if (selectedRef.current.size > 1) {
          setCard(null);
          clearRef.current?.();
          return;
        }
        const point = toLocal(source);
        for (const kind of ["supporting", "counter"] as const) {
          const pole = layout.polePx[kind],
            r = layout.gatePx[kind];
          if (!pole || !r) continue;
          if (
            Math.abs(Math.hypot(point.x - pole.x, point.y - pole.y) - r) <= 6
          ) {
            const ids = selectInside(kind);
            openCard(
              ids,
              `Inside the ${kind === "supporting" ? "Change" : "Keep"} gate · ${ids.length}`,
              point.x,
              point.y,
              `field-gate-${kind}`,
            );
            return;
          }
        }
        const region = regionsRef.current.find((item) =>
          item?.contains(point.x, point.y),
        );
        if (region) {
          const row = rows[region.index];
          openCard(
            row.nodes.map((item) => item.case_id),
            `${row.label} · ${clip(row.title, 22)} · ${row.nodes.length}`,
            point.x,
            point.y,
            `context-${row.key}`,
          );
        } else setCard(null);
      });
    const group = select(node);
    group.call(behaviour);
    return () => {
      group.on(".brush", null);
    };
    // Rebind whenever geometry changes; handlers read the latest layout.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [layout, width, plotHeight, height]);

  useEffect(() => {
    const svg = svgRef.current;
    if (!svg) return;
    const behaviour = zoom<SVGSVGElement, unknown>()
      .scaleExtent([1, 6])
      .extent([
        [0, captionHeight],
        [width, plotHeight],
      ])
      .translateExtent([
        [0, captionHeight],
        [width, plotHeight],
      ])
      .filter((event) => event.type === "wheel")
      .on("zoom", (event) => {
        setView(event.transform);
        setCard(null);
      });
    zoomRef.current = behaviour;
    const selection = select(svg).call(behaviour);
    selection
      .on("dblclick.zoom", null)
      .on("dblclick.reset", (event: MouseEvent) => {
        if ((event.target as Element | null)?.closest?.("[data-case-id]"))
          return;
        selection.call(behaviour.transform, zoomIdentity);
      });
    // Keep the current zoom valid for a new frame size.
    selection.call(behaviour.transform, viewRef.current);
    return () => {
      selection.on(".zoom", null).on("dblclick.reset", null);
    };
    // svgRef is stable; the frame size is what matters here.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [width, plotHeight, captionHeight]);

  useEffect(() => {
    setCard(null);
  }, [inference.result_key]);
  useEffect(() => {
    if (card && !card.ids.every((id) => selectedIds.has(id))) setCard(null);
  }, [card, selectedIds]);

  const highlightActive = Boolean(highlightIds && highlightIds.size);
  // One emphasised case (a hovered decision thread) is traced like a hovered point: its evidence
  // paths are drawn, and the point itself is drawn bolder and on top of its neighbours.
  const threadFocus =
    highlightIds && highlightIds.size === 1 ? [...highlightIds][0] : null;
  const traced = hovered?.id ?? threadFocus ?? selectedCaseId;
  const tracedNode = traced
    ? inference.nodes.find((node) => node.case_id === traced)
    : undefined;
  const pathPoints = (ids?: string[]) =>
    (ids ?? [])
      .map((id) => byId.get(id))
      .filter((item): item is Placed => Boolean(item))
      .map((item) => [item.x, item.y] as [number, number]);
  const lit = (id: string) => highlightActive && highlightIds!.has(id);
  // A group selection (brush, gate, layout or a View 6 group) marks every member and dims the rest;
  // a hover highlight from the threads takes over while it lasts.
  const groupSelection = !highlightActive && selectedIds.size > 1;
  // The circles the focused case's lines join: every hop of its evidence paths up to the teaching
  // example, and the cases whose own strongest path runs through it. They stay undimmed, with a
  // fainter halo in the colour of the line that joins them.
  const joined = new Map<string, "supporting" | "counter">();
  if (threadFocus) {
    const focusNode = inference.nodes.find(
      (node) => node.case_id === threadFocus,
    );
    for (const [kind, witness] of [
      ["supporting", focusNode?.supporting_witness],
      ["counter", focusNode?.counterexample_witness],
    ] as const) {
      for (const id of witness?.path_case_ids ?? [])
        if (id !== threadFocus && !joined.has(id)) joined.set(id, kind);
    }
    for (const edge of edges) {
      const other: string | null =
        edge.child === threadFocus
          ? edge.parent
          : edge.parent === threadFocus
            ? edge.child
            : null;
      if (other && other !== threadFocus && !joined.has(other))
        joined.set(other, edge.kind);
    }
  }
  const layer = (item: Placed) =>
    item.node.case_id === threadFocus
      ? 2
      : joined.has(item.node.case_id)
        ? 1
        : 0;
  const everyTabbable = population <= 90;
  const firstOfSuggestion = new Set(
    suggestions
      .map(
        (suggestion) =>
          inference.nodes.find((node) => node.suggestion === suggestion)
            ?.case_id,
      )
      .filter(Boolean),
  );
  const inside = {
    supporting: selectInside("supporting").length,
    counter: selectInside("counter").length,
  };
  const referenceLevels = [0.95, 0.9, 0.8, 0.7, 0.6, 0.5].filter(
    (level) =>
      pathDistance(level) <= layout.cap * 1.02 &&
      level !== gates.change &&
      level !== gates.keep,
  );
  const teacherLetter = (kind: "supporting" | "counter") => {
    const teacher = layout.placed.find((item) => item.teacher === kind);
    return teacher && rows[teacher.row] ? rows[teacher.row].letter : undefined;
  };

  const hoveredItem = hovered ? byId.get(hovered.id) : undefined;
  const tooltip = hoveredItem
    ? (() => {
        const node = hoveredItem.node,
          item = cases.get(node.case_id),
          state = caseBoundaryState(working, node.case_id);
        const hops = (witness?: { path_case_ids: string[] } | null) =>
          witness ? witness.path_case_ids.length - 1 : null;
        const mass = node.include_support + node.exclude_support;
        return {
          node,
          item,
          state,
          hopsS: hops(node.supporting_witness),
          hopsC: hops(node.counterexample_witness),
          share:
            mode === "bipolar" && mass > 0 ? node.include_support / mass : null,
        };
      })()
    : null;

  const ringFor = (node: BoundaryInferenceNode, r: number, width = 1) => {
    const mass = node.include_support + node.exclude_support;
    if (
      node.suggestion === "unresolved" &&
      mode === "bipolar" &&
      node.include_support > 0 &&
      node.exclude_support > 0
    ) {
      const share = node.include_support / mass;
      const shape = arc();
      return (
        <>
          <path
            data-testid={`field-share-${node.case_id}`}
            d={
              shape({
                innerRadius: r - width * 0.55,
                outerRadius: r + width * 0.55,
                startAngle: 0,
                endAngle: share * 2 * Math.PI,
              }) ?? ""
            }
            fill={proposalColor.likely_include}
          />
          <path
            d={
              shape({
                innerRadius: r - width * 0.55,
                outerRadius: r + width * 0.55,
                startAngle: share * 2 * Math.PI,
                endAngle: 2 * Math.PI,
              }) ?? ""
            }
            fill={proposalColor.likely_exclude}
          />
        </>
      );
    }
    return (
      <circle
        r={r}
        fill="none"
        stroke={proposalColor[node.suggestion]}
        strokeWidth={width}
      />
    );
  };

  // Inside the ring only the human decision: a plain fill when decided, empty while undecided.
  const glyphCore = (r: number, membership: keyof typeof humanFill) => (
    <circle
      data-core="dot"
      r={Math.max(1.6, r * 0.55)}
      fill={humanFill[membership]}
      stroke={membership === "undecided" ? undecidedStroke : "none"}
      strokeWidth="0.8"
    />
  );

  const cardCounts = card
    ? (() => {
        const nodes = card.ids
          .map((id) => inference.nodes.find((node) => node.case_id === id))
          .filter((node): node is BoundaryInferenceNode => Boolean(node));
        return {
          machine: suggestions.map(
            (suggestion) =>
              nodes.filter((node) => node.suggestion === suggestion).length,
          ),
          editable: card.ids.filter((id) => editableIds.has(id)),
        };
      })()
    : null;

  // With HarmonyGNN the ring is one of two gates; the caption names the other (the learned share,
  // shown on the threads' evidence axis) so the ring is never read as the whole decision.
  const learned = harmonyGates(inference);
  const learnedGate = (kind: "supporting" | "counter") =>
    kind === "supporting"
      ? (learned?.change?.learned_share ?? null)
      : (learned?.keep?.learned_share_at_most ?? null);
  const gateCaption = (kind: "supporting" | "counter") => {
    const gate = kind === "supporting" ? gates.change : gates.keep;
    if (gate === null) return null;
    const share = learnedGate(kind);
    const word = kind === "supporting" ? "Change" : "Keep";
    return share === null
      ? `${word} gate: connection ≥ ${gate} · ${inside[kind]} of ${population} inside`
      : `${word} needs connection ≥ ${gate} (ring, ${inside[kind]} inside) and model similarity score ${kind === "supporting" ? "≥" : "≤"} ${share}`;
  };

  // Group labels: a letter badge (shared with the threads' layout axis), the layout in plain words
  // in the group's colour, and a mini row — one box per column, the reviewed value's column filled
  // — with the counts. Each label fits the room on its side of the chart, stays inside the frame,
  // and is pushed clear of any label it would overlap.
  const labelLayouts = layoutGroupLabels(regions, rows, { width, captionHeight, plotHeight });
  const describeLayout = (row: ContextRow) => {
    const cells = `${row.nodes.length} ${row.nodes.length === 1 ? "cell" : "cells"} from ${row.tables} ${row.tables === 1 ? "table" : "tables"}`;
    if (!row.layout)
      return `${row.title}: ${cells} in layouts too small to show separately.`;
    const column = row.layout.valueColumn;
    const where =
      column === null
        ? ""
        : row.layout.headers
          ? `; the reviewed value is in the “${row.layout.headers[column] ?? `column ${column + 1}`}” column`
          : `; the reviewed value is in column ${column + 1}`;
    const shape = row.layout.headers
      ? " with these columns"
      : row.layout.columns
        ? `, each with ${row.layout.columns} columns`
        : "";
    return `${row.label} · ${row.title}: ${cells}${shape}${where}.${row.example ? ` Example row: ${clip(row.example, 140)}` : ""}`;
  };
  const selectLayout = (row: ContextRow, item: LabelLayout) =>
    openCard(
      row.nodes.map((node) => node.case_id),
      `${row.label} · ${clip(row.title, 22)} · ${row.nodes.length}`,
      item.x0 + item.width,
      item.top,
      `context-${row.key}`,
    );

  // Caption: how to read the field. It sits behind an info icon (top left) rather than on the
  // canvas; a visually hidden copy keeps it available to screen readers.
  const radialKind =
    mode === "counter" ? "counterexample" : "supporting example";
  const letterS = teacherLetter(mode === "counter" ? "counter" : "supporting"),
    letterC = teacherLetter("counter"),
    letterB = teacherLetter("supporting");
  const captionPlain =
    mode === "bipolar"
      ? `Right = supporting example${letterB ? ` (layout ${letterB})` : ""} · left = counterexample${letterC ? ` (layout ${letterC})` : ""} · distance = contextual path distance, uncalibrated`
      : `Centre = ${radialKind}${letterS ? ` (layout ${letterS})` : ""} · distance from centre = contextual path distance, uncalibrated`;
  const gateLines = (
    mode === "bipolar"
      ? (["supporting", "counter"] as const)
      : ([mode === "counter" ? "counter" : "supporting"] as const)
  )
    .map((kind) => ({ kind, text: gateCaption(kind) }))
    .filter(
      (line): line is { kind: "supporting" | "counter"; text: string } =>
        line.text !== null,
    );

  // Petal-colour legend. With one kind of example a cell is proposed Change (or Keep) or left for
  // Review, so the scale runs Review → Change (or Review → Keep); with both it is Keep ↔ Change. Each
  // layout appears as the same letter badge it wears in the field, placed at its own value.
  const leanSpan =
    mode === "bipolar" ? [-1, 1] : mode === "counter" ? [0, -1] : [0, 1];
  const leanEnds =
    mode === "bipolar"
      ? ["Keep", "Change"]
      : mode === "counter"
        ? ["Review", "Keep"]
        : ["Review", "Change"];
  const leanExplain =
    mode === "bipolar"
      ? "Petal colour: each layout's average lean, from Keep (green) through no lean (gold) to Change (blue). Badges mark the layouts."
      : `Petal colour: the share of each layout's cells the machine proposes to ${mode === "counter" ? "keep" : "change"}, from none (gold, all Review) to all (${mode === "counter" ? "green" : "blue"}). Badges mark the layouts.`;

  return (
    <div
      ref={containerRef}
      data-testid="boundary-spectrum"
      data-spectrum-viewport
      data-field-mode={mode}
      className="relative h-full min-h-0 overflow-hidden bg-white"
      aria-label="CEA repair evidence field: each occurrence sits at its contextual path distance from the teaching examples; circles are the machine's connection gates; the ring is the machine proposal and the core the human decision"
    >
      <svg
        ref={svgRef}
        viewBox={`0 0 ${width} ${height}`}
        className="block h-full w-full"
        data-testid="evidence-field"
        aria-label="Evidence field"
      >
        <defs>
          <clipPath id={clipId}>
            <rect
              x="0"
              y={captionHeight - 4}
              width={width}
              height={plotHeight - captionHeight + 4}
            />
          </clipPath>
          {(["supporting", "counter"] as const).map((kind) => {
            const pole = shownPole(kind),
              r = shownGate(kind);
            const color =
              kind === "supporting"
                ? proposalColor.likely_include
                : proposalColor.likely_exclude;
            return pole && r ? (
              <radialGradient
                key={kind}
                id={`${clipId}-glow-${kind}`}
                gradientUnits="userSpaceOnUse"
                cx={pole.x}
                cy={pole.y}
                r={r}
              >
                <stop offset="0" stopColor={color} stopOpacity=".3" />
                <stop offset=".65" stopColor={color} stopOpacity=".14" />
                <stop offset="1" stopColor={color} stopOpacity=".08" />
              </radialGradient>
            ) : null;
          })}
          {(["supporting", "counter"] as const).map((kind) => {
            const pole = shownPole(kind);
            const color =
              kind === "supporting"
                ? proposalColor.likely_include
                : proposalColor.likely_exclude;
            return pole ? (
              <radialGradient
                key={`halo-${kind}`}
                id={`${clipId}-halo-${kind}`}
                gradientUnits="userSpaceOnUse"
                cx={pole.x}
                cy={pole.y}
                r={radius * 5}
              >
                <stop offset="0" stopColor={color} stopOpacity=".32" />
                <stop offset="1" stopColor={color} stopOpacity="0" />
              </radialGradient>
            ) : null;
          })}
          <linearGradient id={`${clipId}-lean`} x1="0" x2="1" y1="0" y2="0">
            {[0, 0.25, 0.5, 0.75, 1].map((t) => (
              <stop
                key={t}
                offset={t}
                stopColor={divergingLean(
                  leanSpan[0] + t * (leanSpan[1] - leanSpan[0]),
                )}
              />
            ))}
          </linearGradient>
          {shownRadialPole && (
            <radialGradient
              id={`${clipId}-surface`}
              gradientUnits="userSpaceOnUse"
              cx={shownRadialPole.x}
              cy={shownRadialPole.y}
              r={Math.max(width, plotHeight) * 0.62}
            >
              <stop offset="0" stopColor="#f4f5fc" />
              <stop offset="1" stopColor="#ffffff" />
            </radialGradient>
          )}
        </defs>
        {shownRadialPole && (
          <rect
            x="0"
            y={captionHeight - 4}
            width={width}
            height={plotHeight - captionHeight + 4}
            fill={`url(#${clipId}-surface)`}
          />
        )}

        <g clipPath={`url(#${clipId})`}>
          <g data-testid="field-zoom" transform={view.toString()}>
            <g data-testid="field-rings" pointerEvents="none">
              {shownRadialPole &&
                referenceLevels.map((level) => {
                  const r = layout.toRadius(pathDistance(level));
                  return (
                    <g key={level}>
                      <circle
                        cx={shownRadialPole.x}
                        cy={shownRadialPole.y}
                        r={r}
                        fill="none"
                        stroke={GRID}
                        strokeWidth="1"
                        vectorEffect="non-scaling-stroke"
                      />
                      <text
                        x={shownRadialPole.x}
                        y={shownRadialPole.y - r + 8}
                        textAnchor="middle"
                        fontSize="7"
                        fill={MUTED}
                      >
                        {level}
                      </text>
                    </g>
                  );
                })}
              {mode === "bipolar" &&
                shownPole("supporting") &&
                shownPole("counter") && (
                  <line
                    x1={0}
                    x2={width}
                    y1={shownPole("supporting")!.y}
                    y2={shownPole("supporting")!.y}
                    stroke={AXIS}
                    strokeWidth="1"
                  />
                )}
              {(["supporting", "counter"] as const).map((kind) => {
                const pole = shownPole(kind),
                  r = shownGate(kind);
                const gate = kind === "supporting" ? gates.change : gates.keep;
                if (!pole || !r || gate === null) return null;
                return (
                  <g key={kind} data-testid={`field-gate-${kind}`}>
                    <circle
                      data-testid={`field-gate-ring-${kind}`}
                      cx={pole.x}
                      cy={pole.y}
                      r={r}
                      fill={`url(#${clipId}-glow-${kind})`}
                      stroke={
                        kind === "supporting"
                          ? direction.change.line
                          : direction.keep.line
                      }
                      strokeOpacity=".5"
                      strokeWidth="1.3"
                      vectorEffect="non-scaling-stroke"
                      style={
                        mode === "bipolar"
                          ? { mixBlendMode: "multiply" }
                          : undefined
                      }
                    />
                    {shownRadialPole && (
                      <text
                        x={pole.x}
                        y={pole.y - r + 8}
                        textAnchor="middle"
                        fontSize="7"
                        fill={MUTED}
                      >
                        {gate} gate
                      </text>
                    )}
                  </g>
                );
              })}
            </g>

            <g data-testid="field-regions">
              {regions.map(
                (region) =>
                  region && (
                    <path
                      key={rows[region.index].key}
                      className="field-fade-in"
                      data-testid="field-context-region"
                      data-lean={leans[region.index].toFixed(2)}
                      d={region.d}
                      transform={region.transform}
                      fill={leanFill(leans[region.index])}
                      fillOpacity={1}
                      stroke={leanInk(leans[region.index])}
                      strokeWidth={hoverRow === region.index ? 1.6 : 1}
                      vectorEffect="non-scaling-stroke"
                    />
                  ),
              )}
            </g>

            <g
              ref={brushRef}
              data-testid="field-brush"
              onMouseMove={(event) => {
                if (!brushRef.current) return;
                const [x, y] = pointer(event.nativeEvent, brushRef.current);
                const region = regions.find((item) => item?.contains(x, y));
                setHoverRow(region ? region.index : null);
              }}
              onMouseLeave={() => setHoverRow(null)}
            />

            <g data-testid="field-edges" pointerEvents="none">
              {edges.map((edge) => {
                const child = byId.get(edge.child),
                  parent = byId.get(edge.parent);
                if (!child || !parent) return null;
                const touches =
                  threadFocus !== null &&
                  (edge.child === threadFocus || edge.parent === threadFocus);
                const dim = highlightActive
                  ? !(lit(edge.child) || lit(edge.parent))
                  : groupSelection &&
                    !(
                      selectedIds.has(edge.child) ||
                      selectedIds.has(edge.parent)
                    );
                return (
                  <line
                    key={edge.key}
                    data-testid="field-edge"
                    data-emphasised={touches || undefined}
                    x1={child.x}
                    y1={child.y}
                    x2={parent.x}
                    y2={parent.y}
                    stroke={
                      touches
                        ? edge.kind === "supporting"
                          ? proposalColor.likely_include
                          : proposalColor.likely_exclude
                        : evidencePath
                    }
                    strokeWidth={
                      0.6 +
                      1.8 * Math.sqrt(edge.uses / maxUses) +
                      (touches ? 0.6 : 0)
                    }
                    strokeOpacity={touches ? 0.6 : dim ? 0.05 : 0.55}
                    strokeLinecap="round"
                    vectorEffect="non-scaling-stroke"
                  />
                );
              })}
              {tracedNode?.supporting_witness && (
                <path
                  data-testid="field-trace-supporting"
                  d={
                    line()(
                      pathPoints(tracedNode.supporting_witness.path_case_ids),
                    ) ?? ""
                  }
                  fill="none"
                  stroke={proposalColor.likely_include}
                  strokeWidth="2"
                  strokeLinejoin="round"
                  strokeLinecap="round"
                  vectorEffect="non-scaling-stroke"
                />
              )}
              {tracedNode?.counterexample_witness && (
                <path
                  data-testid="field-trace-counter"
                  d={
                    line()(
                      pathPoints(
                        tracedNode.counterexample_witness.path_case_ids,
                      ),
                    ) ?? ""
                  }
                  fill="none"
                  stroke={proposalColor.likely_exclude}
                  strokeWidth="2"
                  strokeLinejoin="round"
                  strokeLinecap="round"
                  vectorEffect="non-scaling-stroke"
                />
              )}
            </g>

            <g data-testid="field-poles" pointerEvents="none">
              {(["supporting", "counter"] as const).map((kind) => {
                const pole = shownPole(kind);
                if (!pole) return null;
                const count =
                  kind === "supporting"
                    ? inference.positive_example_ids.length
                    : inference.counterexample_ids.length;
                return (
                  <circle
                    key={kind}
                    cx={pole.x}
                    cy={pole.y}
                    r={radius * (count > 1 ? 5.4 : 4)}
                    fill={`url(#${clipId}-halo-${kind})`}
                  />
                );
              })}
            </g>

            <g data-testid="field-region-labels">
              {labelLayouts.map((item) => {
                const row = rows[item.index];
                const lean = leans[item.index];
                const textX = item.badge + BADGE_GAP;
                const rowY = item.lines.length * NAME_LINE + 1.5;
                return (
                  <g
                    key={row.key}
                    data-testid="field-context-label"
                    transform={`translate(${item.x0} ${item.top})${view.k !== 1 ? ` scale(${1 / view.k})` : ""}`}
                    role="button"
                    tabIndex={0}
                    aria-label={`Select ${row.label.toLowerCase()}: ${row.title}, ${row.nodes.length} ${row.nodes.length === 1 ? "cell" : "cells"}`}
                    className="cursor-pointer outline-none focus-visible:outline-2 focus-visible:outline-sky-500"
                    opacity={highlightActive ? 0.35 : 1}
                    onClick={() => selectLayout(row, item)}
                    onKeyDown={(event) => {
                      if (event.key === "Enter" || event.key === " ") {
                        event.preventDefault();
                        selectLayout(row, item);
                      }
                    }}
                  >
                    <title>{describeLayout(row)}</title>
                    <rect
                      x="-2"
                      y="-1.5"
                      width={item.width + 4}
                      height={item.height + 2}
                      fill="transparent"
                    />
                    <rect
                      x="0"
                      y="0.5"
                      width={item.badge}
                      height="11"
                      rx="3"
                      fill={leanFill(lean)}
                      stroke={leanInk(lean)}
                      strokeWidth="1"
                    />
                    <text
                      x={item.badge / 2}
                      y="8.8"
                      textAnchor="middle"
                      fontSize="7.5"
                      fontWeight="800"
                      fill={leanText(lean)}
                    >
                      {row.letter}
                    </text>
                    <text
                      x={textX}
                      y="8.5"
                      fontSize="9"
                      fontWeight="800"
                      fill={leanText(lean)}
                      stroke="#ffffff"
                      strokeWidth="3"
                      strokeLinejoin="round"
                      paintOrder="stroke"
                    >
                      {item.lines.map((text, index) => (
                        <tspan key={index} x={textX} dy={index ? NAME_LINE : 0}>
                          {text}
                        </tspan>
                      ))}
                    </text>
                    {item.shown > 0 && (
                      <g
                        data-testid="field-layout-row"
                        transform={`translate(${textX} ${rowY})`}
                      >
                        <rect
                          x="-1.5"
                          y="-1.5"
                          width={item.rowWidth + 3}
                          height={item.box + 3}
                          rx="1.5"
                          fill="#ffffff"
                          fillOpacity=".9"
                        />
                        {Array.from({ length: item.shown }, (_, column) => {
                          const value = column === row.layout?.valueColumn;
                          return (
                            <rect
                              key={column}
                              data-value-column={value || undefined}
                              x={column * (item.box + 1)}
                              y="0"
                              width={item.box}
                              height={item.box}
                              rx=".8"
                              fill={value ? leanText(lean) : "#ffffff"}
                              stroke={value ? leanText(lean) : "#b8c0c9"}
                              strokeWidth=".7"
                            />
                          );
                        })}
                      </g>
                    )}
                    <text
                      x={textX + (item.rowWidth ? item.rowWidth + 5 : 0)}
                      y={rowY + Math.max(item.box, 5) - 0.5}
                      fontSize="7"
                      fill={MUTED}
                      stroke="#ffffff"
                      strokeWidth="2.5"
                      strokeLinejoin="round"
                      paintOrder="stroke"
                    >
                      {item.counts}
                    </text>
                  </g>
                );
              })}
            </g>

            <g data-testid="field-points">
              {(threadFocus
                ? [...shownPlaced].sort((a, b) => layer(a) - layer(b))
                : shownPlaced
              ).map((item) => {
                const node = item.node,
                  state = caseBoundaryState(working, node.case_id),
                  caseItem = cases.get(node.case_id);
                const teaching =
                  state.teachingLabel === "positive_example"
                    ? "supporting example"
                    : state.teachingLabel === "counterexample"
                      ? "counterexample"
                      : "no teaching role";
                const selected = selectedIds.has(node.case_id);
                const primary = node.case_id === selectedCaseId;
                const r = item.teacher ? radius + 2.5 : radius;
                const order = inference.nodes.indexOf(node);
                const bold = node.case_id === threadFocus;
                const joinedBy = joined.get(node.case_id);
                const joinColour =
                  joinedBy === "counter"
                    ? proposalColor.likely_exclude
                    : proposalColor.likely_include;
                const dimmed = highlightActive
                  ? !lit(node.case_id) && !joinedBy
                  : groupSelection && !selected;
                const tabbable =
                  everyTabbable ||
                  primary ||
                  firstOfSuggestion.has(node.case_id);
                const show = (event: { currentTarget: SVGGElement }) => {
                  const own = event.currentTarget.getBoundingClientRect(),
                    frame = containerRef.current?.getBoundingClientRect();
                  setHovered({
                    id: node.case_id,
                    x: own.left - (frame?.left ?? 0) + own.width / 2,
                    y: own.top - (frame?.top ?? 0),
                  });
                  onHoverCase?.(node.case_id);
                };
                const hide = () => {
                  setHovered(null);
                  onHoverCase?.(null);
                };
                return (
                  <g
                    key={node.case_id}
                    role="button"
                    data-testid={`spectrum-case-${node.case_id}`}
                    data-case-id={node.case_id}
                    data-suggestion={node.suggestion}
                    data-authorization={state.membership}
                    data-teaching={state.teachingLabel ?? "none"}
                    data-seed={node.case_id === seedId || undefined}
                    data-preview-changed={
                      previewChangedIds?.has(node.case_id) ?? false
                    }
                    data-reach={item.reach}
                    data-joined={joinedBy}
                    data-differs={outliers.has(node.case_id) || undefined}
                    data-differs-handled={
                      outliers.has(node.case_id)
                        ? handled(node.case_id)
                        : undefined
                    }
                    aria-label={`Inspect ${caseItem?.surface_value ?? node.case_id}; human ${humanWord[state.membership]}; ${teaching}; machine ${node.suggestion.replaceAll("_", " ")}`}
                    aria-pressed={selected}
                    tabIndex={tabbable ? 0 : -1}
                    transform={`translate(${item.x} ${item.y})`}
                    opacity={
                      (dimmed ? 0.16 : 1) *
                      (nodeMotion.entering.has(node.case_id)
                        ? nodeMotion.progress
                        : 1)
                    }
                    className="cursor-pointer outline-none focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-sky-500"
                    onMouseEnter={show}
                    onFocus={show}
                    onMouseLeave={hide}
                    onBlur={hide}
                    onClick={() => onCaseSelect(node.case_id)}
                    onKeyDown={(event) => {
                      if (event.key === "Enter" || event.key === " ") {
                        event.preventDefault();
                        onCaseSelect(node.case_id);
                      }
                      if (
                        event.key === "ArrowRight" ||
                        event.key === "ArrowDown"
                      ) {
                        const next = inference.nodes[order + 1];
                        if (next) onCaseSelect(next.case_id);
                      }
                      if (
                        event.key === "ArrowLeft" ||
                        event.key === "ArrowUp"
                      ) {
                        const previous = inference.nodes[order - 1];
                        if (previous) onCaseSelect(previous.case_id);
                      }
                    }}
                  >
                    <circle
                      r={
                        item.teacher
                          ? Math.max(item.hit ?? 12, r + 2)
                          : (item.hit ?? 12)
                      }
                      fill="transparent"
                    />
                    {selected && (
                      <circle
                        data-testid={`field-selected-${node.case_id}`}
                        r={r + 4.4}
                        fill={selection}
                        fillOpacity=".12"
                        stroke={selection}
                        strokeWidth={primary ? 1.5 : 1}
                        strokeOpacity={primary ? 1 : 0.75}
                      />
                    )}
                    {primary && !selected && (
                      <circle
                        r={r + 4.6}
                        fill="none"
                        stroke={selection}
                        strokeWidth="1.1"
                      />
                    )}
                    {joinedBy && (
                      <circle
                        data-testid={`field-joined-${node.case_id}`}
                        r={r + 3.2}
                        fill={joinColour}
                        fillOpacity=".08"
                        stroke={joinColour}
                        strokeWidth="1"
                        strokeOpacity=".6"
                        pointerEvents="none"
                      />
                    )}
                    {bold && (
                      <circle
                        data-testid={`field-emphasis-${node.case_id}`}
                        r={r + 3.6}
                        fill={hoverFocus}
                        fillOpacity=".1"
                        stroke={hoverFocus}
                        strokeWidth="2.2"
                        pointerEvents="none"
                      />
                    )}
                    <circle r={r + 1.8} fill={SURFACE} />
                    {ringFor(node, r + 0.9, bold ? 2 : 1)}
                    {glyphCore(r, state.membership)}
                    {node.case_id === seedId && state.teachingLabel && (
                      <g data-testid="field-seed-marker" pointerEvents="none">
                        <circle
                          r={r + 3.1}
                          fill="none"
                          stroke={INK}
                          strokeWidth=".9"
                          strokeDasharray="2.2 1.6"
                        />
                        <text
                          x={r + 4.5}
                          y={-r - 2.5}
                          fontSize="7.5"
                          fontWeight="700"
                          fill={INK}
                          stroke="#ffffff"
                          strokeWidth="2.5"
                          strokeLinejoin="round"
                          paintOrder="stroke"
                        >
                          seed
                        </text>
                      </g>
                    )}
                    {previewChangedIds?.has(node.case_id) && (
                      <circle
                        r={r + 3.6}
                        fill="none"
                        stroke={attention}
                        strokeWidth="1.2"
                      />
                    )}
                    {outliers.has(node.case_id) &&
                      (handled(node.case_id) ? (
                        <circle
                          data-testid={`field-differs-${node.case_id}`}
                          cx={r * 0.85}
                          cy={-r * 0.85}
                          r={2.1}
                          fill="#ffffff"
                          stroke={DIFFERS}
                          strokeWidth="1.1"
                          pointerEvents="none"
                        />
                      ) : (
                        <circle
                          data-testid={`field-differs-${node.case_id}`}
                          cx={r * 0.85}
                          cy={-r * 0.85}
                          r={2.3}
                          fill={DIFFERS}
                          stroke="#ffffff"
                          strokeWidth=".9"
                          pointerEvents="none"
                        />
                      ))}
                  </g>
                );
              })}
            </g>
          </g>
        </g>

        <g
          data-testid="field-legend"
          transform={`translate(10 ${plotHeight + 9})`}
          fontSize="11"
          fill={INK_2}
        >
          {/* Change / Review / Keep are keyed by the clickable counts above the field. */}
          {mode === "bipolar" && (
            <g transform={`translate(0 ${leanBeside ? 0 : 51})`}>
              <title>
                Ring colours show the machine's share of Change and Keep
                support.
              </title>
              <path
                d={
                  arc()({
                    innerRadius: 3.3,
                    outerRadius: 5.5,
                    startAngle: 0,
                    endAngle: Math.PI * 1.2,
                  }) ?? ""
                }
                transform="translate(6 0)"
                fill={proposalColor.likely_include}
              />
              <path
                d={
                  arc()({
                    innerRadius: 3.3,
                    outerRadius: 5.5,
                    startAngle: Math.PI * 1.2,
                    endAngle: Math.PI * 2,
                  }) ?? ""
                }
                transform="translate(6 0)"
                fill={proposalColor.likely_exclude}
              />
              <text x="16" y="4">
                Support share
              </text>
            </g>
          )}
          <g
            transform={`translate(${leanBeside && mode === "bipolar" ? 120 : 0} 0)`}
          >
            <title>
              Thicker paths mean more cells rely on the same evidence.
            </title>
            <line
              x1="0"
              x2="14"
              y1="0"
              y2="0"
              stroke={evidencePath}
              strokeWidth="2.5"
            />
            <text x="19" y="4">
              Path width = cells
            </text>
          </g>
          {outliers.size > 0 && (
            <g
              transform={`translate(${leanBeside ? (mode === "bipolar" ? 310 : 190) : 135} 0)`}
            >
              <title>
                {handledCount} of {outliers.size} possible errors handled;
                filled marks still need review, outlined marks are handled.
              </title>
              <circle cx="4" cy="0" r="3.3" fill={DIFFERS} />
              <circle
                cx="14"
                cy="0"
                r="3.3"
                fill="#ffffff"
                stroke={DIFFERS}
                strokeWidth="1.3"
              />
              <text data-testid="field-suspected-legend" x="22" y="4">
                Possible errors · {handledCount}/{outliers.size} handled
              </text>
            </g>
          )}
          <g transform="translate(0 17)">
            <g>
              <title>
                A filled centre is a human decision; an empty centre is undecided.
              </title>
              <circle cx="4" cy="0" r="3.3" fill={humanFill.included} />
              <circle
                cx="14"
                cy="0"
                r="3.3"
                fill="#ffffff"
                stroke={undecidedStroke}
                strokeWidth="1.2"
              />
              <text x="22" y="4">
                Decided / undecided
              </text>
            </g>
            {seedId && inference.positive_example_ids.includes(seedId) && <g transform="translate(155 0)">
              <title>The dashed ring marks the seed: the cell corrected in View 3.</title>
              <circle cx="4" cy="0" r="3.6" fill="none" stroke={INK} strokeWidth=".9" strokeDasharray="2.2 1.6" />
              <text x="12" y="4">Seed</text>
            </g>}
            {(previewChangedIds?.size ?? 0) > 0 && <g data-testid="field-changed-legend" transform="translate(210 0)">
              <title>The outlined ring marks cells whose proposed status changed after the last teaching or scope change.</title>
              <circle cx="5" cy="0" r="2.6" fill="#ffffff" stroke={undecidedStroke} strokeWidth="1" />
              <circle cx="5" cy="0" r="5" fill="none" stroke={attention} strokeWidth="1.2" />
              <text x="14" y="4">Changed status</text>
            </g>}
          </g>
        </g>
        {mode !== "untaught" &&
          <LeanLegend
            x0={leanBeside ? width - 10 - LEAN_LEGEND_W : 10}
            y0={leanBeside ? 6 : plotHeight + (mode === "bipolar" ? 73 : 56)}
            rows={rows}
            leans={leans}
            leanSpan={leanSpan}
            leanEnds={leanEnds}
            leanExplain={leanExplain}
            gradientId={`${clipId}-lean`}
          />}
      </svg>

      {mode !== "untaught" && (
        <>
          <Tooltip
            arrow
            placement="bottom-start"
            title={
              <div className="text-[11px] leading-snug">
                <p className="m-0">{captionPlain}</p>
                {gateLines.map((line) => (
                  <p
                    key={line.kind}
                    className="m-0 mt-1 flex items-center gap-1.5"
                  >
                    <span
                      aria-hidden="true"
                      className="inline-block h-[2px] w-3 shrink-0"
                      style={{
                        background:
                          line.kind === "supporting"
                            ? proposalColor.likely_include
                            : proposalColor.likely_exclude,
                      }}
                    />
                    {line.text}
                  </p>
                ))}
              </div>
            }
          >
            <button
              type="button"
              data-testid="field-caption-info"
              aria-label="How to read the evidence field"
              className="absolute left-2 top-1.5 z-10 grid h-5 w-5 cursor-help place-items-center rounded-full border border-slate-200/80 bg-white/95 text-slate-400 hover:text-slate-600"
            >
              <Info size={13} />
            </button>
          </Tooltip>
          <span data-testid="field-caption" className="sr-only">
            {[captionPlain, ...gateLines.map((line) => line.text)].join(". ")}
          </span>
        </>
      )}

      {tooltip &&
        hovered &&
        (() => {
          // A compact chart, one bar per gate the machine applies: each value on a 0-1 track with a
          // tick at its gate, full colour when it passes and pale when it does not.
          const agreement = neighbourhoodAgreement(tooltip.node, inference);
          type Bar = {
            key: string;
            label: string;
            value: number | null;
            color: string;
            gates: Array<{ at: number; color: string; above: boolean }>;
            text?: string;
          };
          const bars: Bar[] = [
            ...(mode !== "counter"
              ? [
                  {
                    key: "connection-s",
                    label: mode === "bipolar" ? "Link to ✓" : "Connection",
                    value:
                      tooltip.node.positive_connection > 0
                        ? tooltip.node.positive_connection
                        : null,
                    color: proposalColor.likely_include,
                    gates:
                      gates.change !== null
                        ? [{ at: gates.change, color: INK, above: true }]
                        : [],
                    text:
                      tooltip.node.positive_connection > 0
                        ? undefined
                        : "no path",
                  },
                ]
              : []),
            ...(mode !== "supporting"
              ? [
                  {
                    key: "connection-c",
                    label: mode === "bipolar" ? "Link to ✗" : "Connection",
                    value:
                      tooltip.node.negative_connection > 0
                        ? tooltip.node.negative_connection
                        : null,
                    color: proposalColor.likely_exclude,
                    gates:
                      gates.keep !== null
                        ? [{ at: gates.keep, color: INK, above: true }]
                        : [],
                    text:
                      tooltip.node.negative_connection > 0
                        ? undefined
                        : "no path",
                  },
                ]
              : []),
            ...(learned
              ? [
                  {
                    key: "share",
                    label: "Model similarity score",
                    value: tooltip.node.include_support,
                    color: proposalColor.likely_include,
                    gates: [
                      ...(learnedGate("supporting") !== null
                        ? [
                            {
                              at: learnedGate("supporting")!,
                              color: proposalColor.likely_include,
                              above: true,
                            },
                          ]
                        : []),
                      ...(learnedGate("counter") !== null
                        ? [
                            {
                              at: learnedGate("counter")!,
                              color: proposalColor.likely_exclude,
                              above: false,
                            },
                          ]
                        : []),
                    ],
                  },
                ]
              : tooltip.share !== null
                ? [
                    {
                      key: "share",
                      label: "Model similarity score",
                      value: tooltip.share,
                      color: proposalColor.likely_include,
                      gates: [],
                    },
                  ]
                : []),
            ...(agreement.value !== null
              ? [
                  {
                    key: "agreement",
                    label: "Agreement",
                    value: agreement.value,
                    color: AGREEMENT,
                    gates:
                      agreement.gate !== null
                        ? [{ at: agreement.gate, color: INK, above: true }]
                        : [],
                  },
                ]
              : []),
          ];
          const passes = (bar: Bar) =>
            bar.value !== null &&
            bar.gates.every((gate) =>
              gate.above ? bar.value! >= gate.at : true,
            );
          const state = tooltip.state;
          return (
            <div
              role="tooltip"
              data-testid="field-tooltip"
              className="pointer-events-none absolute z-20 w-[196px] rounded-lg border border-black/10 bg-white px-2 py-1.5 text-[9px] leading-tight text-[#52514e] shadow-[0_6px_18px_rgba(15,23,42,.14)]"
              style={{
                left: Math.max(4, Math.min(width - 202, hovered.x - 98)),
                ...(hovered.y > plotHeight / 2
                  ? { bottom: height - hovered.y + 10 }
                  : { top: hovered.y + 24 }),
              }}
            >
              <p className="m-0 flex min-w-0 items-baseline justify-between gap-1.5">
                <span className="truncate text-[10.5px] font-bold text-[#0b0b0b]">
                  {tooltip.item?.surface_value ?? tooltip.node.case_id}
                </span>
                <span className="shrink-0 truncate text-[8.5px] text-slate-400">
                  row {tooltip.item?.row_index ?? "?"}
                  {rowValues(tooltip.item)[0]
                    ? ` · ${rowValues(tooltip.item)[0]}`
                    : ""}
                </span>
              </p>
              {outliers.get(tooltip.node.case_id) &&
                (() => {
                  const odd = outliers.get(tooltip.node.case_id)!;
                  return (
                    <p
                      data-testid="field-tooltip-differs"
                      className="m-0 mt-0.5 text-[8.5px] leading-tight"
                      style={{ color: DIFFERS }}
                    >
                      <b>
                        Suspected error
                        {handled(tooltip.node.case_id) ? " · handled" : ""}:
                      </b>{" "}
                      linked to <b>{odd.label}</b>, but its{" "}
                      {odd.basis === "column" ? "table column" : "table family"}{" "}
                      is mostly <b>{odd.majorityLabel}</b> ({odd.majorityCount}{" "}
                      of {odd.total})
                    </p>
                  );
                })()}
              <div
                className="mt-1 grid gap-[3px]"
                data-testid="field-tooltip-bars"
              >
                {bars.map((bar) => (
                  <div
                    key={bar.key}
                    data-bar={bar.key}
                    data-passes={passes(bar)}
                    className="grid grid-cols-[76px_minmax(0,1fr)_24px] items-center gap-1"
                  >
                    {/* Labels wrap rather than truncate ("Model similarity score"). */}
                    <span className="whitespace-normal leading-tight text-slate-500">
                      {bar.label}
                    </span>
                    <span className="relative h-[6px] rounded-full bg-slate-100">
                      {bar.value !== null && (
                        <span
                          className="absolute inset-y-0 left-0 rounded-full"
                          style={{
                            width: `${Math.max(3, bar.value * 100)}%`,
                            background: bar.color,
                            opacity: passes(bar) ? 1 : 0.4,
                          }}
                        />
                      )}
                      {bar.gates.map((gate) => (
                        <span
                          key={gate.at}
                          className="absolute -inset-y-[2px] w-[1.5px]"
                          style={{
                            left: `calc(${gate.at * 100}% - 0.75px)`,
                            background: gate.color,
                          }}
                        />
                      ))}
                    </span>
                    <span className="text-right font-semibold tabular-nums text-[#0b0b0b]">
                      {bar.value !== null ? fmt(bar.value) : (bar.text ?? "–")}
                    </span>
                  </div>
                ))}
              </div>
              <p className="m-0 mt-1.5 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[8.5px] [&>span]:whitespace-nowrap">
                <span className="inline-flex items-center gap-1">
                  <span
                    aria-hidden="true"
                    className="h-2 w-2 rounded-full border-[1.5px] bg-white"
                    style={{
                      borderColor: proposalColor[tooltip.node.suggestion],
                    }}
                  />
                  <strong className="text-[#0b0b0b]">
                    Machine {proposalWord[tooltip.node.suggestion]}
                  </strong>
                </span>
                <span className="inline-flex items-center gap-1">
                  <span
                    aria-hidden="true"
                    className="h-2 w-2 rounded-full"
                    style={
                      state.membership === "undecided"
                        ? { border: `1px solid ${undecidedStroke}` }
                        : { background: humanFill[state.membership] }
                    }
                  />
                  Human {humanWord[state.membership]}
                  {state.teachingLabel
                    ? ` · ${state.teachingLabel === "positive_example" ? "supporting" : "counter"}`
                    : ""}
                </span>
              </p>
              <span className="sr-only">{tooltip.node.reason}</span>
            </div>
          );
        })()}

      {card && cardCounts && (
        <div
          data-testid="field-selection-card"
          role="dialog"
          aria-label={`Selection: ${card.label}`}
          className="absolute z-30 w-[208px] rounded-lg border border-black/10 bg-white p-2 text-[10px] text-[#52514e] shadow-[0_8px_22px_rgba(15,23,42,.16)]"
          style={{
            left: Math.max(4, Math.min(width - 214, card.x + 8)),
            top: Math.max(4, Math.min(plotHeight - 112, card.y - 8)),
          }}
        >
          <div className="flex items-start justify-between gap-1">
            <p className="m-0 font-bold text-[#0b0b0b]">{card.label}</p>
            <button
              type="button"
              aria-label="Close selection"
              className="leading-none text-slate-400 hover:text-slate-700"
              onClick={() => setCard(null)}
            >
              <X size={14} />
            </button>
          </div>
          <div
            className="mt-1 flex h-[6px] overflow-hidden rounded-full bg-slate-100"
            aria-hidden="true"
          >
            {cardCounts.machine.map((count, index) =>
              count ? (
                <span
                  key={index}
                  className="h-full border-r-2 border-white last:border-r-0"
                  style={{
                    width: `${(count / Math.max(1, card.ids.length)) * 100}%`,
                    background: proposalColor[suggestions[index]],
                  }}
                />
              ) : null,
            )}
          </div>
          <p className="m-0 mt-1">
            Machine: {cardCounts.machine[0]} change · {cardCounts.machine[1]}{" "}
            review · {cardCounts.machine[2]} keep
          </p>
          {cardCounts.editable.length < card.ids.length && (
            <p className="m-0 text-[9px] text-slate-400">
              {card.ids.length - cardCounts.editable.length} outside the
              editable review region stay unchanged
            </p>
          )}
          <div className="mt-1.5 grid grid-cols-2 gap-1">
            {(
              [
                ["included", "Include"],
                ["excluded", "Exclude"],
              ] as const
            ).map(([membership, label]) => (
              <button
                key={membership}
                type="button"
                disabled={
                  decisionsDisabled || !cardCounts.editable.length || !onDecide
                }
                onClick={() => {
                  onDecide?.(cardCounts.editable, membership);
                  setCard(null);
                }}
                className="rounded-md border border-slate-200 px-1 py-0.5 text-[9.5px] font-semibold text-[#0b0b0b] hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40"
              >
                {label} {cardCounts.editable.length}
              </button>
            ))}
          </div>
          <p className="m-0 mt-1 text-[8.5px] text-slate-400">
            Explicit human decisions. Accepting machine proposals still goes
            through Approve Scope.
          </p>
        </div>
      )}
    </div>
  );
}
