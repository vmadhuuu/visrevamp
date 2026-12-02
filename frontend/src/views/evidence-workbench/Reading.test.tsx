import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { InterpretationBody } from "../../types/referencePlan";
import { Reading } from "./EvidenceWorkbench";

/** The proposed reading in plain words (decision 317): what it applies to, what it links to, and what each requirement does. */
const base: InterpretationBody = {
  summary: "", applies_when: [{ field: "surface", key: null, op: "in", values: ["people"], clause: "" }], outside_scope: [], abstain_when: "", assumptions: [],
  target: { description: "the concept people", entity: null, instance_of: [], constraints: [], contextual: true, clause: "" },
  semantic_requirements: [
    { kind: "applicability", text: "It must mean people in general.", clause: "" },
    { kind: "exclusion", text: "A specific group or nation is not covered.", clause: "" },
  ],
} as InterpretationBody;

describe("Reading", () => {
  it("says a contextual target is decided mention by mention, without Wikidata jargon", () => {
    render(<Reading body={base} />);
    const target = screen.getByTestId("reading-contextual-target");
    expect(target).toHaveTextContent("Decided mention by mention");
    expect(target).not.toHaveTextContent(/Wikidata/);
    expect(screen.getByText("Applies to")).toBeInTheDocument();
  });

  it("names a fixed target as the same entity for every mention", () => {
    render(<Reading body={{ ...base, target: { ...base.target, contextual: false, entity: { id: "Q2472587", label: "people" } } }} />);
    const target = screen.getByTestId("reading-named-entity");
    expect(target).toHaveTextContent("people");
    expect(target).toHaveTextContent("Q2472587");
    expect(target).toHaveTextContent("the same entity for every mention");
  });

  it("groups requirements by what they do and flags an unlink rule as removing links", () => {
    render(<Reading body={{ ...base, semantic_requirements: [...base.semantic_requirements!, { kind: "unlink", text: "A specific group must carry no link.", clause: "" }] }} />);
    const groups = screen.getAllByTestId("reading-requirements");
    expect(groups.map((g) => g.dataset.kind)).toEqual(["applicability target", "exclusion", "unlink"]);
    expect(within(groups[1]).getByText("A specific group or nation is not covered.")).toBeInTheDocument();
    expect(screen.getByText("Removes links")).toBeInTheDocument();
    expect(groups[2]).toHaveTextContent("can have their current link removed");
  });

  it("shows no removal warning when the reading holds no unlink rule", () => {
    render(<Reading body={base} />);
    expect(screen.queryByText("Removes links")).toBeNull();
  });
});
