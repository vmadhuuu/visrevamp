import { ThemeProvider } from "@mui/material";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { theme } from "../styles/theme";
import { boundaryInferenceFixture } from "../test/boundaryInferenceFixture";
import type { RealDatasetKey, RiskRegion } from "../types";
import { BoundaryEditorPage } from "./BoundaryEditorPage";
import { boundaryDevelopmentRegion } from "../test/developmentFixture";

const names: Record<RealDatasetKey, string> = {
  mammotab25: "MAmmoTab25",
  toughtables: "Tough Tables",
  biodivtab: "BioDivTab",
};

function realRegion(key: RealDatasetKey): RiskRegion {
  const prefix = `${key}:`;
  const remap = new Map(
    boundaryDevelopmentRegion.case_ids.map((id) => [id, `${prefix}${id}`]),
  );
  return {
    ...structuredClone(boundaryDevelopmentRegion),
    id: `${key}:region:real-test`,
    dataset_id: `${key}:dataset`,
    name: "Conflicting Recurring Link",
    case_ids: boundaryDevelopmentRegion.case_ids.map((id) => remap.get(id)!),
    cases: boundaryDevelopmentRegion.cases.map((item) => ({
      ...item,
      annotation_id: remap.get(item.annotation_id)!,
      dataset_id: `${key}:dataset`,
      table_id: `${key}:${item.table_id}`,
      surface_value: "Mercury",
      dataset_metadata: {
        ...item.dataset_metadata,
        real_data: true,
        annotation_type: "CEA",
      },
    })),
    patterns: boundaryDevelopmentRegion.patterns.map((pattern) => ({
      ...pattern,
      pattern_id: `${key}:${pattern.pattern_id}`,
      region_id: `${key}:region:real-test`,
      case_ids: pattern.case_ids.map((id) => remap.get(id)!),
      representative_case_ids: pattern.representative_case_ids.map(
        (id) => remap.get(id)!,
      ),
      grouping_evidence: {
        ...pattern.grouping_evidence,
        status: "machine_derived",
        algorithm_version: "multisignal-connected-components-v1",
      },
    })),
    semantic_map_points: boundaryDevelopmentRegion.semantic_map_points.map(
      (point) => ({
        ...point,
        case_id: remap.get(point.case_id)!,
        table_id: `${key}:${point.table_id}`,
        cluster_id: `${key}:${point.cluster_id}`,
        surface_value: "Mercury",
      }),
    ),
    metadata: {
      real_data: true,
      annotation_type: "CEA",
      review_situation: "Conflicting Recurring Link",
      surface_value: "Mercury",
    },
  };
}

function installRealApi(
  sharedInference = false,
  options: {
    outsidePopulation?: boolean;
    delayFirstProposal?: boolean;
    teachNext?: "recommend" | "neutral" | "delay_preview";
    saveBehavior?: "delay" | "delay_stale" | "stale";
  } = {},
) {
  const regions = Object.fromEntries(
    (["mammotab25", "toughtables", "biodivtab"] as RealDatasetKey[]).map(
      (key) => [key, realRegion(key)],
    ),
  );
  let releaseFirst = () => {};
  let releasePreview = () => {};
  let releaseSave = () => {};
  let serverBoundary: Record<string, unknown> | null = null;
  let proposalCount = 0;
  const fetchMock = vi.fn(
    async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url === "/api/real-boundary-workspace/datasets")
        return Response.json(
          (["mammotab25", "toughtables", "biodivtab"] as RealDatasetKey[]).map(
            (key) => ({
              key,
              dataset_id: `${key}:dataset`,
              name: names[key],
              scope_label: "real test subset",
              available: true,
              table_count: 24,
              annotation_case_count: 24,
              annotation_types: ["CEA"],
              prediction_source: "stored model",
              provenance: { real_data: true },
            }),
          ),
        );
      const semanticMap = url.match(
        /\/api\/real-boundary-workspace\/datasets\/([^/]+)\/semantic-map$/,
      );
      if (semanticMap) {
        const key = semanticMap[1] as RealDatasetKey;
        const region = regions[key];
        return Response.json({
          dataset_key: key,
          dataset_id: region.dataset_id,
          dataset_name: names[key],
          available: true,
          unavailable_reason: null,
          annotation_case_count:
            key === "mammotab25" ? 84907 : key === "toughtables" ? 586118 : 211,
          table_count:
            key === "mammotab25" ? 826 : key === "toughtables" ? 144 : 1,
          landscape_points: [
            ...region.semantic_map_points.map((point) => ({
              x: point.x,
              y: point.y,
              annotation_count: 3500,
              table_count: 40,
              dominant_cluster_id: point.cluster_id,
              cluster_counts: { [point.cluster_id]: 3500 },
            })),
            {
              x: 0.86,
              y: 0.15,
              annotation_count: 1234,
              table_count: 80,
              dominant_cluster_id: `${key}:corpus-only`,
              cluster_counts: { [`${key}:corpus-only`]: 1234 },
            },
          ],
          clusters: [
            ...region.patterns.map((pattern) => {
              const point = region.semantic_map_points.find(
                (item) => item.cluster_id === pattern.pattern_id,
              )!;
              return {
                cluster_id: pattern.pattern_id,
                label: point.cluster_label,
                center_x: point.cluster_center_x,
                center_y: point.cluster_center_y,
                annotation_count: 21000,
                table_count: 300,
                common_context_terms: point.common_context_terms,
              };
            }),
            {
              cluster_id: `${key}:corpus-only`,
              label: "Science and nature",
              center_x: 0.86,
              center_y: 0.15,
              annotation_count: 1234,
              table_count: 80,
              common_context_terms: ["science", "nature"],
            },
          ],
          review_case_points: region.semantic_map_points,
          metadata: {
            evaluation_labels_used: false,
            coordinates_computed_upstream: true,
            authorizes_repair: false,
            density_count_label:
              key === "toughtables"
                ? "sampled target count"
                : "annotation count",
            density_scope:
              key === "toughtables"
                ? "deterministic sample"
                : "complete corpus",
          },
        });
      }
      const opportunityList = url.match(
        /\/api\/real-boundary-workspace\/datasets\/([^/]+)\/opportunities$/,
      );
      if (opportunityList) {
        const key = opportunityList[1] as RealDatasetKey;
        const region = regions[key];
        const title =
          key === "mammotab25"
            ? "Conflicting Recurring Link"
            : key === "toughtables"
              ? "Missing Candidate / NIL"
              : "Ambiguous Entity";
        return Response.json([
          {
            id: `${key}:opportunity`,
            source_risk_region_id: region.id,
            dataset_id: region.dataset_id,
            title,
            problem_statement:
              "The recurring mention has contextually incompatible current links.",
            proposed_repair_action:
              "Select the intended entity, then teach where that correction applies.",
            assessment_prompt:
              "Choose the intended entity using the source table context.",
            readiness: "repair_ready",
            readiness_reasons: [],
            evidence_summary: {
              context_coverage: 1,
              prediction_coverage: 1,
              candidate_coverage: 0,
              label_blind: true,
              ground_truth_used: false,
            },
            metadata: { authorizes_repair: false, surface_value: "Mercury" },
            case_count: region.case_ids.length,
            table_count: 24,
            annotation_types: ["CEA"],
            pattern_count: region.patterns.length,
            review_priority: 0.8,
            review_task_id: `${key}:opportunity`,
            surface_mention: "Mercury",
            review_type: title,
            case_ids: region.case_ids,
            table_ids: ["table-a", "table-b"],
            occurrence_count: region.case_ids.length,
            context_group_count: region.patterns.length,
            priority_score: 0.8,
            priority_components: { recurrence: 0.8 },
            why_surfaced:
              "Surfaced because recurring occurrences have different current entity links.",
            created_at: region.created_at,
            updated_at: region.updated_at,
          },
        ]);
      }
      const regionGet = url.match(/\/api\/risk-regions\/([^/]+)$/);
      if (regionGet)
        return Response.json(
          Object.values(regions).find(
            (region) => region.id === decodeURIComponent(regionGet[1]),
          ),
        );
      if (url.endsWith("/repair-boundary")) return Response.json(null);
      if (url === "/api/repair-boundaries" && init?.method === "POST") {
        if (options.saveBehavior === "stale")
          return Response.json(
            { detail: "Stale boundary version; reload before saving" },
            { status: 409 },
          );
        if (options.saveBehavior === "delay_stale")
          return new Promise<Response>((resolve) => {
            releaseSave = () =>
              resolve(
                Response.json(
                  { detail: "Stale boundary version; reload before saving" },
                  { status: 409 },
                ),
              );
          });
        const body = JSON.parse(String(init.body));
        const region = Object.values(regions).find(
          (item) => item.id === body.source_risk_region_id,
        )!;
        serverBoundary = {
          ...body,
          id: `${region.id}:saved`,
          state_semantics_version: 2,
          boundary_version: 1,
          status: "draft",
          membership: {
            included: body.explicitly_included_ids,
            excluded: body.explicitly_excluded_ids,
            deferred: body.deferred_ids,
            undecided: region.case_ids.filter(
              (id) =>
                !body.explicitly_included_ids.includes(id) &&
                !body.explicitly_excluded_ids.includes(id) &&
                !body.deferred_ids.includes(id),
            ),
            ambiguous: [],
          },
          provenance_events: [],
          created_at: region.created_at,
          updated_at: region.updated_at,
        };
        const response = Response.json(serverBoundary, { status: 201 });
        if (options.saveBehavior === "delay")
          return new Promise<Response>((resolve) => {
            releaseSave = () => resolve(response);
          });
        return response;
      }
      if (url.endsWith("/versions") || url.endsWith("/provenance"))
        return Response.json([]);
      if (url.startsWith("/api/repair-boundaries/"))
        return Response.json(serverBoundary);
      if (url === "/api/boundary-interaction-events") {
        const body = JSON.parse(String(init?.body));
        return Response.json(
          { ...body, id: "event", received_at: body.timestamp },
          { status: 201 },
        );
      }
      if (url === "/api/boundary-teaching/next") {
        const region = regions.mammotab25;
        const recommendation =
          options.teachNext === "neutral"
            ? null
            : {
                case_id: region.case_ids[3],
                suggestion: "unresolved",
                score: 0.8,
                components: {
                  uncertainty: 0.7,
                  influence: 0.9,
                  representativeness: 0.8,
                  diversity: 0.5,
                },
                reason: "Representative of 12 unresolved neighbors",
                explanations: ["Representative of 12 unresolved neighbors"],
              };
        return Response.json({
          base_result_key: "shared-graph-result",
          graph_key: "phase2-graph",
          query_version: "boundary-query-v1",
          configuration: {},
          recommendation,
          rankings: recommendation ? [recommendation] : [],
          authorized_fallback: false,
          excluded_counts: {},
          message:
            recommendation?.reason ??
            "No high-impact teaching case identified. Review the current boundary or proceed to authorization.",
          runtime_ms: 1,
        });
      }
      if (url === "/api/boundary-teaching/preview") {
        const body = JSON.parse(String(init?.body));
        const alternative = {
          result_key: "temporary",
          counts: { likely_include: 5, likely_exclude: 2, unresolved: 17 },
          transition_counts: {
            likely_include: 3,
            likely_exclude: 1,
            unresolved: 0,
          },
          remaining_unresolved: 17,
          proposals_changed: 4,
          changed_case_ids: [body.case_id, regions.mammotab25.case_ids[4]],
          inference_ms: 3,
        };
        const response = Response.json({
          base_result_key: "shared-graph-result",
          graph_key: "phase2-graph",
          case_id: body.case_id,
          supporting: alternative,
          counterexample: {
            ...alternative,
            counts: { likely_include: 2, likely_exclude: 5, unresolved: 17 },
          },
          material_change_definition: "category changes",
          runtime_ms: 6,
        });
        if (options.teachNext === "delay_preview")
          return new Promise<Response>((resolve) => {
            releasePreview = () => resolve(response);
          });
        return response;
      }
      if (url === "/api/boundary-proposals") {
        const body = JSON.parse(String(init?.body));
        const region = Object.values(regions).find(
          (item) => item.id === body.region_id,
        )!;
        const outside = {
          ...region.cases[0],
          annotation_id: `${region.id}:outside`,
          table_id: "outside-source-table",
          row_index: 47,
        };
        const ids = options.outsidePopulation
          ? [...region.case_ids, outside.annotation_id]
          : region.case_ids;
        const inference = boundaryInferenceFixture(
          ids,
          body,
          ids.map((_, index) =>
            index === 0
              ? "likely_include"
              : index === 1 && !sharedInference
                ? "likely_exclude"
                : "unresolved",
          ),
        );
        inference.inspection_cases = options.outsidePopulation
          ? [...region.cases, outside]
          : region.cases;
        const response = Response.json(
          {
            inference,
            id: "proposal:ui",
            region_id: region.id,
            boundary_id: null,
            boundary_version: null,
            working_state_fingerprint: "0123456789abcdef",
            repair_action: body.repair_action,
            suggestions: region.case_ids.map((caseId, index) => ({
              case_id: caseId,
              suggestion:
                index === 0
                  ? "likely_include"
                  : index === 1
                    ? "likely_exclude"
                    : "unresolved",
              positive_similarity: index === 0 ? 1 : 0.2,
              negative_similarity: index === 1 ? 1 : 0.2,
              margin: index < 2 ? 0.8 : 0,
              reason: "Transparent multi-signal suggestion",
              similarity_components: { semantic: 0.8 },
            })),
            generated_from_positive_examples: body.positive_example_ids,
            generated_from_counterexamples: body.counterexample_ids,
            conditions_used: body.contextual_conditions,
            algorithm_version: "conservative-context-graph-v2",
            parameters: {},
            generated_at: "2026-08-20T00:00:00Z",
          },
          { status: 201 },
        );
        if (options.delayFirstProposal && ++proposalCount === 1)
          return new Promise<Response>((resolve) => {
            releaseFirst = () => resolve(response);
          });
        return response;
      }
      return Response.json({ detail: `Unhandled ${url}` }, { status: 500 });
    },
  );
  vi.stubGlobal("fetch", fetchMock);
  return {
    regions,
    fetchMock,
    releaseFirstProposal: () => releaseFirst(),
    releaseTeachingPreview: () => releasePreview(),
    releaseBoundarySave: () => releaseSave(),
  };
}

async function installExploreApi(delayOpen = false) {
  const { regions, fetchMock } = installRealApi(true);
  const original = fetchMock.getMockImplementation()!;
  const response = await original(
    "/api/real-boundary-workspace/datasets/mammotab25/opportunities",
  );
  const [curated] = await response.json();
  const extraRegion = {
    ...structuredClone(regions.mammotab25),
    id: "mammotab25:region:explored-test",
  };
  const extra = {
    ...curated,
    id: "explored:opportunity",
    review_task_id: "explored:opportunity",
    source_risk_region_id: extraRegion.id,
    surface_mention: "Explored mention",
    priority_score: 0.4,
    occurrence_count: 24,
  };
  let release = () => {};
  let materialized = false;
  fetchMock.mockImplementation(async (input, init) => {
    const url = String(input);
    if (url.endsWith("/mammotab25/explore"))
      return Response.json({
        scope: "eligible_mentions",
        scope_description: "Synthetic exploration fixture",
        tasks: [curated, { ...extra, readiness: "not_assessed" }],
      });
    if (url.includes("/explore/") && url.endsWith("/open")) {
      if (delayOpen)
        return new Promise<Response>((resolve) => {
          release = () => {
            materialized = true;
            resolve(Response.json(extra));
          };
        });
      materialized = true;
      return Response.json(extra);
    }
    if (url === `/api/risk-regions/${encodeURIComponent(extraRegion.id)}`)
      return materialized
        ? Response.json(extraRegion)
        : Response.json(
            { detail: "Task not materialized yet" },
            { status: 404 },
          );
    return original(input, init);
  });
  return { regions, fetchMock, extra, release: () => release() };
}

function renderEditor() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <ThemeProvider theme={theme}>
        <BoundaryEditorPage />
      </ThemeProvider>
    </QueryClientProvider>,
  );
}

beforeEach(() => window.history.replaceState({}, "", "/boundary-editor"));

describe("real coordinated workspace", () => {
  it("finds corpus opportunities and opens an explored source-backed task", async () => {
    const { extra, fetchMock } = await installExploreApi();
    renderEditor();
    await screen.findByTestId("opportunity-explorer");
    await screen.findByText("Explored mention");
    await userEvent.click(screen.getByText("Explored mention"));
    await waitFor(() => expect(screen.getByTestId("boundary-editor")).toBeInTheDocument());
    expect(fetchMock.mock.calls.some(([url]) => String(url).includes(encodeURIComponent(extra.source_risk_region_id)))).toBe(true);
    expect(screen.queryByTestId("annotation-pattern-matrix")).not.toBeInTheDocument();
    expect(screen.getByTestId("source-diagnosis")).toBeInTheDocument();
  });

  it("links graph selection to the same source inspector without authorizing a change", async () => {
    const { regions } = installRealApi(true);
    renderEditor();
    await screen.findByTestId("boundary-spectrum");
    await userEvent.click(screen.getByRole("button", { name: "Keep current" }));
    const otherId = regions.mammotab25.case_ids[2];
    fireEvent.click(await screen.findByTestId(`spectrum-case-${otherId}`));
    expect(screen.getByTestId("source-diagnosis")).toHaveAttribute("data-selected-case-id", otherId);
    expect(screen.getByTestId("table-context")).toHaveAttribute("data-selected-case-id", otherId);
    expect(screen.getByTestId("human-authorized-included")).toHaveTextContent("0");
  });

  it("keeps source and graph present while impact expands", async () => {
    installRealApi(true);
    renderEditor();
    await screen.findByTestId("source-diagnosis");
    await userEvent.click(screen.getByRole("button", { name: "Inspect consequences" }));
    await screen.findByTestId("boundary-spectrum");
    expect(screen.getByTestId("source-context-table")).toBeInTheDocument();
    expect(screen.getByTestId("consequence-diff-panel")).toBeInTheDocument();
    expect(screen.getByTestId("entity-diagnosis")).toBeInTheDocument();
  });
});
