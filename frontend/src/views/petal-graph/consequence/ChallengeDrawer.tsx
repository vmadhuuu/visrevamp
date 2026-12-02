import { useEffect, useRef, useState, type ReactNode } from "react";
import { LoaderCircle, X } from "lucide-react";
import type { ChallengeKind, Expectation, ExpectedAction } from "../../../types";
import { referencePlanApi } from "../../../services/referencePlanApi";
import { cx } from "../../../styles/boundaryUi";
import { CONCERNS, mac } from "./drawerUi";

// ── ChallengeDrawer.tsx ───────────────────────────────────────────────────────────────────────
/**
 * View 4's left drawer: the selected occurrence and its counterexample workflow, beside the field (which it pushes
 * right), so every preview's effect stays visible on the field and in the flow below while the reviewer works.
 * A quiet sidebar: a title bar, grouped inset sections, short labels; explanations are tooltips. The source passage
 * is not repeated here: View 2 shows it.
 */

/** A small uppercase section heading. */
export const Section = ({ title, children, testId }: { title: string; children: ReactNode; testId?: string }) =>
  <section data-testid={testId} className="grid gap-1.5"><h3 className={cx("m-0", mac.label)}>{title}</h3>{children}</section>;

/** The drawer: pushes the field right while open; Escape closes it (the caller decides what closing means). */
export function DrawerShell({ open, onClose, closable = true, title, accessory, children, footer, testId = "challenge-drawer" }: {
  open: boolean; onClose: () => void; closable?: boolean; title?: ReactNode; accessory?: ReactNode; children: ReactNode; footer?: ReactNode; testId?: string;
}) {
  return <aside data-testid={testId} data-open={open} aria-hidden={!open} aria-label="Occurrence and challenge"
    {...(!open ? { inert: "" } : {})}
    onKeyDown={(event) => { if (event.key === "Escape" && closable) { event.stopPropagation(); onClose(); } }}
    className={cx("relative z-10 min-h-0 shrink-0 overflow-hidden bg-[#f3f4f6] transition-[width,box-shadow] duration-200 ease-out motion-reduce:transition-none",
      open ? "w-[min(340px,48%)] shadow-[0.5px_0_0_rgba(15,23,42,0.14),12px_0_24px_-16px_rgba(15,23,42,0.35)]" : "w-0")}>
    <div className={cx("grid h-full w-[min(340px,100%)] min-w-[260px] grid-rows-[auto_minmax(0,1fr)_auto] transition-[transform,opacity] duration-200 ease-out motion-reduce:transition-none",
      open ? "translate-x-0 opacity-100" : "-translate-x-3 opacity-0")}>
      <header className="flex h-9 min-w-0 items-center gap-2 border-b border-[rgba(15,23,42,0.08)] bg-[#f3f4f6]/90 pl-3 pr-1.5 backdrop-blur">
        <div data-testid="drawer-title" className="flex min-w-0 flex-1 items-center gap-1.5 text-[12.5px] font-semibold text-slate-800">{title}</div>
        {accessory}
        {closable && <button type="button" data-testid="drawer-close" aria-label="Close" title="Close (Esc)" onClick={onClose}
          className="grid h-6 w-6 shrink-0 place-items-center rounded-full text-slate-400 transition-colors hover:bg-black/[0.06] hover:text-slate-700"><X size={13} strokeWidth={2.2} /></button>}
      </header>
      <div className="min-h-0 overflow-y-auto px-3 py-3">{children}</div>
      {footer}
    </div>
  </aside>;
}

export type Adopting = { ids: string[]; kind: ChallengeKind; feedback: string; step: string; error: string; expectation?: Expectation | null };

/** What the reviewer says should happen instead (decision 309): the outcome a fix is checked against, not only "this is wrong". */
const EXPECTATIONS: Array<{ value: ExpectedAction; label: string; help: string }> = [
  { value: "set_entity", label: "Link to…", help: "It should link to another entity: search Wikidata and pick it." },
  { value: "set_nil", label: "No link", help: "It should carry no link (NIL). Excluding it from the convention would keep its current link, so that alone does not count." },
  { value: "keep_existing", label: "Keep current", help: "Its current annotation is right: the proposal should not change it." },
  { value: "withhold", label: "Withhold", help: "Nothing should be proposed until the evidence settles it." },
];

/** "It should…": one optional choice of four, and for "Link to…" an entity from Wikidata search (verified ids only). */
function ExpectationPicker({ value, onChange, disabled }: { value: Expectation | null; onChange: (next: Expectation | null) => void; disabled: boolean }) {
  const [results, setResults] = useState<Array<{ id: string; label: string; description?: string }>>([]);
  const [searching, setSearching] = useState(false);
  const [error, setError] = useState("");
  const search = async (query: string) => {
    if (query.trim().length < 2) return;
    setSearching(true); setError("");
    try { setResults((await referencePlanApi.entitySearch(query.trim())).results); } catch (failure) { setError(failure instanceof Error ? failure.message : String(failure)); } finally { setSearching(false); }
  };
  const action = value?.expected_action ?? null;
  return <div data-testid="challenge-expectation" data-expected={action ?? "unstated"} className="grid gap-1.5">
    <div role="radiogroup" aria-label="It should" className="flex min-w-0 flex-wrap items-center gap-1">
      <span className={cx("mr-0.5", mac.meta)}>It should</span>
      {EXPECTATIONS.map((option) => <button key={option.value} type="button" role="radio" aria-checked={action === option.value} data-testid={`expect-${option.value}`} disabled={disabled} title={option.help}
        onClick={() => onChange(action === option.value ? null : option.value === "set_entity" ? { expected_action: "set_entity", expected: null } : { expected_action: option.value })}
        className={cx("h-6 rounded-full px-2 text-[11.5px] transition-colors disabled:opacity-60",
          action === option.value ? "bg-[#0a64d6] font-semibold text-white" : "bg-[rgba(15,23,42,0.06)] text-slate-600 hover:bg-[rgba(15,23,42,0.1)]")}>{option.label}</button>)}
    </div>
    {action === "set_entity" && <div className="grid gap-1">
      <form className="flex min-w-0 items-center gap-1.5" onSubmit={(event) => { event.preventDefault(); void search(String(new FormData(event.currentTarget).get("q") ?? "")); }}>
        <input name="q" data-testid="expected-entity-search" aria-label="Search Wikidata for the expected entity" placeholder="Search Wikidata…" disabled={disabled} className={cx(mac.field, "py-0.5")} />
        <button type="submit" className={mac.secondary} disabled={disabled || searching}>{searching ? <LoaderCircle size={12} className="animate-spin" aria-hidden="true" /> : "Search"}</button>
      </form>
      {results.length > 0 && <select data-testid="expected-entity" aria-label="Expected entity" value={value?.expected?.id ?? ""} disabled={disabled} className={cx(mac.field, "py-0.5")}
        onChange={(event) => { const hit = results.find((r) => r.id === event.target.value); onChange({ expected_action: "set_entity", expected: hit ? { kind: "entity", id: hit.id, title: hit.label } : null }); }}>
        <option value="">Choose the entity…</option>
        {results.map((r) => <option key={r.id} value={r.id}>{r.label} ({r.id}){r.description ? ` · ${r.description}` : ""}</option>)}
      </select>}
      {error && <p role="alert" className="m-0 text-[12px] text-[#b42318]">{error}</p>}
    </div>}
  </div>;
}

/**
 * Starting a challenge: what is wrong (one of three concerns), optionally a note in the reviewer's words (recorded with
 * the challenge; the AI reads it when asked for a reusable fix), then one explicit click. A draft reading must be
 * adopted first: authorizing its text and approving the reading the reviewer previewed, with their reason.
 */
export function ChallengeStarter({ count, mode, note, onStart, onAdopt, adopting, starting = false }: {
  count: number;
  /** challenge: an adopted reading; adopt: a previewed draft that can be adopted here; unavailable: `note` says why. */
  mode: "challenge" | "adopt" | "unavailable";
  note?: string;
  onStart: (kind: ChallengeKind, feedback: string, expectation: Expectation | null) => void;
  onAdopt: (kind: ChallengeKind, feedback: string, reason: string, expectation: Expectation | null) => void;
  adopting?: Adopting | null;
  starting?: boolean;
}) {
  const [kind, setKind] = useState<ChallengeKind>(adopting?.kind ?? "outside_scope");
  const [feedback, setFeedback] = useState(adopting?.feedback ?? "");
  const [reason, setReason] = useState("");
  const [expectation, setExpectation] = useState<Expectation | null>(adopting?.expectation ?? null);
  // "Link to…" needs its entity before the challenge is recorded; the other three name no target.
  const incomplete = expectation?.expected_action === "set_entity" && !expectation.expected;
  const first = useRef<HTMLButtonElement>(null);
  useEffect(() => { if (mode !== "unavailable") first.current?.focus({ preventScroll: true }); }, [mode]);
  if (mode === "unavailable") return <p data-testid="challenge-starter" data-mode="unavailable" className="m-0 px-1">
    <span data-testid="challenge-unavailable" className={mac.meta}>{note}</span></p>;
  const busy = Boolean(adopting && !adopting.error) || starting;
  const what = count === 1 ? "repair" : `${count} repairs`;
  return <section data-testid="challenge-starter" data-mode={mode} className="grid gap-3">
    <Section title="What's wrong">
      <div role="radiogroup" aria-label="What is wrong" className="grid grid-cols-3 gap-0.5 rounded-[8px] bg-[rgba(15,23,42,0.06)] p-0.5">
        {CONCERNS.map(({ kind: value, label, help, Icon }, index) => <button key={value} ref={index === 0 ? first : undefined} type="button" role="radio" aria-checked={kind === value}
          data-testid={`concern-${value}`} disabled={busy} title={help} onClick={() => setKind(value)}
          className={cx("grid min-w-0 justify-items-center gap-0.5 rounded-[6px] px-1 py-1.5 text-[11.5px] leading-tight transition-all disabled:opacity-60",
            kind === value ? "bg-white font-semibold text-slate-900 shadow-[0_0_0_0.5px_rgba(15,23,42,0.1),0_1px_3px_rgba(15,23,42,0.12)]" : "text-slate-500 hover:text-slate-800")}>
          <Icon size={15} aria-hidden="true" className={kind === value ? "text-[#0a64d6]" : "text-slate-400"} />{label}
        </button>)}
      </div>
      <textarea data-testid="challenge-feedback" aria-label="Note" title="Optional. Recorded with the challenge; the AI reads it when you ask it for a fix." rows={2} maxLength={2000}
        value={feedback} disabled={busy} onChange={(event) => setFeedback(event.target.value)} placeholder="Note (optional)" className={cx(mac.field, "resize-none")} />
      <ExpectationPicker value={expectation} onChange={setExpectation} disabled={busy} />
    </Section>
    {mode === "adopt" ? <Section title="Adopt draft" testId="adopt-to-challenge">
      <input data-testid="adopt-reason" aria-label="Reason for adopting" value={reason} disabled={busy} onChange={(event) => setReason(event.target.value)} placeholder="Reason (required)"
        title="Adopting authorizes this convention and approves the reading you previewed, as View 3 does. Nothing is applied to annotations; you can retract it in View 3." className={mac.field} />
      <button type="button" data-testid="adopt-and-challenge" disabled={busy || !reason.trim() || incomplete} onClick={() => onAdopt(kind, feedback.trim(), reason.trim(), expectation)}
        title={reason.trim() ? "Authorize this convention, approve its reading, compute its repairs, then open the challenge. Nothing is applied." : "Give a reason"} className={cx(mac.primary, "w-full")}>
        {busy && <LoaderCircle size={13} className="animate-spin" aria-hidden="true" />}Adopt and challenge</button>
      <p className={cx("m-0 px-1", mac.meta)}>Nothing is applied to annotations.</p>
    </Section> : <button type="button" data-testid="challenge-this-repair" disabled={busy || incomplete} title={incomplete ? "Choose the entity it should link to, or clear “Link to…”" : undefined}
      onClick={() => onStart(kind, feedback.trim(), expectation)} className={cx(mac.primary, "w-full")}>
      {starting && <LoaderCircle size={13} className="animate-spin" aria-hidden="true" />}Challenge {what}</button>}
    {adopting && <p data-testid="adopt-progress" role={adopting.error ? "alert" : "status"} className={cx("m-0 flex items-center gap-1.5 px-1 text-[12px]", adopting.error ? "text-[#b42318]" : "text-slate-500")}>
      {!adopting.error && <LoaderCircle size={12} className="animate-spin" aria-hidden="true" />}{adopting.error || adopting.step}</p>}
  </section>;
}
