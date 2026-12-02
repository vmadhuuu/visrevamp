/**
 * Usability-study sessions (docs/decisions.md 316). With `?study=fresh&plan=<case>` in the URL, every page load first
 * asks the backend to delete that case's conventions, interpretations, challenges and decisions, so each participant
 * (and each refresh) starts from the same, empty state (for authoring a convention). With `?study=prepared`, the case
 * is cleared and then given its prepared convention and accepted examples, so the repair tasks start from the
 * recorded walkthrough. The backend refuses unless started with STUDY_RESET_ENABLED=1; without the URL flag nothing
 * is reset and history is kept as usual.
 */
export type StudyReset = { caseId: string; mode: "fresh" | "prepared"; ok: boolean; status: number } | null;

export async function resetStudyCase(search: string, post: typeof fetch = fetch): Promise<StudyReset> {
  const params = new URLSearchParams(search);
  const caseId = params.get("plan");
  const mode = params.get("study");
  if ((mode !== "fresh" && mode !== "prepared") || !caseId) return null;
  const query = mode === "prepared" ? "?prepare=true" : "";
  try {
    const response = await post(`/api/reference-plans/cases/${encodeURIComponent(caseId)}/study-reset${query}`, { method: "POST" });
    if (!response.ok) console.warn(`Study reset for ${caseId} was refused (${response.status}): ${await response.text()}`);
    return { caseId, mode, ok: response.ok, status: response.status };
  } catch (error) {
    console.warn(`Study reset for ${caseId} failed`, error);
    return { caseId, mode, ok: false, status: 0 };
  }
}
