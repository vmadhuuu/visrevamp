import { ChevronRight } from "lucide-react";
import type { ReactNode } from "react";
import { ui } from "../governance/ui";
import { cx } from "../styles/boundaryUi";

/** The summary row of a <details>: a chevron that turns when open, then the label. The enclosing
 *  <details> needs the `group` class. */
export function Summary({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <summary className={cx(ui.disclosure, ui.focus, className)}>
      <ChevronRight size={15} aria-hidden="true" className="shrink-0 text-slate-400 transition-transform group-open:rotate-90" />
      {children}
    </summary>
  );
}
