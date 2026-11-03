import { useQuery } from "@tanstack/react-query";
import { referencePlanApi } from "../services/referencePlanApi";
import type { PlanLabel } from "../types";
import { useGovernance } from "./context";
import type { SourceRole } from "./model";

/**
 * Plain words for a first-time reviewer. A source is named by its role first (what it is) and its
 * dataset name second (which one), so nobody needs to know a corpus, model or project name to
 * read a view. Dataset names come from the dataset manifest, never from this file.
 */
export function roleName(role: Pick<SourceRole, "kind" | "ai">): string {
  if (role.kind === "working") return role.ai ? "AI annotation" : "Current annotation";
  if (role.kind === "reference") return "Human reference";
  return "AI suggestion";
}

/** The entity a label names, without its KB id (shown on hover where the id is wanted). */
export function entityName(label: PlanLabel | null | undefined): string {
  if (!label) return "—";
  if (label.kind === "nil") return "No entity (NIL)";
  if (label.kind === "missing") return `Not in the knowledge base: ${label.description ?? label.title ?? ""}`;
  return label.title || label.id;
}

/**
 * Display names of the current case's sources, from its dataset manifest (a source id ->
 * its manifest label); falls back to the raw source name. Reads the same cached queries as View 1.
 */
export function useSourceNames(): (source: string) => string {
  const governance = useGovernance();
  const enabled = Boolean(governance);
  const summaries = useQuery({ queryKey: ["reference-plan", "cases"], queryFn: () => referencePlanApi.cases(), staleTime: Infinity, enabled });
  const datasets = useQuery({ queryKey: ["reference-plan", "datasets"], queryFn: () => referencePlanApi.datasets(), staleTime: Infinity, enabled });
  const datasetId = summaries.data?.find((item) => item.id === governance?.caseId)?.dataset_id;
  const versions = datasets.data?.find((item) => item.id === datasetId)?.annotation_versions ?? [];
  return (source) => versions.find((version) => version.source === source)?.label ?? source;
}
