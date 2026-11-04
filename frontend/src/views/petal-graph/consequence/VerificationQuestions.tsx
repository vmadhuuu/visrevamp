import { useGovernance } from "../../../governance/context";
import { cx } from "../../../styles/boundaryUi";
import type { VerificationQuestion } from "../../../types";

/**
 * EXPERIMENTAL: decision-sensitive verification. While View 3 previews a draft, the backend asks
 * which few questions have answers that change the draft's downstream outcomes most (each answer
 * planned counterfactually; observable evidence only; backend reference_planner/experimental).
 * Choosing an answer sends it to View 3 as an edit of its form, which re-previews it; View 4 then
 * shows the changed consequences. Nothing here saves, applies or authors a decision.
 */
const button = "rounded border border-slate-300 bg-white px-1.5 py-px text-[10px] font-semibold text-slate-700 hover:border-[#1f5fb0] hover:text-[#155d8d]";

export function VerificationQuestions({ questions, anchor, surfaceOf, petalOf, onSelect, onHighlight }: {
  questions: VerificationQuestion[];
  anchor: string;
  surfaceOf: (caseId: string) => string;
  petalOf: (caseId: string) => string;
  /** Workspace case ids are the bridged ids of occurrences; the caller maps. */
  onSelect: (occurrenceId: string) => void;
  onHighlight: (label: string, occurrenceIds: string[]) => void;
}) {
  const governance = useGovernance()!;
  return <div data-testid="verification-questions" className="grid gap-1">
    <p className="m-0 text-slate-500">Experimental: questions whose answers change this draft's consequences most (each answer previewed by the planner). An answer only edits View 3's draft.</p>
    {questions.map((question) => <div key={question.id} data-testid="verification-question" data-kind={question.kind} data-divergence={question.divergence}
      className="grid min-w-0 gap-0.5 border-t border-slate-100 pt-1 text-[10px]">
      <p className="m-0 truncate font-semibold text-slate-800" title={question.prompt}>{question.prompt}</p>
      <p className="m-0 truncate text-slate-500" title={question.reasons.join("\n")}>{question.reasons.join(" · ")}
        {question.examples.length > 0 && <> · e.g. {question.examples.map((id, index) => <button key={id} type="button" data-testid="verification-example"
          className="mx-0.5 text-[#155d8d] hover:underline" title={index ? "A changed mention this answer leaves alone" : "A mention this answer changes"}
          onClick={() => onSelect(id)}>{surfaceOf(id)} in {petalOf(id)}</button>)}</>}
      </p>
      <div className="flex flex-wrap items-center gap-1">
        {question.answers.map((answer) => <button key={answer.id} type="button" data-testid={`verification-answer-${answer.id}`}
          className={cx(button, !answer.amendment && "text-slate-500")}
          title={answer.amendment ? `Edits View 3's draft; ${answer.changes.length} outcome(s) differ from the current preview` : "Keeps the draft as it is"}
          onMouseEnter={() => answer.changes.length && onHighlight(`${answer.label} (View 4, experimental)`, answer.changes)}
          onClick={() => {
            if (!answer.amendment) return;
            governance.requestAmend(answer.amendment, anchor);
            governance.requestFocus("decision", anchor);
          }}>
          {answer.label}{answer.amendment && <span className="ml-1 font-normal tabular-nums text-slate-500">Δ{answer.changes.length}</span>}
        </button>)}
      </div>
    </div>)}
  </div>;
}
