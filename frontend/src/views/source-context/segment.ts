import { ui } from "../../governance/ui";
import { cx } from "../../styles/boundaryUi";

/** One button of a segmented switch (View 2's inspection and concordance controls). */
export const segment = (active: boolean) => cx("rounded-md px-2.5 py-1 text-[12.5px] font-semibold", ui.focus, active ? "bg-white text-slate-900 shadow-sm" : "text-slate-500 hover:text-slate-800");
