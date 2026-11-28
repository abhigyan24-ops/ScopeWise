# Tuning log, lane L (dev-wiring only)

<!-- entries below -->

## Round 1 — 2026-11-28 16:43 (+05:30) | B0 (dev-wiring)
- **Before (`runs/l_failures_B0.md`)**: `large: valid tag 7/9, tag and citation rule met 7/9` (`turns correct 6/9 (debugging only)`). Section A: 2 missing-tag follow-ups (`d02 t1`, `d02 t2`). Section B: 2 wrong-tag turns (`d01 t0`, `d02 t0`, `[ANSWER]` with hypothetical example instead of `[CLARIFY]`).
- **Reason**: `parse_tag` strips tags before saving assistant history, so `large` imitated untagged history on follow-ups (`d02 t1`, `d02 t2`). Also, on `"What is my daily meal limit?"` (`d01 t0`, `d02 t0`), `large` answered with a hypothetical example instead of asking `[CLARIFY]` for missing grade and city tier. Tightened the tag-on-every-turn and `[CLARIFY]` rules and added one short multi-turn example using invented topic `parking` (`[parking-001]`, no real limits/numbers).
- **Exact prompt change (`src/galent/pipeline.py`, `SYSTEM`)**:
  - Replaced `Answer ONLY from the policy excerpts provided. Start your reply with exactly one tag:` with:
    ```text
    Answer ONLY from the policy excerpts provided.
    Start EVERY reply (including follow-ups, even if earlier messages have no tag) with exactly one tag:
    ```
  - Replaced `[CLARIFY] ask ONE short question when a needed detail (such as grade or city tier) is missing.` with:
    ```text
    [CLARIFY] when a needed user detail (such as grade or city tier) is missing, do not give an example or partial answer; ask ONE short question for all missing details.
    ```
  - Added at the end of `SYSTEM`:
    ```text

    Example (start every turn with a tag):
    - User: "What is my parking allowance?"
      [CLARIFY] Which lot and permit type do you use?
    - User: "West Lot, monthly."
      [ANSWER] Monthly parking at West Lot is covered at the posted rate [parking-001].
    - User: "What about daily?"
      [ANSWER] Daily parking at West Lot requires a visitor pass [parking-001].
    ```
- **After (`runs/l_tag_history.txt`, 20:22)**: `large: valid tag 8/9, tag and citation rule met 8/9 | turns correct 8/9 (debugging only)` (`d01 t0`, `d02 t0`, and `d02 t1` fixed; 1 format miss left on `d02 t2`).
- **Kept or reverted**: Kept (committed as safe checkpoint before Round 2).

## Round 2 — 2026-11-28 20:25 (+05:30) | B0 (dev-wiring)
- **Before (`runs/l_failures_B0.md`)**: `large: valid tag 8/9, tag and citation rule met 8/9` (`turns correct 8/9 (debugging only)`). Section A: 1 missing-tag follow-up (`d02 t2`, `"What about Tier 2?"`, omitted `[ANSWER]`). Section B: 1 content/retrieval error (`d05 t0`, format ok).
- **Reason**: On `d02 t2`, the prior assistant turn (`d02 t1`) in saved conversation history had its `[ANSWER]` tag stripped by `parse_tag`, so the model mirrored the untagged opening of its previous turn on the `"What about Tier 2?"` follow-up. The Round 1 example still showed `[ANSWER]` on the preceding turn before `"What about daily?"` rather than an untagged prior assistant turn. Clarified that saved history strips tags from earlier assistant replies and rewrote the `parking` (`[parking-001]`) example into two short examples where `Example 2` explicitly shows starting with `[ANSWER]` after an untagged assistant reply in history.
- **Exact prompt change (`src/galent/pipeline.py`, `SYSTEM`)**:
  - Replaced `Start EVERY reply (including follow-ups, even if earlier messages have no tag) with exactly one tag:` with:
    ```text
    Start EVERY reply (including follow-ups; saved history strips tags from earlier assistant replies, so never omit the tag) with exactly one tag:
    ```
  - Replaced the single `Example (start every turn with a tag):` block with:
    ```text
    Example 1 (missing detail, then answer):
    - User: "What is my parking allowance?"
      [CLARIFY] Which lot and permit type do you use?
    - User: "West Lot, monthly."
      [ANSWER] Monthly parking at West Lot is covered at the posted rate [parking-001].

    Example 2 (follow-up after an untagged assistant reply in history):
    - Prior assistant reply in history (tag stripped): "Monthly parking at West Lot is covered at the posted rate [parking-001]."
    - User: "What about daily?"
      [ANSWER] Daily parking at West Lot requires a visitor pass [parking-001].
    ```
- **After (`runs/l_tag_history.txt`, 20:26)**: `large: valid tag 8/9, tag and citation rule met 8/9 | turns correct 7/9 (debugging only)` (`d01 t0`/`d02 t0` regressed to `[ANSWER]` and `d02 t2` still omitted `[ANSWER]`).
- **Kept or reverted**: Reverted (`git restore src/galent/pipeline.py` back to Round 1 `83553b6`).

## Round 3 — 2026-11-28 20:47 (+05:30) | B0 (dev-wiring)
- **Before (`runs/l_failures_B0.md`)**: `large: valid tag 8/9, tag and citation rule met 8/9` (`runs/l_failures_B0.md` still shows `turns correct 7/9 (debugging only)` from the 20:26 reverted Round 2 run; the reverted-to Round 1 baseline `83553b6` at 20:22 in `runs/l_tag_history.txt` was `large: valid tag 8/9, tag and citation rule met 8/9 | turns correct 8/9 (debugging only)` with Section A's single format miss on `d02 t2`, `"What about Tier 2?"`, starting directly with `'For Grade 3 in Tier 2, ...'` without `[ANSWER]`).
- **Reason**: On `d02 t2`, the prior assistant turn (`d02 t1`) in conversation history had its `[ANSWER]` tag stripped by `parse_tag`, so on `"What about Tier 2?"` `large` started directly with plain prose (`"For ..."`) instead of `[ANSWER]`. Round 2 showed that adding a second `[ANSWER]` example with `"Prior assistant reply in history (tag stripped)"` caused `d01 t0`/`d02 t0` to regress back to `[ANSWER]` while `d02 t2` still omitted `[ANSWER]`. Kept Round 1's `[CLARIFY]` rule and single 3-turn `parking` (`[parking-001]`) example intact, tightened the header rule so the very first characters of every reply—including short follow-ups like `"What about ..."`—must be one of `[ANSWER]`, `[CLARIFY]`, `[REFUSE]`, or `[HANDOFF]` (never plain prose like `"For ..."`), and adjusted the `"What about daily?"` turn in the `parking` example to demonstrate `[ANSWER] For ...`.
- **Exact prompt change (`src/galent/pipeline.py`, `SYSTEM`)**:
  - Replaced `Start EVERY reply (including follow-ups, even if earlier messages have no tag) with exactly one tag:` with:
    ```text
    The very first characters of EVERY reply—including short follow-ups like "What about ..." and even if earlier messages have no tag—must be [ANSWER], [CLARIFY], [REFUSE], or [HANDOFF] (exactly one tag, never plain prose like "For ..."):
    ```
  - Replaced `Example (start every turn with a tag):` with:
    ```text
    Example (start EVERY turn with a tag, never plain prose):
    ```
  - Replaced `[ANSWER] Daily parking at West Lot requires a visitor pass [parking-001].` in the `parking` example with:
    ```text
    [ANSWER] For daily parking at West Lot, a visitor pass is required [parking-001].
    ```
- **After (`runs/l_tag_history.txt`, 20:49)**: `large: valid tag 8/9, tag and citation rule met 8/9 | turns correct 5/9 (debugging only)` (`d01 t0`/`d02 t0` regressed to `[ANSWER]`, `d02 t1` answered `500`, and `d02 t2` stayed untagged).
- **Kept or reverted**: Reverted (`git restore src/galent/pipeline.py` back to Round 1 `83553b6`). Max 3 rounds reached; keeping Round 1 (`8/9` valid tags, `8/9` turns correct).
