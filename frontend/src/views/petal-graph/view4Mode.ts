export type View4Mode = "boundary" | "consequences";

/** A planner region opens in Consequences, the governed planner's outcomes for any medium. The
 * HarmonyGNN Boundary mode is kept as a legacy capability: `?view4=boundary` opens it. */
export const initialView4Mode = (search: string): View4Mode => (new URLSearchParams(search).get("view4") === "boundary" ? "boundary" : "consequences");
