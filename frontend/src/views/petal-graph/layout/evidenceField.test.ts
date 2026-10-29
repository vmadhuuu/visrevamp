import { describe, expect, it } from "vitest";
import type {
  AnnotationCase,
  BoundaryInference,
  BoundaryInferenceNode,
  BoundaryTeachingWitness,
} from "../../../types";
import {
  bipolarPoint,
  columnOutliers,
  connectionAt,
  connectionGates,
  contextRows,
  contextSectors,
  fieldMode,
  pathDistance,
  poleSeparation,
  witnessEdges,
} from "./evidenceField";

function node(
  id: string,
  positive: number,
  negative = 0,
  extra: Partial<BoundaryInferenceNode> = {},
): BoundaryInferenceNode {
  return {
    case_id: id,
    suggestion: "unresolved",
    teaching_role: "none",
    include_support: positive,
    exclude_support: negative,
    support_balance: positive - negative,
    evidence_mass: positive + negative,
    positive_connection: positive,
    negative_connection: negative,
    eligible: true,
    reason_code: "fixture",
    reason: "fixture",
    ...extra,
  };
}
const teaching = (
  positive: string[],
  counter: string[],
  decision: Record<string, unknown> = {},
) =>
  ({
    positive_example_ids: positive,
    counterexample_ids: counter,
    parameters: { decision },
  }) as Pick<
    BoundaryInference,
    "positive_example_ids" | "counterexample_ids" | "parameters"
  >;

describe("evidence field geometry", () => {
  it("recovers the backend's path distance from a stored connection strength and back", () => {
    expect(pathDistance(1)).toBe(0);
    expect(pathDistance(0)).toBe(Infinity);
    expect(connectionAt(pathDistance(0.85))).toBeCloseTo(0.85, 12);
    // Path strength is a product of edge weights, so distances add along a path.
    expect(pathDistance(0.9 * 0.8)).toBeCloseTo(
      pathDistance(0.9) + pathDistance(0.8),
      12,
    );
  });

  it("picks the field from the teaching and reads the binding gates from the stored parameters", () => {
    const decision = {
      one_sided_connection: 0.85,
      include_connection: 0.75,
      exclude_connection: 0.7,
    };
    expect(fieldMode(teaching(["s"], []))).toBe("supporting");
    expect(fieldMode(teaching([], ["c"]))).toBe("counter");
    expect(fieldMode(teaching(["s"], ["c"]))).toBe("bipolar");
    expect(fieldMode(teaching([], []))).toBe("untaught");
    expect(connectionGates(teaching(["s"], [], decision))).toEqual({
      change: 0.85,
      keep: null,
    });
    expect(connectionGates(teaching([], ["c"], decision))).toEqual({
      change: null,
      keep: 0.85,
    });
    expect(connectionGates(teaching(["s"], ["c"], decision))).toEqual({
      change: 0.75,
      keep: 0.7,
    });
    // Never assume a gate the inference does not carry.
    expect(
      connectionGates(teaching(["s"], [], { variant: "support" })),
    ).toEqual({ change: null, keep: null });
  });

  it("places a bipolar point at exactly its distance from each pole", () => {
    const separation = 0.3;
    const point = bipolarPoint(0.2, 0.25, separation);
    expect(point.exact).toBe(true);
    expect(Math.hypot(point.x - separation / 2, point.y)).toBeCloseTo(0.2, 10);
    expect(Math.hypot(point.x + separation / 2, point.y)).toBeCloseTo(0.25, 10);
    // Distances that no triangle can satisfy fall back onto the axis and say so.
    expect(bipolarPoint(0.01, 0.9, separation).exact).toBe(false);
  });

  it("separates the poles by the smallest combined distance of an untaught occurrence", () => {
    const nodes = [
      node("s", 1, 0, { teaching_role: "supporting" }),
      node("a", 0.9, 0.8),
      node("b", 0.95, 0.6),
      node("c", 0.5, 0),
    ];
    expect(poleSeparation(nodes)).toBeCloseTo(
      Math.min(
        pathDistance(0.9) + pathDistance(0.8),
        pathDistance(0.95) + pathDistance(0.6),
      ),
      10,
    );
    expect(poleSeparation([node("c", 0.5, 0)])).toBeNull();
  });

  it("rebuilds both evidence trees from witness paths and counts the occurrences relying on each hop", () => {
    const via = (path: string[]): BoundaryTeachingWitness => ({
      teaching_case_id: path[path.length - 1],
      path_case_ids: path,
      connection_strength: 0.8,
      first_hop_channels: {},
      leading_channels: [],
    });
    const nodes = [
      node("a", 0.9, 0, { supporting_witness: via(["a", "hub", "s"]) }),
      node("b", 0.9, 0.5, {
        supporting_witness: via(["b", "hub", "s"]),
        counterexample_witness: via(["b", "c"]),
      }),
      node("hub", 0.95, 0, { supporting_witness: via(["hub", "s"]) }),
    ];
    const edges = witnessEdges(nodes);
    const uses = Object.fromEntries(edges.map((edge) => [edge.key, edge.uses]));
    expect(uses).toEqual({
      "supporting:a>hub": 1,
      "supporting:hub>s": 3,
      "supporting:b>hub": 1,
      "counter:b>c": 1,
    });
  });

  it("sizes context sectors by count and keeps the axis wedge at 12 o'clock empty", () => {
    const sectors = contextSectors(
      [
        { key: "big", count: 30 },
        { key: "small", count: 10 },
      ],
      0.06,
      0.4,
    );
    const big = sectors.get("big")!,
      small = sectors.get("small")!;
    expect(big.end - big.start).toBeGreaterThan(small.end - small.start);
    expect(big.start).toBeGreaterThanOrEqual(0.2);
    expect(small.end).toBeLessThanOrEqual(2 * Math.PI - 0.2 + 1e-9);
  });
});

describe("context rows", () => {
  const item = (id: string, table: string, values: string[]) =>
    ({
      annotation_id: id,
      dataset_id: "d",
      table_id: table,
      surface_value: "J2 League",
      row_context: { values },
      column_context: {},
      table_context: {},
    }) as unknown as AnnotationCase;

  it("places header-rich cells by exact target header and ordered table schema without changing inference nodes", () => {
    const phylum = { ...item("p", "table-one", ["Actinobacteria", "Actinobacteria"]), column_index: 0, column_context: { header: "phylum" }, table_context: { headers: ["phylum", "class"] } } as AnnotationCase;
    const taxonClass = { ...item("c", "table-two", ["Actinobacteria", "Actinobacteria"]), column_index: 1, column_context: { header: "class" }, table_context: { headers: ["phylum", "class"] } } as AnnotationCase;
    const nodes = [node("p", 0.9), node("c", 0.4)];
    const rows = contextRows(nodes, new Map([["p", phylum], ["c", taxonClass]]));
    expect(rows.map(row => row.label).sort()).toEqual(["Layout A", "Layout B"]);
    // Same schema, different target column: each group is named by its own column.
    expect(rows.map(row => row.title).sort()).toEqual(["class", "phylum"]);
    expect(rows.flatMap(row => row.nodes)).toHaveLength(nodes.length);
    expect(nodes.map(item => item.suggestion)).toEqual(["unresolved", "unresolved"]);
  });

  it("keeps cells with the same target header in separate petals when their source schemas differ", () => {
    const cases = new Map<string, AnnotationCase>([
      ["a", { ...item("a", "t1", ["Actinobacteria", "Bacteria"]), column_index: 0, column_context: { header: "phylum" }, table_context: { headers: ["phylum", "kingdom"] } } as AnnotationCase],
      ["b", { ...item("b", "t2", ["Actinobacteria", "soil"]), column_index: 0, column_context: { header: "phylum" }, table_context: { headers: ["phylum", "habitat"] } } as AnnotationCase],
    ]);
    const nodes = [node("a", 0.9, 0, { suggestion: "likely_include" }), node("b", 0.3, 0, { suggestion: "unresolved" })];
    const rows = contextRows(nodes, cases);
    expect(rows).toHaveLength(2);
    // Same target header, different schemas: the column only one schema has tells them apart.
    expect(rows.map(row => row.title).sort()).toEqual(["phylum · with habitat", "phylum · with kingdom"]);
    expect(rows.flatMap(row => row.nodes).map(item => item.case_id).sort()).toEqual(["a", "b"]);
    expect(nodes.map(item => item.suggestion)).toEqual(["likely_include", "unresolved"]);
  });

  it("groups headerless tables with the same width and target column into one original layout petal", () => {
    const cases = new Map<string, AnnotationCase>([
      ["a", { ...item("a", "T1", ["J2 League", "2021", "Club A", "1"]), column_index: 0 } as AnnotationCase],
      ["b", { ...item("b", "T2", ["J2 League", "2022", "Club B", "2"]), column_index: 0 } as AnnotationCase],
    ]);
    const rows = contextRows([node("a", 0.9), node("b", 0.4)], cases);
    expect(rows).toHaveLength(1);
    expect(rows[0]).toMatchObject({ title: "Column 1 of 4", tables: 2 });
    expect(rows[0].nodes.map(item => item.case_id)).toEqual(["a", "b"]);
  });

  it("names each group by its table layout and folds the smallest past the limit", () => {
    const cases = new Map<string, AnnotationCase>();
    const nodes: BoundaryInferenceNode[] = [];
    for (let table = 0; table < 5; table += 1) {
      for (let row = 0; row <= table; row += 1) {
        const id = `t${table}-${row}`;
        cases.set(id, {
          ...item(id, `T${table}`, ["J2 League", "2021", `Club ${table}`, "1", ...Array(table).fill("x")]),
          column_index: 0,
        } as AnnotationCase);
        nodes.push(node(id, 0.9));
      }
    }
    const rows = contextRows(nodes, cases, 3);
    expect(rows).toHaveLength(3);
    // Without headers each distinct width is a layout, even across source tables.
    expect(rows[0]).toMatchObject({
      label: "Layout A",
      letter: "A",
      title: "Column 1 of 8",
      tables: 1,
    });
    expect(rows[0].layout).toEqual({
      columns: 8,
      valueColumn: 0,
      headers: null,
    });
    expect(rows[0].example).toBe("“J2 League” · 2021 · Club 4 · 1 · x · x · x · x");
    expect(rows[2]).toMatchObject({
      key: "__rest__",
      label: "+3 layouts",
      title: "3 other layouts",
      layout: null,
    });
    expect(rows[2].nodes).toHaveLength(6);
  });
});

describe("context lean colouring", () => {
  const n = (
    id: string,
    suggestion: BoundaryInferenceNode["suggestion"],
    include = 0,
    exclude = 0,
  ): BoundaryInferenceNode => ({ ...node(id, include, exclude), suggestion });
  it("derives the lean from the context's own outcomes, never from its identity", async () => {
    const { contextLean, leanFill } = await import("./evidenceField");
    expect(
      contextLean(
        [
          n("a", "likely_include"),
          n("b", "likely_include"),
          n("c", "unresolved"),
          n("d", "unresolved"),
        ],
        "supporting",
      ),
    ).toBe(0.5);
    expect(
      contextLean([n("a", "likely_exclude"), n("b", "unresolved")], "counter"),
    ).toBe(-0.5);
    expect(
      contextLean(
        [n("a", "unresolved", 0.9, 0.1), n("b", "unresolved", 0.1, 0.9)],
        "bipolar",
      ),
    ).toBeCloseTo(0, 10);
    expect(
      contextLean([n("a", "unresolved", 0.8, 0.2)], "bipolar"),
    ).toBeCloseTo(0.6, 10);
    // One diverging scale shared with the rest of the interface: neutral grey midpoint, the pale
    // Keep / Change steps at the poles, and a monotone blend in between.
    const { direction } = await import("../../../styles/semanticColors");
    const { rgb } = await import("d3");
    expect(leanFill(0)).toBe(rgb(direction.neutral.pale).toString());
    expect(leanFill(1)).toBe(rgb(direction.change.pale).toString());
    expect(leanFill(-1)).toBe(rgb(direction.keep.pale).toString());
    const blue = (lean: number) =>
      rgb(leanFill(lean)).b - rgb(leanFill(lean)).r;
    expect(blue(0.5)).toBeGreaterThan(blue(0));
    expect(blue(1)).toBeGreaterThan(blue(0.5));
  });
});

describe("neighbourhood agreement", () => {
  it("reads the agreeing side and its own gate, and never invents a value", async () => {
    const { neighbourhoodAgreement } = await import("./evidenceField");
    const decision = { local_consistency: 0.8, exclude_local_consistency: 0.5 };
    const supportingOnly = {
      positive_example_ids: ["s"],
      counterexample_ids: [],
      parameters: { decision },
    };
    const both = {
      positive_example_ids: ["s"],
      counterexample_ids: ["c"],
      parameters: { decision },
    };
    const leaningKeep = node("x", 0.2, 0.8, {
      positive_local_consistency: 0.9,
      negative_local_consistency: 0.3,
    });
    expect(
      neighbourhoodAgreement(
        node("a", 0.9, 0, { positive_local_consistency: 0.97 }),
        supportingOnly,
      ),
    ).toEqual({ value: 0.97, gate: 0.8, side: "supporting" });
    expect(neighbourhoodAgreement(leaningKeep, both)).toEqual({
      value: 0.3,
      gate: 0.5,
      side: "counter",
    });
    expect(
      neighbourhoodAgreement(node("b", 0.9, 0), supportingOnly).value,
    ).toBeNull();
    expect(
      neighbourhoodAgreement(
        node("a", 0.9, 0, { positive_local_consistency: 0.97 }),
        { ...supportingOnly, parameters: {} },
      ).gate,
    ).toBeNull();
  });
});

describe("context names", () => {
  // Same column layout (schema), so cells from different tables form one context.
  const item = (id: string, table: string, values: string[]) =>
    ({
      annotation_id: id,
      dataset_id: "d",
      table_id: table,
      surface_value: "J2 League",
      row_context: { values },
      column_context: { header: "col2" },
      table_context: { headers: ["col0", "col1", "col2"] },
    }) as unknown as AnnotationCase;
  it("wraps long names onto two lines at name boundaries", async () => {
    const { wrapLabel } = await import("./evidenceField");
    expect(wrapLabel("Albirex Niigata · Ventforet Kofu", 18)).toEqual([
      "Albirex Niigata",
      "Ventforet Kofu",
    ]);
    expect(wrapLabel("Tokushima Vortis", 18)).toEqual(["Tokushima Vortis"]);
    // Break between names, never inside one that fits on its own line.
    expect(wrapLabel("Ventforet Kofu · Omiya Ardija", 22)).toEqual([
      "Ventforet Kofu",
      "Omiya Ardija",
    ]);
    expect(wrapLabel("Sagan Tosu · Ventforet Kofu", 25)).toEqual([
      "Sagan Tosu",
      "Ventforet Kofu",
    ]);
    expect(wrapLabel("Oita Trinita, Yokohama FC", 16)).toEqual([
      "Oita Trinita,",
      "Yokohama FC",
    ]);
    expect(
      wrapLabel("Mito HollyHock · Shonan Bellmare · Tochigi SC", 16),
    ).toEqual(["Mito HollyHock", "Shonan Bellmare…"]);
  });

  it("uses real column names when a dataset has them, and the width when headers are generic", async () => {
    const { contextLayout, contextRows, layoutTitle } =
      await import("./evidenceField");
    const generic = new Map([
      ["a", item("a", "T1", ["2016", "Gamba Osaka", "J2 League"])],
      ["b", item("b", "T2", ["2018", "Gamba Osaka", "J2 League"])],
    ]);
    const rows = contextRows([node("a", 0.9), node("b", 0.9)], generic);
    expect(rows[0]).toMatchObject({
      label: "Layout A",
      letter: "A",
      title: "3-column tables",
      tables: 2,
    });
    const named = {
      ...item("c", "T3", ["Paris", "France", "2.1M"]),
      column_index: 1,
      table_context: { headers: ["city", "country", "population"] },
      column_context: { header: "country" },
    } as unknown as AnnotationCase;
    const layout = contextLayout([node("c", 0.9)], new Map([["c", named]]));
    expect(layout).toEqual({
      columns: 3,
      valueColumn: 1,
      headers: ["city", "country", "population"],
    });
    expect(layoutTitle(layout, 1)).toBe("country");
    expect(layoutTitle({ ...layout, headers: ["city", "", "population"] }, 1)).toBe("Column 2 · after city");
  });
});

describe("live model provenance", () => {
  it("names the running inference from its own metadata and disclaims the offline evaluation", async () => {
    const { liveModelLabel } = await import("./evidenceField");
    const live = liveModelLabel({
      model_version: "conservative-context-graph-v2",
      parameters: { operator: "clamped" },
    });
    expect(live.label).toBe("Live backend · clamped propagation");
    expect(live.detail).toContain(
      "conservative-context-graph-v2, clamped operator",
    );
    expect(live.detail).toContain("not the HarmonyGNN model");
    // An operator the UI does not know is shown as reported, never replaced by a guess.
    expect(
      liveModelLabel({ model_version: "m", parameters: { operator: "custom" } })
        .label,
    ).toBe("Live backend · custom propagation");
    expect(liveModelLabel({ model_version: "m", parameters: {} }).label).toBe(
      "Live backend · graph propagation",
    );
  });
});

describe("HarmonyGNN + R1 results", () => {
  const harmonyParameters = (gates: Record<string, unknown>) => ({
    mechanism: "harmonygnn_r1",
    decision: { variant: "harmony_r1", tau: 0.9 },
    backbone: {
      checkpoint_sha256: "d36dbc3cee9978de16694ac5c7d9db01",
      framework: "PyTorch 2.14.0",
    },
    gates,
  });
  const oneSided = {
    change: {
      connection: 0.85,
      learned_share: 0.9,
      agreement: null,
      relative_support: null,
    },
    keep: null,
  };
  const twoSided = {
    change: {
      connection: 0.75,
      learned_share: 0.9,
      agreement: 0.95,
      relative_support: 0.94,
    },
    keep: { connection: 0.75, learned_share_at_most: 0.15, agreement: 0.5 },
  };

  it("gates on the learned share in every teaching state, with the thresholds the result reports", async () => {
    const { connectionGates, gateMeasure } = await import("./evidenceField");
    const supporting = {
      positive_example_ids: ["s"],
      counterexample_ids: [],
      parameters: harmonyParameters(oneSided),
      nodes: [node("a", 0.8, 0.2)],
    };
    const measure = gateMeasure(supporting)!;
    expect(measure.label).toBe("Model similarity score");
    expect(measure.value(node("a", 0.8, 0.2))).toBe(0.8);
    expect(measure.gates.map((gate) => gate.label)).toEqual(["Change ≥ 0.9"]);
    expect(connectionGates(supporting)).toEqual({ change: 0.85, keep: null });
    // Near-identical shares get a fitted axis that still includes the gate.
    const alike = {
      ...supporting,
      nodes: [node("a", 0.97, 0.03), node("b", 0.99, 0.01)],
    };
    expect(gateMeasure(alike)!.domain).toEqual([0.85, 1]);
    const both = {
      ...supporting,
      counterexample_ids: ["c"],
      parameters: harmonyParameters(twoSided),
    };
    expect(gateMeasure(both)!.gates.map((gate) => gate.label)).toEqual([
      "Keep ≤ 0.15",
      "Change ≥ 0.9",
    ]);
    expect(connectionGates(both)).toEqual({ change: 0.75, keep: 0.75 });
  });

  it("draws no agreement gate where R1 does not apply one, and names the mechanism that ran", async () => {
    const { liveModelLabel, neighbourhoodAgreement } =
      await import("./evidenceField");
    const supporting = {
      positive_example_ids: ["s"],
      counterexample_ids: [],
      parameters: harmonyParameters(oneSided),
    };
    expect(
      neighbourhoodAgreement(
        node("a", 0.9, 0, { positive_local_consistency: 0.97 }),
        supporting,
      ),
    ).toEqual({ value: 0.97, gate: null, side: "supporting" });
    const both = {
      positive_example_ids: ["s"],
      counterexample_ids: ["c"],
      parameters: harmonyParameters(twoSided),
    };
    expect(
      neighbourhoodAgreement(
        node("a", 0.9, 0.1, { positive_local_consistency: 0.9 }),
        both,
      ).gate,
    ).toBe(0.95);
    const live = liveModelLabel({
      model_version: "harmonygnn-r1-v1",
      parameters: harmonyParameters(oneSided),
    });
    expect(live.detail).toContain("τ = 0.9");
    expect(live.detail).toContain("PyTorch 2.14.0, checkpoint d36dbc3cee99");
    expect(live.detail).toContain(
      "not the evaluation's reported corpus results",
    );
    const fallback = liveModelLabel({
      model_version: "conservative-context-graph-v2",
      parameters: {
        operator: "clamped",
        mechanism: "conservative_clamped",
        mechanism_fallback:
          "HarmonyGNN needs the 384-d MiniLM semantic channel",
      },
    });
    expect(fallback.label).toBe(
      "Live backend · clamped propagation (HarmonyGNN unavailable)",
    );
    expect(fallback.detail).toContain("HarmonyGNN could not run");
  });
});

describe("column outliers", () => {
  const cell = (id: string, table: string, column: number, entity: string | null) => ({
    annotation_id: id, dataset_id: "d", table_id: table, row_index: 1, column_index: column, surface_value: "Los Angeles",
    current_predicted_entity: entity ? { entity_id: entity, uri: entity, label: entity, kg_source: "wikidata" } : null,
    candidate_entities: [], row_context: {}, column_context: {}, table_context: {}, risk_signals: {}, related_case_ids: [], region_ids: [], review_status: "flagged", dataset_metadata: {},
  }) as unknown as AnnotationCase;

  it("flags only cells whose link differs from a clear majority of their own table column", () => {
    const cases = [
      ...["a", "b", "c", "d"].map((id) => cell(id, "mlb", 6, "Dodgers")), cell("odd", "mlb", 6, "Los Angeles"),
      cell("al1", "mlb", 3, "Angels"), cell("al2", "mlb", 3, "Dodgers"), // two cells: too few to judge
      cell("t1", "tour", 1, "Los Angeles"), cell("t2", "tour", 1, "Los Angeles"), cell("t3", "tour", 1, null),
    ];
    const flagged = columnOutliers(cases);
    expect([...flagged.keys()].sort()).toEqual(["odd", "t3"]);
    expect(flagged.get("odd")).toEqual({ label: "Los Angeles", majorityLabel: "Dodgers", majorityCount: 4, total: 5, basis: "column" });
    expect(flagged.get("t3")?.label).toBe("no link");
  });

  it("falls back to the table family when a column is too small to judge", () => {
    const cases = [
      cell("s1", "t1", 2, "J2 League"), cell("s2", "t1", 2, "2018 J2 League"), // a 1 vs 1 column
      cell("f1", "t2", 2, "J2 League"), cell("f2", "t3", 2, "J2 League"), cell("f3", "t4", 2, "J2 League"),
    ];
    const familyOf = new Map(cases.map((item) => [item.annotation_id, "B"]));
    expect(columnOutliers(cases).size).toBe(0);
    expect(columnOutliers(cases, familyOf).get("s2")).toEqual({ label: "2018 J2 League", majorityLabel: "J2 League", majorityCount: 4, total: 5, basis: "family" });
  });

  it("flags nothing in a column split without a 60% majority", () => {
    const cases = [cell("a", "t", 3, "Angels"), cell("b", "t", 3, "Angels"), cell("c", "t", 3, "Dodgers"), cell("d", "t", 3, "Dodgers")];
    expect(columnOutliers(cases).size).toBe(0);
  });

  it("letters groups by size, so Layout A is the largest", async () => {
    const { contextRows } = await import("./evidenceField");
    const cell = (id: string, table: string, values: string[]) => ({ annotation_id: id, dataset_id: "d", table_id: table, column_index: 0, row_context: { values }, table_context: {} }) as unknown as AnnotationCase;
    const cases = new Map<string, AnnotationCase>([["a", cell("a", "T1", ["x", "y"])], ["b", cell("b", "T2", ["x", "y", "z"])], ["c", cell("c", "T3", ["x", "y", "z"])]]);
    const rows = contextRows([node("a", 0.9), node("b", 0.9), node("c", 0.9)], cases);
    expect(rows.map(row => [row.letter, row.nodes.length])).toEqual([["A", 2], ["B", 1]]);
  });
});
