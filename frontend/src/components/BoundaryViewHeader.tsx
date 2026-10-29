import { Info } from "lucide-react";
import { Tooltip } from "@mui/material";
import type { ReactNode } from "react";
import { badgeCircle, cx, emphasisText } from "../styles/boundaryUi";

type Props = {
  compact?: boolean;
  index: number;
  title: string;
  hint?: string;
  right?: ReactNode;
};

/**
 * The one identity row every boundary-editor view opens with: a small numbered badge (the same
 * device reused at the Review Queue row level) instead of a text "View N ·" prefix, the view's
 * name at a calm weight, and — instead of a hand-rolled "i" circle — a real info icon when the
 * view needs one. Callers add whatever secondary row (captions, filters, chips) a specific view
 * needs beneath this; this component owns only the consistent top line.
 */
export function BoundaryViewHeader({ index, title, hint, right, compact }: Props) {
  return (
    <header className={cx("flex min-h-0 items-center justify-between gap-2 border-b border-slate-200/80 px-3",compact?"py-1":"py-2.5")}>
      <div className="flex min-w-0 items-center gap-2">
        <span className={badgeCircle}>{index}</span>
        <span className={cx(emphasisText, "truncate")}>{title}</span>
        {hint && (
          <Tooltip title={hint}>
            <Info size={15} className="!shrink-0 !text-slate-400" />
          </Tooltip>
        )}
      </div>
      {right && <div className="flex shrink-0 items-center gap-1.5">{right}</div>}
    </header>
  );
}
