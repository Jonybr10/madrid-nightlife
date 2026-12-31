# Historical Intelligence — bounded readiness contract (P3-13)

Offline and read-only with respect to the catalogue. Explicit UTC calendar date supplied by caller: `python3 -B scripts/historical_readiness.py --root STAGED_RELEASE --as-of YYYY-MM-DD --output PRIVATE_NEW_REPORT.json`. The destination must be new (exclusive create, mode 0600). Inputs are exact JSON bytes restricted to agenda.json and catalog/world-events.json; report records both SHA-256 digests and one row per scoped event ID. The caller must bind the input digests to the intended release artifact, and provide and record the as-of date. It does not publish an artifact, acquire evidence, schedule jobs or access networks.

| State | Meaning |
|---|---|
| `held_dated_post_event` | Existing held claim with structurally valid public HTTPS source and strictly ordered end < publication <= check <= as-of calendar date. Same-day publication cannot establish ordering. |
| `held_undated_legacy` | Existing held claim with public HTTPS source and end < check <= as-of, no publication date. Separate weaker documentary classification. |
| `cancelled` / `postponed` | Explicit listing status; cancellation evidence separately classified, including listing-only, conflicting held, invalid, undated or dated cancellation claim. Pre-event cancellation evidence is legitimate but never implies a held occurrence. |
| `announced_or_ongoing` | No held claim, end on/after as-of. |
| `stale_listing` | Listing with end before as-of and no separate history claim. |
| `unresolved` | History metadata exists but does not pass chronology/status/source guard. No promotion. |

Dates are recorded calendar dates, not reconstructed times. Explicit end date takes precedence. Invalid dates and duplicate IDs within a scope fail closed. Madrid and worldwide scopes remain separate and no event is merged. Active historical gaps reconcile exactly with the existing catalogue guard: active past = dated post-event claims + undated legacy claims + unresolved/stale active past. The report never asserts source rights, authenticates content, estimates attendance or generates an IMPACT score. `attendanceVerified`, `measuredImpact`, and `sourceRightsVerified` remain null, as do event-level measured values. Existing source references are included solely as review pointers. Rights-restricted acquisitions are not authorized by this classification. No protected content is fetched, reproduced or newly introduced.

Functional readiness (P3-13) requires a passing bounded run and exact production input/outputs parity; completeness of historical coverage remains separate (P2-10), as are actual IMPACT/D+ review and continuous operations. No production parity or automated schedule is claimed by this local script.
