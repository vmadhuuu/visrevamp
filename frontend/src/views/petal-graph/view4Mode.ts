export type View4Mode = "boundary" | "consequences";

/** `?view4=consequences` opens a planner region in Consequences mode; Boundary is the default. */
export const initialView4Mode = (search: string): View4Mode => (new URLSearchParams(search).get("view4") === "consequences" ? "consequences" : "boundary");
