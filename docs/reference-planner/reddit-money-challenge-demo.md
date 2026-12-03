# System demo: challenge and refine Reddit “money”

This follows the paper’s Review Queue → Document Context → Intent → Consequences flow. It shows how a reviewer-authored convention produces an initial plan, how a challenge can revise the shared scope, and how the reviewer inspects the revision’s reach before authorizing it.

## Presenter script

1. **View 1 — choose “money.”** Open `/?dataset=reddit-el&plan=reddit-el-money`. The selected population contains 25 mentions. Say: “I’m going to state the convention I want and inspect where it leads.”
2. **Views 2 and 3 — inspect and write.** Use the convention: “In these Reddit discussions, money links to the United States dollar, the currency the Federal Reserve issues.” Enter its structured reading from the fixed fixture. It says the mention `money` targets USD (Q4917). Approve the reading to compute the plan.
3. **View 4 — show the initial proposal.** The plan proposes 22 repairs. This is intentionally broad: contexts such as saving or investing money may refer to money generally, not specifically US dollars. No annotation has been changed.
4. **Select one proposed Economics mention.** Click “Wealthy millennials are saving their money instead of investing it.” The occurrence card should show that single mention in its Economics context.
5. **Challenge it and choose the reusable option.** Choose **Outside the convention** and enter: “This Economics use does not necessarily denote the US dollar; the shared convention is too broad here.” In the challenge menu choose **A · Refine the rule**, select **Not when subreddit is “Economics,”** and click that option’s **Preview**. Do not choose **B · Exclude only this**; that is the local exception and changes only the challenged occurrence.
6. **Check the preview’s reach.** The rule affects 10 occurrences total: the challenged mention plus nine others. The screen shows **8 repairs prevented · 2 more outside scope · 15 unchanged**. Open and inspect all nine additional occurrences. This is a candidate boundary rule inferred from shared subreddit metadata; the count shows its reach, not that the rule is semantically correct.
7. **Authorize only after review.** Acknowledge the nine additional cases and authorize the refinement with a reason. The recomputed plan proposes 14 repairs. The annotation links themselves remain unchanged; this authorizes the revised plan for review, it does not silently apply it.

The key demo claim is inspectable reach: a challenge about two examples can change the shared interpretation and affect other occurrences. The reviewer must decide whether that broader rule is justified.

## Deterministic replay

From a checkout with the project prerequisites installed (see the root [README](../../README.md)):

```bash
cd frontend
npx playwright install chromium  # one-time browser setup
npx playwright test e2e/reddit-money-challenge-demo.spec.ts --workers=1
```

The replay starts a test API and frontend with a temporary SQLite database. It uses checked-in Reddit/ReFinED data and recorded Wikidata/context answers; it makes no live provider calls. It checks the 22 → 14 repair counts, the two challenged plus eight additional affected occurrences, explicit authorization, and that no annotation decisions were applied. It captures:

- [View 1 overview](screenshots/reddit-money-demo-1-overview.png)
- [Written convention](screenshots/reddit-money-demo-2-convention.png)
- [Initial plan](screenshots/reddit-money-demo-3-initial-plan.png)
- [Challenge preview](screenshots/reddit-money-demo-4-challenge-preview.png)
- [Review before authorization](screenshots/reddit-money-demo-5-review-before-authorization.png)
- [Authorized revised plan](screenshots/reddit-money-demo-6-authorized-plan.png)

The convention and interpretation are stored in [reddit-el-money.json](../../backend/tests/fixtures/conventions/reddit-el-money.json). The broader case-study context appears in the paper’s Reddit “power” example; that example diagnoses a retrieval failure and keeps its correction local, while this demo exercises a reusable scope refinement.
