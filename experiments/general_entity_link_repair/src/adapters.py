"""Container adapters: one interface over table cells and text spans (agent-side, label-free).

Each adapter provides
  render(occ, detail)   agent-visible source context, structured (not one flat string)
  attributes(occ)       context attributes usable for grouping and evidence checks
  context_group(occ)    the a-priori grouping used by the simple contextual-filter baseline

The filter rules were fixed before any held-out result was seen:
  tables  same real column header (normalized); with anonymized headers, same table and column
  text    same news-desk topic (headline prefix such as "SOCCER"), plus same NER tag
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

import pandas as pd

from common import CORPUS, assert_no_gold_path, conservative_key

GENERIC_HEADER = re.compile(r"^\s*col(umn)?\s*\d+\s*$", re.IGNORECASE)
TOPIC = re.compile(r"^([A-Z][A-Z /&]+?) - ")
SENTENCE_END = re.compile(r"(?<= [.?!]) ")


def _clip(value: Any, limit: int = 80) -> str:
    text = "" if value is None else str(value)
    return text if len(text) <= limit else text[: limit - 1] + "…"


class TableAdapter:
    container_type = "table"

    def __init__(self, dataset: str):
        path = CORPUS / dataset / "tables.json"
        assert_no_gold_path(path)
        self.dataset = dataset
        self.tables = json.loads(path.read_text())

    @lru_cache(maxsize=256)  # noqa: B019 - adapters live for one process
    def _rows(self, table_id: str) -> list[list[str]]:
        import csv

        path = Path(self.tables[table_id]["path"])
        assert_no_gold_path(path)
        with path.open(newline="", encoding="utf-8", errors="replace") as handle:
            return list(csv.reader(handle))

    def headers(self, table_id: str) -> tuple[list[str], str]:
        table = self.tables[table_id]
        bench = table["benchmark_header"]
        match = table.get("source_match")
        if match:
            return [h if h else bench[i] for i, h in enumerate(match["headers"])], "recovered_from_source_table"
        if all(GENERIC_HEADER.match(h) for h in bench):
            return bench, "anonymized_in_benchmark"
        return bench, "benchmark_header"

    def title(self, table_id: str) -> str | None:
        match = self.tables[table_id].get("source_match")
        return match["title"] if match else None

    def render(self, occ: Any, detail: str = "full") -> dict[str, Any]:
        rows = self._rows(occ.doc_id)
        headers, header_source = self.headers(occ.doc_id)
        r, c = int(occ.row), int(occ.col)
        out: dict[str, Any] = {"container_type": "table", "table_id": occ.doc_id, "table_title": self.title(occ.doc_id),
                               "header_source": header_source, "target_column": headers[c] if c < len(headers) else f"col{c}",
                               "target_cell": occ.mention, "row_index": r}
        if r == 0:
            out["note"] = "The target is a header cell."
            out["header_row"] = [_clip(h) for h in headers]
            return out
        if detail == "full":
            out["row"] = {headers[j] if j < len(headers) else f"col{j}": _clip(v) for j, v in enumerate(rows[r])}
        else:  # compact: the 10 non-empty cells nearest the target column
            near = sorted((j for j, v in enumerate(rows[r]) if v.strip() and j != c), key=lambda j: abs(j - c))[:10]
            out["row"] = {headers[j] if j < len(headers) else f"col{j}": _clip(rows[r][j], 40) for j in sorted(near)}
        if detail == "full":
            out["columns"] = headers
            out["neighbor_rows"] = [[_clip(v, 40) for v in rows[i]] for i in range(max(1, r - 2), min(len(rows), r + 3)) if i != r]
            column = [row[c] for row in rows[1:400] if c < len(row) and row[c]]
            out["other_values_in_column"] = list(dict.fromkeys(_clip(v, 40) for v in column if v != occ.mention))[:12]
            out["table_rows"] = len(rows) - 1
        return out

    def attributes(self, occ: Any) -> dict[str, Any]:
        headers, source = self.headers(occ.doc_id)
        c = int(occ.col)
        header = headers[c] if c < len(headers) else ""
        return {"header": header, "header_source": source, "table_id": occ.doc_id, "column": c, "is_header_cell": int(occ.row) == 0}

    def context_group(self, occ: Any) -> str:
        a = self.attributes(occ)
        if a["header_source"] != "anonymized_in_benchmark" and a["header"] and not GENERIC_HEADER.match(a["header"]):
            return f"header:{conservative_key(a['header'])}"
        return f"column:{a['table_id']}:{a['column']}"


class TextAdapter:
    container_type = "document"

    def __init__(self, dataset: str = "aida"):
        path = CORPUS / dataset / "docs.parquet"
        assert_no_gold_path(path)
        self.docs = pd.read_parquet(path).set_index("doc_id")
        occ_path = CORPUS / dataset / "occurrences.parquet"
        assert_no_gold_path(occ_path)
        occ = pd.read_parquet(occ_path, columns=["occ_id", "doc_id", "start", "end", "mention", "ner_tag"])
        self.mentions_by_doc = {d: g.sort_values("start") for d, g in occ.groupby("doc_id")}

    def topic(self, doc_id: str) -> str:
        match = TOPIC.match(self.docs.loc[doc_id, "title"])
        return match.group(1).strip() if match else "NONE"

    def _sentences(self, text: str) -> list[tuple[int, int]]:
        spans, start = [], 0
        for m in SENTENCE_END.finditer(text):
            spans.append((start, m.start()))
            start = m.end()
        spans.append((start, len(text)))
        return spans

    def render(self, occ: Any, detail: str = "full") -> dict[str, Any]:
        doc = self.docs.loc[occ.doc_id]
        text = doc["text"]
        s, e = int(occ.start), int(occ.end)
        sentences = self._sentences(text)
        idx = next((i for i, (a, b) in enumerate(sentences) if a <= s <= b), 0)
        a, b = sentences[idx]
        marked = text[a:s] + "[[" + text[s:e] + "]]" + text[e:b]
        out: dict[str, Any] = {"container_type": "document", "document_id": occ.doc_id, "headline": doc["title"],
                               "topic_desk": self.topic(occ.doc_id), "mention": occ.mention, "ner_tag": occ.ner_tag,
                               "sentence_with_mention_marked": marked}
        if detail == "full":
            out["previous_sentence"] = text[sentences[idx - 1][0]:sentences[idx - 1][1]] if idx > 0 else None
            out["next_sentence"] = text[sentences[idx + 1][0]:sentences[idx + 1][1]] if idx + 1 < len(sentences) else None
            window = 3000
            lo = max(0, s - window // 2)
            out["document_excerpt"] = ("…" if lo else "") + text[lo:lo + window] + ("…" if lo + window < len(text) else "")
            others = self.mentions_by_doc[occ.doc_id]
            out["other_mentions_in_document"] = list(dict.fromkeys(f"{m} ({t})" for m, t in zip(others.mention, others.ner_tag, strict=True) if m != occ.mention))[:40]
        return out

    def attributes(self, occ: Any) -> dict[str, Any]:
        return {"topic_desk": self.topic(occ.doc_id), "ner_tag": occ.ner_tag, "document_id": occ.doc_id}

    def context_group(self, occ: Any) -> str:
        a = self.attributes(occ)
        return f"topic:{a['topic_desk']}|ner:{a['ner_tag']}"


def text_occurrence_as_visrevamp_case(adapter: TextAdapter, occ: Any, current_qid: str | None) -> dict[str, Any]:
    """Proof of concept: express a text mention in VisRevamp's existing AnnotationCase contract
    (backend/app/schemas.py AnnotationCase; JSON keys read by boundary_graph/features.py).

    What maps cleanly: annotation id, surface value, current entity, container id.
    What must be shoehorned (recorded in `adapter_notes`): row_index/column_index are required
    non-negative ints, so the sentence index stands in for the row and column 0 for the column;
    row_context.values/table_context.headers become named text fields (headline, topic, sentence,
    neighbouring mentions), so header-equality features compare field names, not semantics.
    """
    rendered = adapter.render(occ, "full")
    text = adapter.docs.loc[occ.doc_id, "text"]
    sentence_index = sum(1 for _ in SENTENCE_END.finditer(text[: int(occ.start)]))
    fields = {"headline": rendered["headline"], "topic_desk": rendered["topic_desk"], "ner_tag": rendered["ner_tag"],
              "sentence": rendered["sentence_with_mention_marked"], "previous_sentence": rendered.get("previous_sentence") or "",
              "neighbouring_mentions": "; ".join(rendered["other_mentions_in_document"][:12])}
    return {
        "annotation_id": occ.occ_id, "dataset_id": "aida", "table_id": occ.doc_id,
        "row_index": sentence_index, "column_index": 0, "surface_value": occ.mention,
        "current_predicted_entity": {"entity_id": current_qid, "uri": f"http://www.wikidata.org/entity/{current_qid}"} if current_qid else None,
        "row_context": {"values": list(fields.values()), "neighboring_rows": [], "target_row_offset": 0},
        "column_context": {"header": "mention"},
        "table_context": {"headers": list(fields), "caption": rendered["headline"], "display_name": rendered["headline"]},
        "adapter_notes": {"container_type": "document", "row_index_means": "sentence index", "column_index_means": "unused (0)",
                          "headers_mean": "names of text context fields"},
    }


def adapter_for(dataset: str) -> TableAdapter | TextAdapter:
    return TextAdapter(dataset) if dataset == "aida" else TableAdapter(dataset)
