import { describe, expect, it } from "vitest";
import type { AnnotationCase } from "../types";
import { contextMatrix, linkSegments, neighboringDimensions, populationLength, shortLabel } from "./linkRoles";

function cell(id: string, header: string, entity: string | null, column = 2): AnnotationCase {
  return {
    annotation_id: id,
    table_id: `t:${id}`,
    row_index: 1,
    column_index: column,
    surface_value: "J2 League",
    row_context: { values: ["1999", "Club", "J2 League"] },
    table_context: { headers: ["Season", "Club", header] },
    column_context: { header },
    current_predicted_entity: entity ? { entity_id: entity, uri: `http://www.wikidata.org/entity/${entity}`, label: entity === "Q1" ? "J2 League" : `Entity ${entity}`, kg_source: "wikidata" } : null,
  } as unknown as AnnotationCase;
}

describe("View 1 link roles", () => {
  it("keeps the top three links, folds the tail and keeps NIL separate", () => {
    const segments = linkSegments([
      { id: "a", label: "A", count: 61 }, { id: "b", label: "B", count: 3 }, { id: "c", label: "C", count: 2 },
      { id: "d", label: "D", count: 1 }, { id: "e", label: "E", count: 1 },
    ], 2);
    expect(segments.map((segment) => [segment.role, segment.count])).toEqual([
      ["majority", 61], ["second", 3], ["third", 2], ["other", 2], ["nil", 2],
    ]);
    expect(segments[3].members).toEqual(["d", "e"]);
  });

  it("gives populations of different sizes different bar lengths", () => {
    expect(populationLength(65, 65)).toBe(1);
    expect(populationLength(3, 65)).toBeLessThan(0.4);
    expect(populationLength(0, 65)).toBe(0);
  });

  it("shortens long labels keeping both distinguishing ends", () => {
    expect(shortLabel("2003 J. League Division 2", 14)).toBe("2003 J. L…on 2");
    expect(shortLabel("J2 League", 14)).toBe("J2 League");
  });
});

describe("source header × current link matrix", () => {
  const cases = [
    cell("1", "League", "Q1"), cell("2", "League", "Q1"), cell("3", "League", "Q2"),
    cell("4", "Division", "Q3"), cell("5", "col2", "Q4"), cell("6", "col2", null), cell("7", "League", "Q5"),
  ];

  it("counts each source cell exactly once and orders links by frequency", () => {
    const model = contextMatrix(cases);
    const counted = model.rows.reduce((sum, row) => sum + [...row.cells.values()].reduce((inner, items) => inner + items.length, 0), 0);
    expect(counted).toBe(cases.length);
    expect(model.columns[0]).toMatchObject({ label: "J2 League", total: 2, role: "majority" });
    expect(model.columns.slice(-1)[0]).toMatchObject({ key: "NIL", role: "nil" });
    expect(model.rows[0]).toMatchObject({ label: "League", genuine: true, total: 4 });
    // A missing header is named by its nearest genuine neighbour, flagged and listed last.
    expect(model.rows.slice(-1)[0]).toMatchObject({ label: "after Club", header: null, context: "after Club", genuine: false, total: 2 });
    expect(model.rows[0].schema).toEqual({ headers: ["Season", "Club", "League"], column: 2 });
  });

  it("keeps a bare-number header but names it by its genuine neighbour", () => {
    const model = contextMatrix([cell("n", "7", "Q1")]);
    expect(model.rows[0]).toMatchObject({ header: "7", context: "after Club", genuine: true, label: "7 · after Club" });
  });

  it("folds infrequent links into one column so the matrix fits its width", () => {
    const model = contextMatrix(cases, 4);
    expect(model.columns).toHaveLength(4);
    expect(model.columns.map((column) => column.key)).toContain("__other__");
    const other = model.columns.find((column) => column.key === "__other__")!;
    expect(other.members).toHaveLength(3);
    expect(other.total).toBe(3);
    const counted = model.rows.reduce((sum, row) => sum + [...row.cells.values()].reduce((inner, items) => inner + items.length, 0), 0);
    expect(counted).toBe(cases.length);
  });

  it("groups exact cells by source table and genuine neighboring values without inventing headers", () => {
    const tables = contextMatrix(cases, Infinity, { kind: "table" });
    expect(tables.rows).toHaveLength(cases.length);
    expect(tables.rows.flatMap((row) => [...row.cells.values()].flat().map((item) => item.annotation_id)).sort())
      .toEqual(cases.map((item) => item.annotation_id).sort());
    expect(neighboringDimensions(cases)).toContainEqual({ kind: "neighbor", header: "Club" });
    const neighbor = contextMatrix(cases, Infinity, { kind: "neighbor", header: "Club" });
    expect(neighbor.rows).toHaveLength(1);
    expect(neighbor.rows[0]).toMatchObject({ label: "Club", total: cases.length });
    expect(neighbor.rows[0].cells.size).toBeGreaterThan(1);
    expect(neighboringDimensions([cell("missing", "col2", "Q1")])).toEqual([]);
  });
});
