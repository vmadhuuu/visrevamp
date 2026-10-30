import { useGovernance } from "./context";
import { describeDecision } from "./decisionForm";
import { OUTCOME, OUTCOME_ORDER } from "./outcomeStatus";
import { cx } from "../styles/boundaryUi";

type Step = { id: string; view: number; title: string; detail: string; done: boolean };

/**
 * The review progression for a governed region, as one line above the views:
 * Discover (View 1) → Inspect (View 2) → Decide (View 3) → Preview consequences (View 4 + plan),
 * with each step's state and the next action in plain words. Read-only.
 */
export function WorkflowGuide() {
  const governance = useGovernance();
  if (!governance?.caseData) return null;
  const { caseData, selectedOccurrenceId, draft, decisions, plan, previewing, highlight } = governance;
  const occurrence = caseData.occurrences.find((item) => item.id === selectedOccurrenceId);
  const saved = decisions.filter((decision) => decision.status === "active").length;
  const counts = plan ? OUTCOME_ORDER.filter((status) => plan.counts[status] > 0).map((status) => `${plan.counts[status]} ${OUTCOME[status].label.toLowerCase()}`).join(" · ") : "";
  const steps: Step[] = [
    { id: "discover", view: 1, title: "Discover", detail: highlight ? highlight.label : `${caseData.title} · ${caseData.occurrences.length} mentions`, done: true },
    { id: "inspect", view: 2, title: "Inspect", detail: occurrence ? `“${occurrence.surface}” · ${occurrence.id}` : "select a mention", done: Boolean(occurrence) },
    { id: "decide", view: 3, title: "Decide", detail: draft ? `Draft: ${describeDecision(draft, caseData)}` : saved ? `${saved} saved ${saved === 1 ? "decision" : "decisions"}` : "no decision yet", done: Boolean(draft) || saved > 0 },
    { id: "preview", view: 4, title: "Preview", detail: plan ? `${previewing ? "Draft" : "Saved plan"}: ${counts}` : "—", done: Boolean(draft) || saved > 0 },
  ];
  const next = !occurrence ? "Select a mention in View 2, or a disagreement pattern in View 1."
    : !draft && !saved ? "Choose an action in View 3: confirm or correct this mention, or set a policy, exception, scope or deferral."
    : draft ? "Check what the draft would change (View 4 and Planned consequences), then Save decision in View 3, or adjust it."
    : "Saved decisions define the plan; they do not change annotations (applying repairs is not available yet). Review another mention or pattern.";
  return (
    <nav data-testid="workflow-guide" aria-label="Review progress" className="col-span-3 flex min-w-0 items-center gap-2 rounded-md border border-slate-200 bg-white px-2.5 py-1 text-[10px]">
      <ol className="m-0 flex min-w-0 list-none items-center gap-1 p-0">
        {steps.map((step, index) => (
          <li key={step.id} data-testid={`workflow-step-${step.id}`} data-done={step.done || undefined} className="flex min-w-0 items-center gap-1">
            {index > 0 && <span aria-hidden="true" className="text-slate-300">→</span>}
            <span className={cx("grid h-4 w-4 shrink-0 place-items-center rounded-full text-[9px] font-bold", step.done ? "bg-[#1f5fb0] text-white" : "border border-slate-300 text-slate-500")}>{step.view}</span>
            <span className="font-semibold text-slate-700">{step.title}</span>
            <span className="max-w-[210px] truncate text-slate-500" title={step.detail}>{step.detail}</span>
          </li>
        ))}
      </ol>
      <p data-testid="workflow-next" className="m-0 ml-auto min-w-0 truncate text-slate-700" title={next}><b>Next:</b> {next}</p>
    </nav>
  );
}
