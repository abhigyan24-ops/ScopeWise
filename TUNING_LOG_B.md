# Tuning log (engine)

## Round 1 (after first dev run, 29 Nov)
Dev result before: B0 19/26 and ALL 19/26 conversations correct.
- Meals and hotel tables rewritten as one sentence per grade group and tier. Why: ALL gave amounts from the wrong row or column in d03, d04, d09, d11.
- SYSTEM prompt: narrower CLARIFY rule, "not allowed" is an ANSWER, HANDOFF asks nothing, new examples. Why: unneeded questions (d04, d06, d12, d14, d24) and refusals on d25.
- Test d05 corrected: the policy requires 8 work-from-home days, which the question did not state.
Same data and prompt for B0 and ALL. No change to grounded(), B0 settings or held-out rows.
