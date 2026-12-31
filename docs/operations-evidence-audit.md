# AAA operational evidence audit (private operator use)
This procedure does not activate, claim, retry, backfill, reschedule, deploy or publish any operation. It is an offline companion to the existing hourly monitor, not another scheduled job. The generated reports must stay in the operator's private evidence directory and must not enter the Pages artifact or a public commit.

## Monitor reconciliation
`scripts/ops_readiness.py` opens the existing execution journal in SQLite read-only mode with query-only enabled, verifies the journal's integrity, selects only AAA hourly and local-integrity execution metadata (never claim tokens or other modules), and uses one coherent read transaction. Use an explicit bounded Madrid start slot and current actual timestamp. Slots become due after hh:01 plus ten minutes of observation grace. Iteration is UTC-based so spring/fall DST transitions are not silently lost. Repeated local-hour filenames are marked ambiguous rather than certified.

A claim and a report are separate facts: present/complete, missing, expired-needs-reconcile, blocked, failed, malformed, or report verified/mismatch/legacy. Missing claims are grouped into observed windows without attributing the cause or creating backfills. Legacy reports without embedded ledger receipts are linked conservatively by exact key/observed time, and early integrity reports by their nested timestamp. These remain different from modern exact ledger-bound evidence. The latest pair is only marked verified if both complete claims have modern slot-bound report evidence and the hourly monitor binds their SHA-256 hashes.

Optional Bridge checking takes an optimistic read-only manifest snapshot and validates only operational report references in 04_EXECUTION_RESULTS and 05_AGENT_STATUS. It checks both index hashes/counts, relevant unique file hashes/sizes, and manifest stability. It does not open the Bridge lock, read protocol bodies or write any index. Concurrent mismatch is not proof of corruption; preserve evidence and rerun during the next existing authorized slot.

## Private local 17-engine audit
Use an isolated `git archive` of the exact authorized release commit and a separately verified downloaded public artifact. The source verifier compares every blob against the local Git commit; only the explicitly reviewed diagnostic files and this documentation may differ. The tool does not fetch or authenticate Git. It runs a bounded list of existing offline commands sequentially, including local HTTP artifact checking on loopback. It records real duration, exit code and SHA-256 of outputs. Generated outputs live under a new private proof directory; source and artifact hashes are checked after the audit.

Example (paths are placeholders and must refer to the current verified release; both output paths must be new):

```sh
python3 -B scripts/ops_readiness.py \
  --source "$ISOLATED_SOURCE" --base-git "$LOCAL_GIT_REPOSITORY" \
  --artifact "$VERIFIED_PUBLIC_DOWNLOAD" --sha "$RELEASE_SHA" \
  --ledger "$PRIVATE_JOURNAL" --reports "$PRIVATE_REPORTS" --bridge "$PRIVATE_BRIDGE" \
  --since 'YYYY-MM-DDTHH:00:00+01:00' --as-of "$ACTUAL_MADRID_ISO" \
  --finance "$LATEST_AUTHORIZED_FINANCE_RECEIPT" \
  --output "$NEW_PRIVATE_REPORT" --proof-dir "$NEW_PRIVATE_PROOF_DIR"
```

For a lightweight reconnection audit, import only the pure `read_ledger`, `audit_slots` and `bridge_evidence` functions in the existing authorized monitor. Do not start a parallel automation; no claim or repair is performed by these read-only functions.

The 17 rows use the canonical P3-01…P3-17 identifiers. Financial proof remains partial unless every provider and historical balance is certified. Integrity tests prove structural consistency, not factual source accuracy. Worldwide/city/artist/venue/promoter/label/ticket/history/radar/source metrics distinguish inventory, reviewed records and actual source work. Promoter and label are separate rows; the combined queue does not prove a separate label worker. HYPE is editorial unless documented measured evidence exists; IMPACT review records are not celebration or measured scores. Interlink keeps explicit/nominal/candidate identities separate. Local durations are not ETA or continuous remote uptime.

`test-command-center-policy.sql` is a psql-only fixture for a new Unix-socket database named `aaa_policy_fixture`, with synthetic auth helpers and fictitious owner/nonowner identities. It refuses other databases and TCP listeners. It includes the real policy source via relative include, rejects missing/anonymous JWT claims, detects null owner RPC, tests client privileges and verifies rollback. Never execute against hosted Supabase. Native local checks do not replace a real authorized nonowner account or physical-device/end-to-end provider validation.

No production data, authorization tokens, credentials or private snapshots are written or exported by this audit.

P3-08 Promoter Intelligence has a distinct offline `promoter_research_queue.py` contract. Exact event promoter strings are kept separate from organizers, venues, hosts, labels and other roles. Directory name matches are not identity proof. Event-level legacy notes remain candidates; only a structurally valid, exact event+promoter+role claim whose URL is among cited event sources is evidence-ready. This is review readiness, never verified source content. The audit executes the queue and its isolated tests; either failure retains inventory-only status. No catalog or production queue is changed.

P3-05 City and P3-07 Venue Intelligence execute an independent `city_venue_readiness.py` contract and tests over exact deployed catalog/territory/DICE inputs, with their hashes checked before and after the matrix. Madrid is an explicit catalog market scope, not municipal identity. Worldwide keys use literal country, city and region fields only; missing territory entries, unlisted city names and unknown region remain distinct. Coordinate classifications distinguish unknown, invalid/conflicting, numeric unbound, source receipt without coordinate pair binding, and exact stored source-bound coordinate pairs. No source content, geocoding or entrance is revalidated. Address evidence distinguishes exact observed text from a source note and unresolved conflict. DICE OCR rows and candidate links are separately reconciled as noncanonical; no city, venue, coordinates or active status inferred from OCR. Both runtime and tests must succeed, and the DICE metadata checks must reconcile, before independent readiness is reported.

P3-10 Ticket Intelligence executes `ticket_readiness.py` and its guard tests as two independent commands, reconciling all exact scoped event identities against the byte-bound public inputs (`agenda.json`, `catalog/world-events.json`). It requires successful runtime and tests, internally consistent metrics, and at least one dated source-bound advertised record before reporting independent execution; unknown inventory, commercial rights, checkout total and sales remain null. No provider fetch, transaction, current-stock or global coverage asserted. See `ticket-evidence-readiness.md`.

P3-04 Worldwide Intelligence adds two independent commands for the rolling three-calendar-month worldwide inventory and offline source eligibility model, with exact event identity and byte-bound public inputs, model runtime and guards, separate queue snapshots and no-data markets, and no global coverage, current availability or source rights claim. See `worldwide-inventory-readiness.md`. P5-01 external ingestion remains separate; no scheduler or network operation.

P3-13 Historical Intelligence runs two additional commands for independent stored-claim chronology classification and guards, with exact scoped event IDs, report input SHA-256 binding and exact historical gap ID parity against the separately recomputed audit (not stale published counts). Dated and undated documentary claims remain distinct; no rights, factual occurrence, source validation, attendance or IMPACT certification. As-of date and recomputed audit must agree or the model fails closed. See `HISTORICAL-READINESS.md`.

P3-06 now executes two independent commands for exact partial event credit evidence readiness, binding report input SHA-256, explicit event scopes/IDs and unknown-credit gap ID equality against the independently recomputed audit. Existing recorded names and explicit IDs are not inferred identity; held/restricted/nominal claims remain separate. Only a passing model, passing guards, exact gap parity and a meaningful structural evidence record qualify independent execution; source rights, performances, measured scores and complete lineups remain unknown. See `ARTIST-CREDIT-READINESS.md`.
