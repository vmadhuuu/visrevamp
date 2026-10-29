import {
  contourDensity,
  forceCollide,
  forceSimulation,
  forceX,
  forceY,
  geoPath,
  scaleLinear,
  select,
  zoom,
  zoomIdentity,
  type ZoomBehavior,
  type ZoomTransform,
} from "d3";
import { hexbin } from "d3-hexbin";
import type { EntityHighlightSets } from "./entityHighlight";
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import type {
  AnnotationCase,
  GlobalSemanticMap,
  ProvisionalPattern,
  SemanticLandscapeCluster,
  SemanticMapPoint,
} from "../types";
import {
  caseBoundaryState,
  type WorkingBoundary,
} from "../state/boundaryState";
import {
  bodyText,
  cx,
  labelText,
} from "../styles/boundaryUi";
import {
  buildNeighborhoodDisplayLabels,
  readableNeighborhoodLabel,
} from "./neighborhoodLabels";
import { rankRelatedRecords } from "../lib/recordComparison";
import {
  direction,
  humanColor,
  undecidedStroke,
} from "../styles/semanticColors";

type Props = {
  cases: AnnotationCase[];
  patterns: ProvisionalPattern[];
  points: SemanticMapPoint[];
  // Optional corpus-scale context: a pre-aggregated density map over the *entire* dataset (not just
  // this review region's own points), already projected into the same coordinate space by the
  // backend. Absent, still-loading, or unavailable for this dataset all mean the same thing here —
  // fall back to the region's own local points, exactly as before.
  globalMap?: GlobalSemanticMap | null;
  activeSurfaceValue: string;
  correctionActive: boolean;
  working: WorkingBoundary;
  selectedIds: Set<string>;
  primarySelectedCaseId: string | null;
  focusedPatternId: string | null;
  filteredCaseIds?: Set<string> | null;
  // The entity inspected or chosen in View 4. Cases already linked to it get an outline ring and
  // cases that list it as a cached candidate get a small dot. These are secondary inspection marks
  // only: they never recolour a point, so they cannot be read as a proposal or an authorization.
  entityHighlight?: EntityHighlightSets | null;
  onCaseSelect: (caseId: string, additive: boolean) => void;
  onPatternFocus: (pattern: ProvisionalPattern) => void;
};
const ENTITY_HIGHLIGHT = "#7c3aed";
type TooltipBar = { label: string; value: number; color: string };
type Tooltip = {
  x: number;
  y: number;
  title: string;
  lines: string[];
  // Present only for the corpus hex tooltip: a small distribution chart of this
  // bin's neighborhood breakdown, replacing the old "Dominant… / Also present…"
  // text. `total` is the bin's full count, used to turn each bar into a share.
  bars?: TooltipBar[];
  total?: number;
} | null;
type PixelPoint = { x: number; y: number };
// Not itself a cluster — the fold-in bucket for neighborhoods beyond the tooltip
// chart's row cap. Deliberately outside clusterLabelColors: it must never be
// mistaken for one more real neighborhood hue.
const OTHER_NEIGHBORHOOD_COLOR = "#94a3b8";
const TOOLTIP_CHART_MAX_ROWS = 5;
type CorpusHexSource = {
  x: number;
  y: number;
  count: number;
  clusterId: string;
};
type CorpusHexCell = {
  x: number;
  y: number;
  count: number;
  clusterId: string;
  clusterCounts: [string, number][];
};

const fallbackSize = { width: 900, height: 410 };
const clusterColors = [
  "#bfe8c8",
  "#d8d2f3",
  "#c7ecee",
  "#f4dfc1",
  "#dceebc",
  "#f2cad8",
  "#cbdcf2",
  "#f4c8b4",
  "#c8e4df",
  "#e2d7c5",
];
const clusterLabelColors = [
  "#159447",
  "#6b7280",
  "#168995",
  "#c57b18",
  "#769922",
  "#c4437d",
  "#3f70b6",
  "#cc6945",
  "#7c3f98",
  "#8a704b",
];
// Deliberately darker than a "light tint" default: these are the cases actually under review, and
// they need to read clearly against both the white canvas and the (intentionally much fainter)
// corpus backdrop behind them — contrast is the point, not subtlety.
const stateStyle = {
  included: { fill: humanColor.included, stroke: "#134682" },
  excluded: { fill: humanColor.excluded, stroke: "#7f2725" },
  deferred: { fill: humanColor.deferred, stroke: "#5f5e59" },
  undecided: { fill: "#fff", stroke: undecidedStroke },
};
// Recurring cases are an inspection cue, not a boundary decision. Keep them visible above the
// hexbins without giving a dense group the visual weight of opaque black marks.
const recurringCaseStyle = { fill: "#596b7d", stroke: "none" };
const normalizedSurface = (value: string) =>
  value.trim().toLocaleLowerCase().replace(/\s+/g, " ");
const displayEntity = (point: SemanticMapPoint) =>
  point.current_entity?.label ??
  point.current_entity?.entity_id ??
  "No stored entity";
const truncate = (value: string, maximum: number) =>
  value.length <= maximum
    ? value
    : `${value.slice(0, Math.max(1, maximum - 1))}…`;
const compactCount = (value: number) =>
  Intl.NumberFormat("en", {
    notation: "compact",
    maximumFractionDigits: 1,
  }).format(value);

// Nested translucent fills for each contextual neighborhood's soft density halo — replaces the old
// hex tiling, which at this component's scale only ever re-rendered the same handful of review cases
// a second time as corpus texture.
const CLUSTER_HALO_ALPHAS = [0.09, 0.14, 0.2];
// The corpus is contextual backdrop, not an inspectable 84k-point layer. Fixed-area hexbins remove
// overplotting; hue identifies the dominant topic and fill intensity identifies the count. Review
// task cases remain separate, accessible SVG circles above this Canvas layer.
const CORPUS_HEX_RADIUS = 8;
const CORPUS_HEX_MIN_ALPHA = 0.2;
const CORPUS_HEX_MAX_ALPHA = 0.8;
const CORPUS_HEX_OUTLINE_PX = 0.85;
const CORPUS_HEX_OUTLINE_ALPHA = 0.82;
const CORPUS_HEX_HIT_PATH = `${Array.from({ length: 6 }, (_, index) => {
  const angle = Math.PI / 6 + (index * Math.PI) / 3;
  const x = Math.cos(angle) * CORPUS_HEX_RADIUS;
  const y = Math.sin(angle) * CORPUS_HEX_RADIUS;
  return `${index ? "L" : "M"}${x},${y}`;
}).join("")}Z`;

const traceHexagon = (
  context: CanvasRenderingContext2D,
  x: number,
  y: number,
  radius: number,
) => {
  context.beginPath();
  for (let index = 0; index < 6; index += 1) {
    const angle = Math.PI / 6 + (index * Math.PI) / 3;
    const px = x + Math.cos(angle) * radius;
    const py = y + Math.sin(angle) * radius;
    if (index === 0) context.moveTo(px, py);
    else context.lineTo(px, py);
  }
  context.closePath();
};

export function RepairContextMapView({
  cases,
  patterns,
  points,
  globalMap,
  activeSurfaceValue,
  correctionActive,
  working,
  selectedIds,
  primarySelectedCaseId,
  focusedPatternId,
  filteredCaseIds,
  entityHighlight,
  onCaseSelect,
  onPatternFocus,
}: Props) {
  const containerRef = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const svgRef = useRef<SVGSVGElement>(null);
  const zoomRef = useRef<ZoomBehavior<SVGSVGElement, unknown> | null>(null);
  const [size, setSize] = useState(fallbackSize);
  const [transform, setTransform] = useState<ZoomTransform>(zoomIdentity);
  const transformRef = useRef<ZoomTransform>(zoomIdentity);
  const [tooltip, setTooltip] = useState<Tooltip>(null);
  const [focusedGlobalCluster, setFocusedGlobalCluster] = useState<
    string | null
  >(null);
  const showCorpusBackdrop = true;

  useLayoutEffect(() => {
    const element = containerRef.current;
    if (!element) return;
    const update = (width: number, height: number) => {
      if (width >= 1 && height >= 1)
        setSize({ width: Math.round(width), height: Math.round(height) });
    };
    update(element.clientWidth, element.clientHeight);
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(([entry]) =>
      update(entry.contentRect.width, entry.contentRect.height),
    );
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  const caseById = useMemo(
    () => new Map(cases.map((item) => [item.annotation_id, item])),
    [cases],
  );
  // When a corpus-scale projection exists for this dataset, prefer it: `review_case_points` are
  // these exact cases, already placed in the *same* coordinate space as the corpus density map and
  // labeled from the corpus's own (better-differentiated) topic clusters instead of this one
  // region's small, sometimes-degenerate pattern labels. Otherwise fall back to the region's own
  // local points, unchanged from before.
  const corpusAvailable = Boolean(
    globalMap?.available && globalMap.review_case_points.length,
  );
  const densityCountLabel =
    typeof globalMap?.metadata.density_count_label === "string"
      ? globalMap.metadata.density_count_label
      : "annotation count";
  const clusterCountScope = densityCountLabel.includes("sampled")
    ? "sample"
    : "corpus";
  // `review_case_points` is scoped to the dataset's entire review queue (every region's cases,
  // repositioned into the shared global coordinate space), not just this one region — the backend
  // builds it that way on purpose, so the projection stays consistent if you switch regions. Narrow
  // it to this region's own cases here, once, rather than letting the wider set quietly flow into
  // the legend count, the cluster-label presence check, and the declutter math.
  const reviewPoints = corpusAvailable
    ? globalMap!.review_case_points.filter((point) =>
        caseById.has(point.case_id),
      )
    : points;
  const hasReviewPoints = reviewPoints.length > 0;

  useEffect(() => {
    const svg = svgRef.current;
    if (!svg) return;
    const behavior = zoom<SVGSVGElement, unknown>()
      .scaleExtent([1, 7])
      .filter((event) => {
        const target = event.target as Element | null;
        return (
          !target?.closest('[role="button"]') &&
          !event.button &&
          (!event.ctrlKey || event.type === "wheel")
        );
      })
      .translateExtent([
        [-size.width * 0.4, -size.height * 0.4],
        [size.width * 1.4, size.height * 1.4],
      ])
      .extent([
        [0, 0],
        [size.width, size.height],
      ])
      .on("zoom", (event) => {
        transformRef.current = event.transform;
        setTransform(event.transform);
      });
    zoomRef.current = behavior;
    // A remounted SVG starts without D3's transform. Restore the transform shared with Canvas.
    select(svg)
      .call(behavior)
      .call(behavior.transform, transformRef.current)
      .on("dblclick.zoom", null);
    return () => {
      select(svg).on(".zoom", null);
      zoomRef.current = null;
    };
  }, [hasReviewPoints, size]);

  const xScale = useMemo(
    () =>
      scaleLinear()
        .domain([0, 1])
        .range([36, Math.max(37, size.width - 36)]),
    [size.width],
  );
  const yScale = useMemo(
    () =>
      scaleLinear()
        .domain([0, 1])
        .range([30, Math.max(31, size.height - 30)]),
    [size.height],
  );

  const clusters = useMemo<SemanticLandscapeCluster[]>(() => {
    if (corpusAvailable) {
      // Keep the complete corpus neighborhood vocabulary visible. The selected task may occupy
      // only a subset, but hiding the other labels makes the semantic landscape look incomplete.
      return globalMap!.clusters;
    }
    return patterns.flatMap((pattern) => {
      const members = reviewPoints.filter((point) =>
        pattern.case_ids.includes(point.case_id),
      );
      const first = members[0];
      return first
        ? [
            {
              cluster_id: pattern.pattern_id,
              label: first.cluster_label || pattern.label,
              center_x: first.cluster_center_x,
              center_y: first.cluster_center_y,
              annotation_count: members.length,
              table_count: new Set(members.map((point) => point.table_id)).size,
              common_context_terms: first.common_context_terms,
            },
          ]
        : [];
    });
  }, [corpusAvailable, globalMap, patterns, reviewPoints]);
  const colorByCluster = useMemo(
    () =>
      new Map(
        clusters.map((cluster, index) => [
          cluster.cluster_id,
          clusterColors[index % clusterColors.length],
        ]),
      ),
    [clusters],
  );
  const neighborhoodLabelByCluster = useMemo(
    () => buildNeighborhoodDisplayLabels(clusters),
    [clusters],
  );
  // A stable color per *global* cluster id (not just the ones present in this region) so the corpus
  // backdrop's colors mean the same thing if you revisit or compare across regions. Uses the more
  // saturated label palette rather than the pale halo palette — at this component's low backdrop
  // alpha, a pale base color reads as barely-there regardless of alpha, so it needs the darker set.
  const corpusClusterColor = useMemo(
    () =>
      new Map(
        (globalMap?.clusters ?? []).map((cluster, index) => [
          cluster.cluster_id,
          clusterLabelColors[index % clusterLabelColors.length],
        ]),
      ),
    [globalMap],
  );
  const corpusClusterById = useMemo(
    () =>
      new Map(
        (globalMap?.clusters ?? []).map((cluster) => [
          cluster.cluster_id,
          cluster,
        ]),
      ),
    [globalMap],
  );
  const corpusHexes = useMemo<CorpusHexCell[]>(() => {
    if (!corpusAvailable || !globalMap) return [];
    const targetCorpus = globalMap.target_corpus;
    const source: CorpusHexSource[] = targetCorpus?.xs.length
      ? targetCorpus.xs.map((x, index) => ({
          x,
          y: targetCorpus.ys[index] ?? 0.5,
          count: 1,
          clusterId:
            globalMap.clusters[targetCorpus.cluster_indices[index] ?? -1]
              ?.cluster_id ?? "unknown",
        }))
      : globalMap.landscape_points.map((cell) => ({
          x: cell.x,
          y: cell.y,
          count: cell.annotation_count,
          clusterId: cell.dominant_cluster_id,
        }));
    const layout = hexbin<CorpusHexSource>()
      .x((item) => xScale(item.x))
      .y((item) => yScale(item.y))
      .radius(CORPUS_HEX_RADIUS)
      .extent([
        [0, 0],
        [size.width, size.height],
      ]);
    return layout(source).map((bin) => {
      const counts = new Map<string, number>();
      let count = 0;
      for (const item of bin) {
        count += item.count;
        counts.set(
          item.clusterId,
          (counts.get(item.clusterId) ?? 0) + item.count,
        );
      }
      const clusterCounts = [...counts].sort(
        (left, right) => right[1] - left[1] || left[0].localeCompare(right[0]),
      );
      const clusterId = clusterCounts[0]?.[0] ?? "unknown";
      return { x: bin.x, y: bin.y, count, clusterId, clusterCounts };
    });
  }, [corpusAvailable, globalMap, size.height, size.width, xScale, yScale]);
  const activeMention = normalizedSurface(activeSurfaceValue);

  // Projected contextual positions are used for inspection, never boundary inference.
  const basePositions = useMemo(() => {
    const map = new Map<string, PixelPoint>();
    for (const point of reviewPoints)
      map.set(point.case_id, { x: xScale(point.x), y: yScale(point.y) });
    return map;
  }, [reviewPoints, xScale, yScale]);
  // A light collision-avoidance nudge so semantically-adjacent cases don't render as fully-overlapping
  // markers — same forceX/forceY/forceCollide idiom already used below for cluster label placement,
  // just anchored tightly (0.85) so points stay essentially at their true position.
  const nudgedPositions = useMemo(() => {
    const nodes = reviewPoints.map((point) => {
      const anchor = basePositions.get(point.case_id) ?? {
        x: xScale(point.x),
        y: yScale(point.y),
      };
      return {
        caseId: point.case_id,
        anchorX: anchor.x,
        anchorY: anchor.y,
        x: anchor.x,
        y: anchor.y,
      };
    });
    forceSimulation(nodes)
      .force(
        "x",
        forceX<(typeof nodes)[number]>((node) => node.anchorX).strength(0.85),
      )
      .force(
        "y",
        forceY<(typeof nodes)[number]>((node) => node.anchorY).strength(0.85),
      )
      .force("collide", forceCollide<(typeof nodes)[number]>(5.4))
      .stop()
      .tick(120);
    return new Map(
      nodes.map((node) => [node.caseId, { x: node.x, y: node.y }]),
    );
  }, [basePositions, reviewPoints, xScale, yScale]);

  const displayPoints = useMemo(
    () =>
      reviewPoints.flatMap((point) => {
        const item = caseById.get(point.case_id);
        if (!item) return [];
        const position = nudgedPositions.get(point.case_id) ??
          basePositions.get(point.case_id) ?? {
            x: xScale(point.x),
            y: yScale(point.y),
          };
        return [{ ...point, px: position.x, py: position.y, item }];
      }),
    [basePositions, caseById, nudgedPositions, reviewPoints, xScale, yScale],
  );
  const relatedCaseCountByCluster = useMemo(() => {
    const counts = new Map<string, number>();
    for (const point of displayPoints)
      counts.set(point.cluster_id, (counts.get(point.cluster_id) ?? 0) + 1);
    return counts;
  }, [displayPoints]);
  const recurrencePoints = useMemo(
    () =>
      displayPoints.filter(
        (point) => normalizedSurface(point.surface_value) === activeMention,
      ),
    [activeMention, displayPoints],
  );
  const recordRelationshipLinks = useMemo(() => {
    const focus = displayPoints.find(
      (point) => point.case_id === primarySelectedCaseId,
    );
    if (!focus) return [];
    const sameNeighborhood = displayPoints.filter(
      (point) =>
        point.case_id !== focus.case_id &&
        point.cluster_id === focus.cluster_id,
    );
    const pool = sameNeighborhood.length
      ? sameNeighborhood
      : displayPoints.filter((point) => point.case_id !== focus.case_id);
    const pointById = new Map(pool.map((point) => [point.case_id, point]));
    return rankRelatedRecords(
      focus.item,
      pool.map((point) => point.item),
    )
      .slice(0, 7)
      .flatMap(({ candidate, relationship }) => {
        const target = pointById.get(candidate.annotation_id);
        return target ? [{ source: focus, target, relationship }] : [];
      });
  }, [displayPoints, primarySelectedCaseId]);
  const relationshipLinkedIds = useMemo(
    () => new Set(recordRelationshipLinks.map((link) => link.target.case_id)),
    [recordRelationshipLinks],
  );
  const focusedReviewCaseIds = useMemo(
    () =>
      new Set(
        patterns.find((pattern) => pattern.pattern_id === focusedPatternId)
          ?.case_ids ?? [],
      ),
    [focusedPatternId, patterns],
  );

  const k = transform.k;
  const labelPositions = useMemo(() => {
    const centroids = new Map<string, { x: number; y: number; n: number }>();
    for (const point of displayPoints) {
      const entry = centroids.get(point.cluster_id) ?? { x: 0, y: 0, n: 0 };
      entry.x += point.px;
      entry.y += point.py;
      entry.n += 1;
      centroids.set(point.cluster_id, entry);
    }
    const nodes = clusters.map((cluster, clusterIndex) => {
      const centroid = centroids.get(cluster.cluster_id);
      const anchor = centroid
        ? { x: centroid.x / centroid.n, y: centroid.y / centroid.n }
        : { x: xScale(cluster.center_x), y: yScale(cluster.center_y) };
      const label =
        neighborhoodLabelByCluster.get(cluster.cluster_id) ?? cluster.label;
      return {
        clusterIndex,
        anchorX: anchor.x,
        anchorY: anchor.y,
        x: anchor.x,
        y: anchor.y,
        radius: Math.max(34, label.length * 3.2),
      };
    });
    forceSimulation(nodes)
      .force(
        "x",
        forceX<(typeof nodes)[number]>((node) => node.anchorX).strength(0.28),
      )
      .force(
        "y",
        forceY<(typeof nodes)[number]>((node) => node.anchorY).strength(0.28),
      )
      .force(
        "collision",
        forceCollide<(typeof nodes)[number]>((node) => node.radius)
          .strength(0.9)
          .iterations(3),
      )
      .stop()
      .tick(80);
    return new Map(
      nodes.map((node) => [
        node.clusterIndex,
        {
          x: Math.max(52, Math.min(size.width - 52, node.x)),
          y: Math.max(24, Math.min(Math.max(24, size.height - 70), node.y)),
        },
      ]),
    );
  }, [
    clusters,
    displayPoints,
    neighborhoodLabelByCluster,
    size,
    xScale,
    yScale,
  ]);

  // Soft kernel-density halo per contextual neighborhood — an organic, continuous read of "where
  // this cluster's cases sit" in place of the old discrete hex tiling.
  const clusterHaloFeatures = useMemo(
    () =>
      clusters.map((cluster) => {
        const memberPoints = displayPoints
          .filter((point) => point.cluster_id === cluster.cluster_id)
          .map((point) => ({ x: point.px, y: point.py }));
        if (!memberPoints.length) return null;
        const bandwidth = Math.max(22, Math.min(size.width, size.height) / 14);
        try {
          return contourDensity<PixelPoint>()
            .x((d) => d.x)
            .y((d) => d.y)
            .size([size.width, size.height])
            .bandwidth(bandwidth)
            .thresholds(3)(memberPoints);
        } catch {
          return null;
        }
      }),
    [clusters, displayPoints, size.height, size.width],
  );

  useEffect(() => {
    const canvas = canvasRef.current;
    const context = canvas?.getContext("2d");
    if (!canvas || !context) return;
    const pixelRatio = Math.max(1, window.devicePixelRatio || 1);
    canvas.width = Math.max(1, Math.round(size.width * pixelRatio));
    canvas.height = Math.max(1, Math.round(size.height * pixelRatio));
    context.setTransform(pixelRatio, 0, 0, pixelRatio, 0, 0);
    context.clearRect(0, 0, size.width, size.height);
    context.save();
    context.translate(transform.x, transform.y);
    context.scale(transform.k, transform.k);

    // Corpus-scale density backdrop, drawn first (furthest back). Fixed-area hexbins aggregate
    // overlapping corpus targets; intensity, not mark area, represents the annotation count.
    if (corpusAvailable && showCorpusBackdrop && corpusHexes.length) {
      const maximumCount = Math.max(
        1,
        ...corpusHexes.map((cell) => cell.count),
      );
      for (const cell of corpusHexes) {
        const density = Math.sqrt(cell.count / maximumCount);
        context.globalAlpha =
          CORPUS_HEX_MIN_ALPHA +
          density * (CORPUS_HEX_MAX_ALPHA - CORPUS_HEX_MIN_ALPHA);
        context.fillStyle = corpusClusterColor.get(cell.clusterId) ?? "#64748b";
        // The Canvas context already applies the map's zoom transform. Keep the radius in map
        // coordinates so centers and hex dimensions scale together and the packed field does not
        // break into separated islands while zooming.
        traceHexagon(context, cell.x, cell.y, CORPUS_HEX_RADIUS);
        context.fill();
        context.globalAlpha = CORPUS_HEX_OUTLINE_ALPHA;
        context.strokeStyle = "#ffffff";
        context.lineWidth = CORPUS_HEX_OUTLINE_PX / transform.k;
        context.lineJoin = "round";
        context.stroke();
      }
    }

    const haloPath = geoPath(null, context);
    clusters.forEach((cluster, clusterIndex) => {
      const bands = clusterHaloFeatures[clusterIndex];
      if (!bands) return;
      const dimmed =
        focusedGlobalCluster !== null &&
        focusedGlobalCluster !== cluster.cluster_id;
      context.fillStyle = colorByCluster.get(cluster.cluster_id) ?? "#cbd5e1";
      bands.forEach((band, bandIndex) => {
        if (bandIndex >= CLUSTER_HALO_ALPHAS.length) return;
        context.globalAlpha =
          CLUSTER_HALO_ALPHAS[bandIndex] * (dimmed ? 0.3 : 1);
        context.beginPath();
        haloPath(band);
        context.fill();
      });
    });

    context.restore();
    context.globalAlpha = 1;
  }, [
    clusterHaloFeatures,
    clusters,
    colorByCluster,
    corpusAvailable,
    corpusClusterColor,
    corpusHexes,
    focusedGlobalCluster,
    hasReviewPoints,
    showCorpusBackdrop,
    size,
    transform,
  ]);

  const zoomToCluster = (cluster: SemanticLandscapeCluster) => {
    if (!svgRef.current || !zoomRef.current) return;
    const members = displayPoints.filter(
      (point) => point.cluster_id === cluster.cluster_id,
    );
    const positions = members.length
      ? members.map((point) => ({ x: point.px, y: point.py }))
      : corpusHexes
          .filter((cell) => cell.clusterId === cluster.cluster_id)
          .map((cell) => ({ x: cell.x, y: cell.y }));
    if (!positions.length) return;
    const minX = Math.min(...positions.map((point) => point.x));
    const maxX = Math.max(...positions.map((point) => point.x));
    const minY = Math.min(...positions.map((point) => point.y));
    const maxY = Math.max(...positions.map((point) => point.y));
    const spanX = Math.max(120, maxX - minX + 80);
    const spanY = Math.max(100, maxY - minY + 80);
    const nextK = Math.min(
      4.5,
      Math.max(1.35, 0.82 / Math.max(spanX / size.width, spanY / size.height)),
    );
    const next = zoomIdentity
      .translate(size.width / 2, size.height / 2)
      .scale(nextK)
      .translate(-(minX + maxX) / 2, -(minY + maxY) / 2);
    setFocusedGlobalCluster(cluster.cluster_id);
    select(svgRef.current).call(zoomRef.current.transform, next);
  };
  // Explore can open a task before the refreshed corpus includes its coordinates. Keep the
  // measured container mounted so its observer works before, during, and after that interval.
  if (!hasReviewPoints)
    return (
      <div
        ref={containerRef}
        className="relative h-full w-full overflow-hidden bg-white"
      >
        <div className="flex h-full items-center justify-center text-sm text-slate-500">
          Semantic coordinates are unavailable for this stored region.
        </div>
      </div>
    );
  const patternByCase = new Map(
    patterns.flatMap((pattern) =>
      pattern.case_ids.map((caseId) => [caseId, pattern] as const),
    ),
  );
  const clusterLabelNodes = clusters.map((cluster, clusterIndex) => {
    const position = labelPositions.get(clusterIndex) ?? {
      x: xScale(cluster.center_x),
      y: yScale(cluster.center_y),
    };
    const focused = focusedGlobalCluster === cluster.cluster_id;
    const relatedCaseCount =
      relatedCaseCountByCluster.get(cluster.cluster_id) ?? 0;
    // Match the saturated topic hue used by this cluster's corpus hexbins. The white text outline
    // below preserves legibility where a label crosses dense or differently colored cells.
    const labelColor =
      corpusClusterColor.get(cluster.cluster_id) ??
      clusterLabelColors[clusterIndex % clusterLabelColors.length];
    const countLabel = corpusAvailable
      ? `${compactCount(cluster.annotation_count)} ${clusterCountScope}${relatedCaseCount ? ` · ${relatedCaseCount.toLocaleString()} related` : ""}`
      : `${relatedCaseCount.toLocaleString()} related ${relatedCaseCount === 1 ? "case" : "cases"}`;
    const fallbackPattern = patterns.find(
      (pattern) => pattern.pattern_id === cluster.cluster_id,
    );
    const activate = () => {
      if (fallbackPattern) onPatternFocus(fallbackPattern);
      else zoomToCluster(cluster);
    };
    return (
      <g
        key={cluster.cluster_id}
        data-testid={`semantic-cluster-${cluster.cluster_id}`}
        role="button"
        tabIndex={0}
        className="cursor-pointer outline-none"
        opacity={focusedGlobalCluster && !focused ? 0.28 : 1}
        transform={`translate(${position.x},${position.y})`}
        onClick={(event) => {
          event.stopPropagation();
          activate();
        }}
        onKeyDown={(event) => {
          if (event.key === "Enter" || event.key === " ") activate();
        }}
      >
        <text
          textAnchor="middle"
          fontSize={10.5 / k}
          fontWeight="850"
          fill={labelColor}
          stroke="#ffffff"
          strokeWidth={4.6 / k}
          paintOrder="stroke"
        >
          <tspan x="0">
            {truncate(
              neighborhoodLabelByCluster.get(cluster.cluster_id) ??
                readableNeighborhoodLabel(cluster.label),
              31,
            )}
          </tspan>
          <tspan
            x="0"
            dy={9 / k}
            fontSize={7.6 / k}
            fontWeight="650"
            opacity="0.9"
          >
            {countLabel}
          </tspan>
        </text>
        {focused && <circle cy={15 / k} r={2.2 / k} fill={labelColor} />}
      </g>
    );
  });

  return (
    <div
      ref={containerRef}
      className="relative h-full w-full overflow-hidden bg-white"
    >
      <canvas
        ref={canvasRef}
        data-testid="repair-context-field-layer"
        data-cluster-count={clusters.length}
        data-corpus-hex-count={corpusHexes.length}
        data-corpus-hex-outline="thin-white"
        className="pointer-events-none absolute inset-0 h-full w-full"
        role="img"
        aria-label={`${corpusAvailable && showCorpusBackdrop ? "Corpus density context and " : ""}contextual neighborhood halos for the review region`}
      />
      <svg
        ref={svgRef}
        data-testid="semantic-context-map"
        role="group"
        aria-label="Review Context Map for the selected review task"
        className="absolute inset-0"
        viewBox={`0 0 ${size.width} ${size.height}`}
        width="100%"
        height="100%"
        onMouseLeave={() => setTooltip(null)}
      >
        <g transform={transform.toString()}>
          {corpusAvailable && showCorpusBackdrop && (
            <g data-testid="corpus-hex-hover-layer">
              {corpusHexes.map((cell, index) => {
                const labelFor = (clusterId: string) =>
                  readableNeighborhoodLabel(
                    neighborhoodLabelByCluster.get(clusterId) ??
                      corpusClusterById.get(clusterId)?.label ??
                      "Mixed context",
                  );
                // clusterCounts is already sorted dominant-first (see corpusHexes above).
                // Cap the chart at a handful of rows and fold the long tail into "Other"
                // rather than cycling in more hues or letting the tooltip overflow.
                const shown = cell.clusterCounts.slice(
                  0,
                  TOOLTIP_CHART_MAX_ROWS,
                );
                const otherCount = cell.clusterCounts
                  .slice(TOOLTIP_CHART_MAX_ROWS)
                  .reduce((sum, [, count]) => sum + count, 0);
                const bars: TooltipBar[] = [
                  ...shown.map(([clusterId, count]) => ({
                    label: labelFor(clusterId),
                    value: count,
                    color: corpusClusterColor.get(clusterId) ?? "#64748b",
                  })),
                  ...(otherCount > 0
                    ? [
                        {
                          label: "Other",
                          value: otherCount,
                          color: OTHER_NEIGHBORHOOD_COLOR,
                        },
                      ]
                    : []),
                ];
                const densityTitle = densityCountLabel.includes("sampled")
                  ? `${cell.count.toLocaleString()} sampled ${cell.count === 1 ? "target" : "targets"}`
                  : `${cell.count.toLocaleString()} corpus ${cell.count === 1 ? "annotation" : "annotations"}`;
                // The visual tooltip is a chart; this stays the plain-text equivalent for
                // anything (a screen reader, a test) that reads the mark's aria-label
                // instead of hovering to see bars.
                const breakdownText = bars
                  .map(
                    (bar) =>
                      `${bar.label} ${Math.round((bar.value / Math.max(1, cell.count)) * 100)}%`,
                  )
                  .join(", ");
                const showTooltip = (clientX: number, clientY: number) =>
                  setTooltip({
                    x: clientX,
                    y: clientY,
                    title: densityTitle,
                    bars,
                    total: cell.count,
                    lines: [
                      "Aggregated density bin — not an individual review case",
                    ],
                  });
                return (
                  <path
                    key={`${cell.x}:${cell.y}`}
                    data-testid={`corpus-hex-hit-${index}`}
                    data-annotation-count={cell.count}
                    data-dominant-cluster={cell.clusterId}
                    d={CORPUS_HEX_HIT_PATH}
                    transform={`translate(${cell.x},${cell.y})`}
                    fill="transparent"
                    stroke="none"
                    pointerEvents="all"
                    aria-label={`${densityTitle}; neighborhood breakdown: ${breakdownText}; aggregated density bin`}
                    onMouseEnter={(event) =>
                      showTooltip(event.clientX, event.clientY)
                    }
                    onMouseMove={(event) =>
                      showTooltip(event.clientX, event.clientY)
                    }
                    onMouseLeave={() => setTooltip(null)}
                  />
                );
              })}
            </g>
          )}
          <g data-testid="recurrence-overlay-layer" />
          <g
            data-testid="record-relationship-lens"
            aria-label="Observable relationships from the selected record to related records in its contextual neighborhood"
          >
            {recordRelationshipLinks.map((link, index) => {
              const x1 = link.source.px;
              const y1 = link.source.py;
              const x2 = link.target.px;
              const y2 = link.target.py;
              const midpointX = (x1 + x2) / 2;
              const midpointY = (y1 + y2) / 2;
              const dx = x2 - x1;
              const dy = y2 - y1;
              const length = Math.max(1, Math.hypot(dx, dy));
              const bend = ((index % 3) - 1) * 9;
              const controlX = midpointX - (dy / length) * bend;
              const controlY = midpointY + (dx / length) * bend;
              const relationColor = link.relationship.sharedFields.length
                ? "#2e7d65"
                : link.relationship.sameEntity
                  ? "#6d5bd0"
                  : link.relationship.sameMention
                    ? "#4b7fa8"
                    : "#94a3b8";
              const relationLabel =
                [
                  link.relationship.sameMention ? "same mention" : "",
                  link.relationship.sameEntity ? "same stored entity" : "",
                  link.relationship.sharedFields.length
                    ? `${link.relationship.sharedFields.length} exact shared context ${link.relationship.sharedFields.length === 1 ? "field" : "fields"}`
                    : "",
                ]
                  .filter(Boolean)
                  .join(", ") || "same contextual neighborhood";
              return (
                <path
                  key={link.target.case_id}
                  data-testid={`record-relationship-link-${link.target.case_id}`}
                  d={`M${x1},${y1} Q${controlX},${controlY} ${x2},${y2}`}
                  fill="none"
                  stroke={relationColor}
                  strokeWidth={
                    (1.15 +
                      Math.min(3, link.relationship.sharedFields.length) *
                        0.45) /
                    k
                  }
                  strokeDasharray={
                    relationLabel === "same contextual neighborhood"
                      ? `${3 / k} ${3 / k}`
                      : undefined
                  }
                  strokeOpacity=".55"
                  pointerEvents="none"
                  aria-label={`${link.target.surface_value}: ${relationLabel}`}
                >
                  <title>{`${link.target.surface_value} · ${relationLabel}`}</title>
                </path>
              );
            })}
          </g>
          <g data-testid="cluster-label-layer">{clusterLabelNodes}</g>
          <g data-testid="annotation-case-layer">
            {displayPoints.map((point) => {
              const state = caseBoundaryState(working, point.case_id);
              const isSelected = selectedIds.has(point.case_id);
              const isPrimarySelected = point.case_id === primarySelectedCaseId;
              const isRecurring =
                normalizedSurface(point.surface_value) === activeMention;
              const isRelationshipLinked = relationshipLinkedIds.has(
                point.case_id,
              );
              const entityLinked = Boolean(
                entityHighlight?.linkedIds.has(point.case_id),
              );
              const entityCandidate =
                !entityLinked &&
                Boolean(entityHighlight?.candidateIds.has(point.case_id));
              const highlightRecurring =
                isRecurring && recurrencePoints.length > 1;
              const outsideBoundaryFilter = Boolean(
                filteredCaseIds && !filteredCaseIds.has(point.case_id),
              );
              const faded =
                outsideBoundaryFilter ||
                (focusedReviewCaseIds.size > 0 &&
                  !focusedReviewCaseIds.has(point.case_id)) ||
                (!isRecurring &&
                  !isRelationshipLinked &&
                  !entityLinked &&
                  !entityCandidate &&
                  recurrencePoints.length > 1);
              const baseRadius = isPrimarySelected
                ? 6.8
                : isSelected
                  ? 5.2
                  : !highlightRecurring && state.membership === "deferred"
                    ? 2.2
                    : 4.2;
              // Grow review cases with zoom, but more slowly than the hex field. Constant-size
              // points looked tiny beside enlarged hexes; full scaling made dense case groups
              // overwhelm their labels. Square-root scaling preserves both visibility and context.
              const radius = baseRadius / Math.sqrt(k);
              const marker = isPrimarySelected
                ? { fill: "#e85038", stroke: "#a72f25" }
                : correctionActive &&
                    (state.membership === "included" ||
                      state.membership === "excluded")
                  ? stateStyle[state.membership]
                  : highlightRecurring
                    ? recurringCaseStyle
                    : stateStyle[state.membership];
              const labelVisible = !isPrimarySelected && isSelected && k >= 3.5;
              // Opacity communicates interaction emphasis only. The API does not expose
              // similarity to the selected case, and projected 2D distance is not a safe
              // substitute for similarity in the original contextual representation.
              const markerOpacity = faded
                ? outsideBoundaryFilter
                  ? 0.09
                  : 0.16
                : isPrimarySelected ||
                    isSelected ||
                    state.membership === "included" ||
                    state.membership === "excluded"
                  ? 1
                  : highlightRecurring
                    ? 0.74
                    : isRelationshipLinked || entityLinked || entityCandidate
                      ? 0.82
                      : 0.52;
              return (
                <g
                  key={point.case_id}
                  data-testid={`pattern-case-${point.case_id}`}
                  data-review-marker="true"
                  data-entity-highlight={
                    entityLinked
                      ? "linked"
                      : entityCandidate
                        ? "candidate"
                        : undefined
                  }
                  data-primary-selected={isPrimarySelected}
                  role="button"
                  aria-pressed={isSelected}
                  tabIndex={0}
                  aria-label={`${point.surface_value}; individual review case overlaid above corpus density; ${state.membership}; ${neighborhoodLabelByCluster.get(point.cluster_id) ?? readableNeighborhoodLabel(point.cluster_label)}; review priority ${Math.round(point.risk_priority * 100)}`}
                  className="cursor-pointer outline-none"
                  transform={`translate(${point.px},${point.py})`}
                  opacity={markerOpacity}
                  onClick={(event) => {
                    event.stopPropagation();
                    onCaseSelect(point.case_id, event.shiftKey);
                  }}
                  onDoubleClick={(event) => {
                    event.stopPropagation();
                    const pattern = patternByCase.get(point.case_id);
                    if (pattern) onPatternFocus(pattern);
                  }}
                  onKeyDown={(event) => {
                    if (event.key === "Enter" || event.key === " ")
                      onCaseSelect(point.case_id, event.shiftKey);
                  }}
                  onMouseEnter={(event) =>
                    setTooltip({
                      x: event.clientX,
                      y: event.clientY,
                      title: point.surface_value,
                      lines: [
                        `${neighborhoodLabelByCluster.get(point.cluster_id) ?? readableNeighborhoodLabel(point.cluster_label)} neighborhood`,
                        "Individual review case — overlaid separately above corpus density",
                        // Prefer the served case's link: it carries the Wikidata name when the
                        // map point was stored with only an ID.
                        `Current: ${caseById.get(point.case_id)?.current_predicted_entity?.label ?? displayEntity(point)}`,
                        `Table: ${point.table_id}`,
                        `${state.membership} in current boundary`,
                        ...(entityLinked
                          ? [`Already linked to ${entityHighlight!.label}`]
                          : entityCandidate
                            ? [`Lists ${entityHighlight!.label} as a candidate`]
                            : []),
                      ],
                    })
                  }
                  onMouseLeave={() => setTooltip(null)}
                >
                  {entityLinked && (
                    <circle
                      data-testid={`entity-linked-ring-${point.case_id}`}
                      r={radius + 4.6 / k}
                      fill="none"
                      stroke={ENTITY_HIGHLIGHT}
                      strokeWidth={1.3 / k}
                      pointerEvents="none"
                    />
                  )}
                  {entityCandidate && (
                    <circle
                      data-testid={`entity-candidate-dot-${point.case_id}`}
                      cx={radius * 0.85}
                      cy={-radius * 0.85}
                      r={1.9 / k}
                      fill={ENTITY_HIGHLIGHT}
                      stroke="#fff"
                      strokeWidth={0.6 / k}
                      pointerEvents="none"
                    />
                  )}
                  {state.teachingLabel && (
                    <circle
                      r={radius + 2.1 / k}
                      fill="none"
                      stroke={
                        state.teachingLabel === "positive_example"
                          ? direction.change.human
                          : direction.keep.human
                      }
                      strokeWidth={1.4 / k}
                    />
                  )}
                  <circle
                    r={radius}
                    fill={marker.fill}
                    stroke={marker.stroke}
                    strokeWidth={
                      (isPrimarySelected ||
                      highlightRecurring ||
                      (correctionActive &&
                        (state.membership === "included" ||
                          state.membership === "excluded"))
                        ? 1.8
                        : 1.1) / k
                    }
                  />
                  {labelVisible && (
                    <text
                      data-testid={`pattern-case-value-${point.case_id}`}
                      x={radius + 3 / k}
                      y={3 / k}
                      fontSize={9 / k}
                      fontWeight="800"
                      fill="#26364a"
                      stroke="#ffffff"
                      strokeWidth={2.8 / k}
                      paintOrder="stroke"
                    >
                      {truncate(point.surface_value, 18)}
                    </text>
                  )}
                </g>
              );
            })}
          </g>
        </g>
      </svg>
      {/* Anchored top-right, under the info-icon button (also top-right, in the parent), rather than
        top-left where BoundaryEditorPage's own floating title chip already sits — same corner as
        that title caused this to render invisibly stacked underneath it. */}
      {entityHighlight && (
        <div
          data-testid="entity-highlight-legend"
          className="pointer-events-none absolute bottom-2 left-2 z-10 grid max-w-[calc(100%-16px)] gap-0.5 rounded-lg border border-slate-200/80 bg-white/95 px-2 py-1 text-[9px] leading-tight text-slate-600 shadow-[0_1px_2px_rgba(15,23,42,.04)]"
        >
          <p className="m-0 flex min-w-0 items-center gap-1 font-semibold text-slate-500">
            Inspecting
            <span
              data-testid="entity-highlight-name"
              className="min-w-0 truncate rounded border border-violet-300 bg-violet-50 px-1 py-px font-bold text-violet-800"
            >
              {entityHighlight.label}
            </span>
          </p>
          <p className="m-0 flex flex-wrap items-center gap-x-2">
            <span className="inline-flex items-center gap-1">
              <span
                className="h-2.5 w-2.5 rounded-full border-[1.5px]"
                style={{ borderColor: ENTITY_HIGHLIGHT }}
              />
              Already linked
            </span>
            <span className="inline-flex items-center gap-1">
              <span
                className="h-1.5 w-1.5 rounded-full"
                style={{ background: ENTITY_HIGHLIGHT }}
              />
              Listed as candidate
            </span>
          </p>
        </div>
      )}
      {tooltip && (
        <div
          className="pointer-events-none fixed z-[1500] max-w-[270px] rounded-xl border border-slate-200/80 bg-white px-3 py-2 shadow-[0_4px_12px_rgba(15,23,42,.12)]"
          style={{
            left: Math.min(tooltip.x + 12, window.innerWidth - 290),
            top: Math.min(tooltip.y + 12, window.innerHeight - 140),
          }}
        >
          <b className={cx(bodyText, "font-semibold text-slate-900")}>
            {tooltip.title}
          </b>
          {tooltip.bars && tooltip.bars.length > 0 && (
            <div
              data-testid="corpus-hex-tooltip-chart"
              className="mt-1.5 flex flex-col gap-1"
              role="img"
              aria-hidden="true"
            >
              {(() => {
                const total = Math.max(
                  1,
                  tooltip.total ??
                    tooltip.bars!.reduce((sum, bar) => sum + bar.value, 0),
                );
                // Every row shares one fixed 0–100% domain (this bin's total), not
                // the largest bar — otherwise the top row always fills the track
                // regardless of its actual share, and the rest read relative to it
                // instead of to the whole.
                return tooltip.bars!.map((bar) => {
                  const share = Math.round((bar.value / total) * 100);
                  return (
                    <div key={bar.label} className="flex items-center gap-1.5">
                      {/* Line key, not a filled swatch box — see dataviz interaction spec. */}
                      <span
                        className="h-[3px] w-3 shrink-0 rounded-full"
                        style={{ backgroundColor: bar.color }}
                      />
                      <span className="w-[82px] shrink-0 truncate text-[9px] font-medium text-slate-600">
                        {bar.label}
                      </span>
                      <span className="h-[6px] flex-1 overflow-hidden rounded-full bg-slate-100">
                        <span
                          className="block h-full rounded-r-full"
                          style={{
                            width: `${Math.max(4, share)}%`,
                            backgroundColor: bar.color,
                          }}
                        />
                      </span>
                      <span className="w-8 shrink-0 text-right text-[9px] font-semibold tabular-nums text-slate-700">
                        {share}%
                      </span>
                    </div>
                  );
                });
              })()}
            </div>
          )}
          {tooltip.lines.map((item) => (
            <div key={item} className={cx("mt-0.5", labelText)}>
              {item}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
