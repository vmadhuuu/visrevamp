import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { WhyNoRepairs } from "../../../components/common";
import type { Assessment } from "../../../types";
import { ContextReading } from "./RefinementWorkspace";

const reading = (over: Partial<NonNullable<Assessment["contextual"]>> = {}): NonNullable<Assessment["contextual"]> => ({
  occurrence_id: "o1", status: "applies", meaning: "the president named in the title", evidence: ["Trump breaks with American tradition"], unverified_evidence: 0,
  target_description: "Donald Trump", hints: { names: ["Donald Trump"] }, uncertainty_reason: "",
  candidates: [{ id: "Q22686", label: "Donald Trump", description: "", sources: ["search"], types: ["Q5"] }],
  retrieval: [], selection: "selected", selected: "Q22686", selection_reason: "the title names him", selection_evidence: [],
  key: "k", selection_key: "s", model: "test-model", prompt_versions: {}, cached: false, ...over,
});

describe("View 4 · contextual reading of an occurrence", () => {
  it("states the model's reading, the verified candidate it chose and the quotation, marked as model-supported", () => {
    render(<ContextReading reading={reading()} />);
    const line = screen.getByTestId("occurrence-context-reading");
    expect(line).toHaveAttribute("data-status", "applies");
    expect(line).toHaveAttribute("data-selection", "selected");
    expect(line).toHaveTextContent("In context: applies — the president named in the title → Donald Trump (1 verified candidate)");
    expect(line).toHaveTextContent("“Trump breaks with American tradition”");
    expect(line.getAttribute("title")).toContain("not a check of correctness");
  });

  it("says when the reading withholds the repair or abstains, never inventing a target", () => {
    const { rerender } = render(<ContextReading reading={reading({ status: "does_not_apply", meaning: "a specific people", selection: "not_run", selected: null })} />);
    expect(screen.getByTestId("occurrence-context-reading")).toHaveTextContent("In context: does not apply — a specific people");
    expect(screen.getByTestId("occurrence-context-reading")).not.toHaveTextContent("→");
    rerender(<ContextReading reading={reading({ selection: "ambiguous", selected: null, selection_reason: "two players remain" })} />);
    expect(screen.getByTestId("occurrence-context-reading")).toHaveTextContent("no target: ambiguous");
  });
});

describe("Zero repairs: the actual reason, not an empty chart", () => {
  it("lists the backend's grouped reasons with their counts and the next action", () => {
    render(<WhyNoRepairs inScope={42} next="Next: challenge an occurrence." reasons={[
      { reason: "the target is contextual and contextual inference did not run", count: 42, ids: ["a", "b"] },
    ]} />);
    expect(screen.getByTestId("why-no-repairs")).toHaveTextContent("No repair is proposed for the 42 occurrences in scope");
    expect(screen.getByTestId("why-no-repairs-reason")).toHaveAttribute("data-count", "42");
    expect(screen.getByTestId("why-no-repairs")).toHaveTextContent("Next: challenge an occurrence.");
  });

  it("renders nothing when there is a reason to show a chart instead", () => {
    const { container } = render(<WhyNoRepairs inScope={5} reasons={[]} />);
    expect(container).toBeEmptyDOMElement();
  });
});
