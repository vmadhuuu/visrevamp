import { describe, expect, it, vi } from "vitest";
import { resetStudyCase } from "./studyReset";

const ok = () => vi.fn(async () => new Response("{}", { status: 200 })) as unknown as typeof fetch;

describe("resetStudyCase", () => {
  it("does nothing without ?study=fresh, so ordinary sessions keep their history", async () => {
    const post = ok();
    expect(await resetStudyCase("?dataset=reddit-el&plan=reddit-el-people", post)).toBeNull();
    expect(await resetStudyCase("?study=fresh", post)).toBeNull(); // no case to reset
    expect(post).not.toHaveBeenCalled();
  });

  it("resets exactly the case in ?plan= before the page loads", async () => {
    const post = ok();
    expect(await resetStudyCase("?dataset=reddit-el&plan=reddit-el-people&study=fresh", post)).toEqual({ caseId: "reddit-el-people", mode: "fresh", ok: true, status: 200 });
    expect(post).toHaveBeenCalledWith("/api/reference-plans/cases/reddit-el-people/study-reset", { method: "POST" });
  });

  it("starts the repair tasks from the prepared convention with ?study=prepared", async () => {
    const post = ok();
    expect(await resetStudyCase("?dataset=reddit-el&plan=reddit-el-people&study=prepared", post)).toEqual({ caseId: "reddit-el-people", mode: "prepared", ok: true, status: 200 });
    expect(post).toHaveBeenCalledWith("/api/reference-plans/cases/reddit-el-people/study-reset?prepare=true", { method: "POST" });
    expect(await resetStudyCase("?plan=reddit-el-people&study=other", post)).toBeNull();
  });

  it("reports a refusal (server not in study mode) without blocking the page", async () => {
    const warn = vi.spyOn(console, "warn").mockImplementation(() => {});
    const post = vi.fn(async () => new Response("disabled", { status: 403 })) as unknown as typeof fetch;
    expect(await resetStudyCase("?plan=reddit-el-people&study=fresh", post)).toEqual({ caseId: "reddit-el-people", mode: "fresh", ok: false, status: 403 });
    expect(warn).toHaveBeenCalled();
    warn.mockRestore();
  });
});
