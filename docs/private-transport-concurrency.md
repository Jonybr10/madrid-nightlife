# AAA private transport concurrency (P6-08)

## What is enforced

On a secure browser context that implements Web Locks and shared writable
localStorage, cooperating instances of the private transport share **four**
exclusive native lock slots per backend origin and frontend origin/storage
partition. Acquiring a slot is try-only: a fifth outstanding request is refused
rather than queued for later execution. Admission and the numeric cooldown
updates use a separate short metadata lock; no response body or credential is
persisted. The previous sessionStorage cooldown is still read when present.

The caller's timeout or cancellation aborts the fetch and returns promptly,
but the slot remains held until the real fetch promise settles. This avoids
admitting a fifth request when a cancelled or timed-out fetch ignores abort.
A 429 preserves at least a one-hour cooldown and the longest known Retry-After
across cooperating tabs; 5xx and network failures preserve the one-minute
cooldown. No automatic replay. Requests use the existing authorised-origin,
no-cache and redirect-error rules.

If the shared coordinator or storage is unavailable or fails its write check,
the transport refuses private requests: there is no per-tab uncoordinated
fallback. Public catalogue access remains independent. This can prevent private
access on unsupported browsers/embedded contexts; it must not be interpreted
as a backend outage or bypassed.

## What is not certified

Web Locks are scoped by browser origin/profile/storage partition, not distributed
across devices, browsers, private profiles, or unrelated frontend origins. This
is a bound on cooperating transport fetch promises, not on server processing,
response streaming after headers, malicious callers, or work the server may
continue after a tab closes/aborts. RLS, authentication and service-side quotas
remain unchanged. Backend-wide rate/concurrency verification and an actual
owner session/device check require separate authorised, non-load-testing
evidence. The test double is not a native browser proof on its own.

## Local reproduction and validation

- `node --test scripts/test-hybrid.cjs scripts/test-private-transport-p6.cjs scripts/test-private-transport-cross-context.cjs`
  exercises synthetic requests, shared coordination, max cooldown and negative
  paths in deterministic independent contexts.
- `node scripts/test-private-transport-browser.cjs` (PERSONAL Mac Chrome,
  Node with WebSocket) exercises two real same-origin standalone tabs with native
  Web Locks, four accepted/four refused mock mutations and shared Retry-After.
  Loopback-only fixture, no real backend calls.
- `python3 -B scripts/test-vendor-sdk-browser.py` checks the existing pinned SDK
  SRI proof, tampered-SRI rejection and disabled identity shell, using real-time
  polling rather than a virtual-time DOM snapshot.
- The existing Pages gate runs the new deterministic suite in addition to the
  previous transport and hybrid suites. No new trigger, service or dependency.
