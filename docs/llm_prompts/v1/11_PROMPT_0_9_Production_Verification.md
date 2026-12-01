# Prompt 0.9 — Production Verification V4

**Status:** `ACTIVE_CANONICAL`  
**Version:** `PROMPT_0_9_V4_20260829`

After merge verify new main/merge commit, canonical count/operations, lean consistency, GitHub Actions/deployment, production endpoint data, introduced/updated IDs, card rendering, live Related target existence, no provisional relation IDs, Related navigation when available, and HTML/interactive/mobile surfaces separately when testable.

Allowed overall status: `PASS`, `PASS_WITH_LIMITATIONS`, `FAIL`. Record data/deployment/HTML/interactive/mobile verification separately. Never mark untested mandatory surfaces true. `production_verified = true` only when the active contract's mandatory surfaces are actually verified.

## Exact production verification (all Revolution runs)

- Freeze the approved 0.8 operations digest, baseline commit, candidate canonical/lean hashes, merge commit and actual main commit. Verify the committed operations against the locked baseline with the existing card-run validators; reconcile inserted and updated IDs, all changed fields, untouched cards and Related edges. The operation-specific update approval must already be valid; 0.9 does not create it.
- Verify the actual deployment ID, deployment source commit, deployment state and production URL. Capture the real public cards.json HTTP response body into a separate evidence file, recording request URL, status, retrieval time, headers and response hash. Do not use a local copy of the repository projection as the observation.
- At the verified commit, execute `CARDS_FULL_PATH=... CARDS_PUBLIC_PATH=... node scripts/lean_cards.mjs --check --observed-file ...` using the exact committed files and captured response body. Preserve command, exit status, stdout and the three hashes. PASS_DATA_BYTES_ONLY means exact captured bytes match the canonical projection; it does not establish HTTP provenance, deployment identity or rendering. Those require their own evidence.
- Check each approved insert AND update in the published data, including expected visible values and relation endpoints; unchanged card count is not evidence of update success. Verify desktop/mobile rendering, actual Related navigation and absence of provisional IDs where required by the active contract.
- Report planned, merged, deployed, observed and UI-verified states separately. Record missing surfaces and their reasons. A draft governance PR, historical replay, local fixture or skipped deployment must never produce a new live-production PASS. On mismatch or incomplete mandatory evidence, retain the exact failed artifact and route to 1.0.
