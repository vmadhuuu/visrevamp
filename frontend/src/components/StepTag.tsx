import type { ReactNode } from "react";

/** The review step a view serves (Discover, Inspect, Decide, Preview), next to its title. */
export function StepTag({ children }: { children: ReactNode }) {
  return <span data-testid="step-tag" className="ml-1.5 rounded-sm bg-slate-100 px-1 align-[1px] text-[8.5px] font-bold uppercase tracking-[.08em] text-slate-500">{children}</span>;
}
