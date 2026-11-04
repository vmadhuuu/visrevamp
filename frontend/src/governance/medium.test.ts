/**
 * The source medium of governed cases: every table fixture the backend ships (discovered, not named)
 * against every text fixture. Views read context and container names only through governance/medium.
 */
import { describe, expect, it } from "vitest";
import type { PlanCase } from "../types";
import { conditionText, contextParts, contextText, mediumOf, unitOf } from "./medium";
import { groupingOptions } from "./model";

const fixtures = Object.values(import.meta.glob("../../../backend/app/reference_planner/fixtures/*.json", { eager: true, import: "default" })) as PlanCase[];
const tables = fixtures.filter((item) => item.medium === "table");
const text = fixtures.filter((item) => item.occurrences && item.medium !== "table");

describe("source medium", () => {
  it("ships table cases whose cells carry their real tables, and text cases without cells", () => {
    expect(tables.length).toBeGreaterThan(0);
    for (const planCase of tables) {
      expect(mediumOf(planCase)).toBe("table");
      expect(unitOf(planCase).one).toBe("table");
      expect(groupingOptions(planCase)[0].label).toBe("Table");
      for (const o of planCase.occurrences) {
        const cell = o.cell!;
        expect(cell.rows[cell.target_row_offset][cell.column_index]).toBe(o.surface);
        expect(cell.headers[cell.column_index]).not.toMatch(/^col\d+$/i);
      }
    }
    for (const planCase of text) {
      expect(mediumOf(planCase)).toBe("text");
      expect(groupingOptions(planCase)[0].label).toBe("Document");
      expect(planCase.occurrences.every((o) => o.cell === undefined)).toBe(true);
    }
  });

  it("gives a cell's context as its header, then the rest of its row, never the cell itself", () => {
    const o = tables[0].occurrences[0];
    const cell = o.cell!;
    const header = cell.headers[cell.column_index];
    expect(contextParts(o).before).toBe(`${header}:`);
    const others = cell.rows[cell.target_row_offset].filter((value, index) => index !== cell.column_index && value.trim());
    for (const value of others) expect(contextParts(o).after).toContain(value);
    // The same words the backend's similarity and "context contains" read (sources.context_text / condition_text).
    expect(contextText(o).startsWith(`${cell.caption} ${header} `)).toBe(true);
    expect(conditionText(o)).toBe(`${contextText(o)} ${o.surface}`);
  });

  it("keeps a text mention's passage as before and after", () => {
    const o = text[0].occurrences[0];
    expect(contextParts(o)).toEqual({ before: o.context.left ?? "", after: o.context.right ?? "" });
    expect(contextText(o)).toBe(`${o.context.left ?? ""} ${o.context.right ?? ""}`);
    expect(conditionText(o)).toBe(`${o.context.left ?? ""} ${o.surface} ${o.context.right ?? ""}`);
  });
});
