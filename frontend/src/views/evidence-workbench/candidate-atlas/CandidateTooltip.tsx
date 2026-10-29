import type { CandidateEvidenceRow } from "../logic/candidateEvidence";
import { entityLabel, evidenceValue, type EvidenceKey } from "./atlasShared";

export function CandidateTooltip({
  row,
  storedLabel,
}: {
  row: CandidateEvidenceRow;
  storedLabel: string;
}) {
  const value = (key: EvidenceKey) => {
    const score = evidenceValue(row, key);
    return score === null ? "not stored" : `${Math.round(score * 100)}/100`;
  };
  return (
    <div className="max-w-[330px] p-0.5 text-[11px] leading-snug">
      <p className="m-0 font-bold">
        #{row.rank} · {entityLabel(row)}
        {row.isCurrent ? " · current" : ""}
      </p>
      <p className="m-0 mt-0.5 break-all opacity-75">
        {row.candidate.kg_source}
        {row.candidate.uri ? ` · ${row.candidate.uri}` : ""}
      </p>
      <p className="m-0 mt-1.5">
        {row.candidate.description || "No stored description."}
      </p>
      <p className="m-0 mt-1.5 opacity-85">
        Name {value("name")} · Row context {value("context")} · {storedLabel}{" "}
        {value("stored")}
      </p>
      {row.candidate.types.length > 0 && (
        <p className="m-0 mt-1 opacity-75">
          <b>Types:</b> {row.candidate.types.slice(0, 5).join(" · ")}
        </p>
      )}
      {row.candidate.aliases.length > 0 && (
        <p className="m-0 mt-1 opacity-75">
          <b>Aliases:</b> {row.candidate.aliases.slice(0, 5).join(" · ")}
        </p>
      )}
      <p className="m-0 mt-1 opacity-75">
        <b>Shared row/table terms:</b>{" "}
        {row.sharedContextTerms.length
          ? row.sharedContextTerms.join(" · ")
          : "none stored"}
      </p>
    </div>
  );
}
