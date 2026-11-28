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
