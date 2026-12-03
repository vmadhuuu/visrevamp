# Reproducible system demo: Reddit “he”

**Story in one sentence:** correct one mistaken link by reading its comment, show why applying that correction to every matching mention would overreach, then preview and save the narrower repair.

This walkthrough uses the real Reddit Entity Linking case and its ReFinED annotations. It is a system demonstration of review, correction, scoped propagation, preview, approval, and retraction; it is not a benchmark result or evidence that every proposed correction is right.

## Presenter walkthrough

1. **View 1 — choose the task.** Open the `he` case. The queue reports 42 occurrences across five subreddits. Say: “The same surface form appears in different contexts, so a correction needs a scope.”
2. **View 2 — inspect the evidence.** Select `reddit:comment:e7mof4r:7`, the “he” in “I hope he is successful in this,” under the thread “Usain Bolt scores his first professional goal…”. ReFinED links it to Bai He (Q675883) with score 0.80. The comment points to Usain Bolt (Q1189); that entity is not among ReFinED’s candidates.
3. **View 3 — make one correction.** Choose **One mention**, **Other entity**, search for “Usain Bolt,” and select Q1189. Explain that the reviewer reads the comment and chooses the target; the interface does not choose it automatically.
4. **View 4 — make broad scope visible.** Choose the corpus-wide **Every “he”** scope and preview. The preview shows 42 changes, including mentions in unrelated contexts such as politics and basketball. This is the overreach check. Do not save this preview.
5. **Narrow the scope and compare.** Choose **This comment** and preview again. Exactly four annotations in `reddit:comment:e7mof4r` change to Usain Bolt: three Bai He links and one NIL. The other 38 remain unchanged. The fifth extracted “he” in the thread, the letters “he” inside “when” (`e7mr94h:0`), is not among these four and stays untouched.
6. **View the saved decision.** Save the preview. The case plan reports four changed and 38 retained, and the decision is at version 1.
7. **Show history.** Retract the decision. It remains in the decision list as retracted at version 2, with version 1 preserved in its history.

The annotator gold is withheld from the interface. It agrees with Usain Bolt for this example, but only one of three annotators marked these mentions. Treat that as context about this example, not as the basis for the on-screen correction or a general accuracy claim.

## Replay it from a checkout

Install the project prerequisites described in the root [README](../../README.md), including the backend virtual environment and frontend dependencies. Then run the focused browser replay:

```bash
cd frontend
npx playwright install chromium  # one-time browser setup
npx playwright test e2e/reddit-he-demo.spec.ts --workers=1
```

The Playwright configuration starts the test-mode API and frontend, uses a temporary SQLite database, and replays Wikidata search from `backend/tests/fixtures/kg/search.json`. The case data and ReFinED output are the checked-in Reddit fixtures. No model call or live Wikidata request is needed. The test checks the four changed occurrence IDs, the 38 retained count, that previewing writes no decision, and the save/retraction versions. It also writes the six screenshots below.

For a presentation, open the app at `/?dataset=reddit-el&plan=reddit-el-he` in an environment serving this reference-plan case, then follow the presenter walkthrough. The browser replay is the self-contained way for another checkout to reproduce the exact sequence and counts.

## Screenshots

1. [Case overview](screenshots/reddit-he-1-overview.png)
2. [Selected mention and evidence](screenshots/reddit-he-2-evidence.png)
3. [Corpus-wide overreach preview](screenshots/reddit-he-3-overreach.png)
4. [Four-change bounded preview](screenshots/reddit-he-4-bounded-preview.png)
5. [Saved decision](screenshots/reddit-he-5-saved.png)
6. [Retraction and history](screenshots/reddit-he-6-retracted.png)
