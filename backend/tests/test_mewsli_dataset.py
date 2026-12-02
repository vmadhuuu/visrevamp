"""Mewsli-9 English WikiNews (decision 303): our standard-library WikiNews cleaner and the integrated dataset.

The article text is re-extracted from the pinned dump by scripts/text_dataset_bundle.py (Mewsli's patched
WikiExtractor is not run); the authors' links are Mewsli's mentions and their Wikidata ids are evaluation gold."""

import importlib.util
import json
from pathlib import Path

from app.evaluation.reference_gold import GOLD_DIR
from app.reference_planner.cases import load_case, load_datasets

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "text_dataset_bundle.py"
ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("text_dataset_bundle", SCRIPT)
bundle = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bundle)

WIKITEXT = """{{Infobox Sport}}{{byline|date=March 3, 2007|location=[[Melbourne]], [[Australia]]}}
'''[[w:England cricket team|England]]''' beat {{w|Australia national cricket team|Australia}} at the [[w:Melbourne Cricket Ground]]<ref>A note</ref>.
[[File:MCG.jpg|thumb|The [[w:Melbourne Cricket Ground|MCG]] at night]]
{| class="wikitable"
| a || b
|}
* The [[Wikinews:Water cooler|water cooler]] said &quot;hello&quot;.
<!-- hidden -->
== Sources ==
* {{source|url=http://example.org|title=[[w:England|England]] wins}}
[[Category:Cricket]] [[de:Etwas]]
"""


def test_the_cleaner_keeps_readable_text_and_the_authors_wikipedia_links_with_exact_spans():
    text, links = bundle.wikinews_text(WIKITEXT)
    assert text.startswith("England beat Australia at the Melbourne Cricket Ground.")  # infobox and byline dropped
    assert 'The water cooler said "hello".' in text
    for gone in ("{{", "}}", "[[", "]]", "<ref", "wikitable", "MCG", "hidden", "Sources", "Category", "Etwas", "'''"):
        assert gone not in text, gone
    # Only Wikipedia links are mentions (internal WikiNews links are plain text); spans index the cleaned text.
    assert [(text[link["start"]:link["end"]], link["target"]) for link in links] == [
        ("England", "England cricket team"),
        ("Australia", "Australia national cricket team"),
        ("Melbourne Cricket Ground", "Melbourne Cricket Ground"),
    ]


def test_the_cleaner_reads_the_article_date():
    assert bundle._date(WIKITEXT) == "March 3, 2007"
    assert bundle._date("{{date|November 16, 2004}} text") == "November 16, 2004"
    assert bundle._date("no date") == ""


def test_mewsli_cases_carry_ai_links_only_and_their_gold_is_withheld():
    dataset = next(d for d in load_datasets() if d["id"] == "mewsli9-en")
    assert dataset["evaluation_withheld"] == ["Mewsli-9 links"] and dataset["annotator_panel"] is None
    assert [v["kind"] for v in dataset["annotation_versions"]] == ["prediction"]
    assert "CC BY 2.5" in dataset["license_note"]
    # The builder's top 15, plus the EuroVis extension E-1's held-out cases (ranks 16-164; decision 312).
    extension = ROOT / "evaluation" / "eurovis" / "final-study" / "extension-mewsli9" / "case_selection.json"
    held_out = {row["case"] for row in json.loads(extension.read_text())["cases"]} if extension.is_file() else set()
    assert 3 <= len(set(dataset["cases"]) - held_out) <= 15 and held_out <= set(dataset["cases"])
    for case_id in dataset["cases"]:
        case = load_case(case_id)
        assert case.working_reference == "refined" and case.references == {}
        assert case.provenance["selection"].startswith("label-blind")
        assert len(case.occurrences) >= 3 and all(o.references == {} and o.panel is None for o in case.occurrences)
        assert (GOLD_DIR / f"{case_id}.json").is_file()  # offline evaluation only
