# Label Intelligence & historical duplicate review

Both independent engines read only the Madrid and worldwide public JSON catalogs. They produce deterministic nested queue data in the existing `catalog/intelligence-gaps.json` artifact, so release route count and existing gap IDs remain stable. Run from repository root:

```sh
python3 -B scripts/label_research_queue.py --madrid agenda.json --world catalog/world-events.json --as-of YYYY-MM-DD --output /tmp/labels.json
python3 -B scripts/historical_duplicate_review.py --madrid agenda.json --world catalog/world-events.json --as-of YYYY-MM-DD --output /tmp/duplicates.json
```

## Source evidence per record label

A label has stable `id`, name, source, explicit `founderArtistIds` and/or `operatorArtistIds`. No artist role is inferred from release credits, name matches, event brand, venues or promoter links. The corresponding artist must have an explicit `labelIds` backlink. Existing verified identity aliases remain explicit IDs; no automatic alias expansion.

`labelEvidence.schemaVersion=1` contains:
- `identity`: source records with labelId, claim=identity, source HTTPS, sourceKind, publisher, checkedAt ISO calendar day, publishedAt ISO day or null, datePrecision exact or undated, nonempty factual note.
- `relationships`: same source fields, claim=relationship, artistId and role (founder or operator) matching the exact explicit role array. Founder does not imply current operation; operator does not imply founder.
- Accepted source kinds: direct_artist, direct_label, direct_partner, authorized_representation, first_person_interview, direct_distributor. Source type is a recorded human research assessment, not automatically verified authenticity. URLs are only structurally checked. Explicit role evidence and backlinks, source chronology, conflicting IDs and duplicate evidence URL claims are checked separately.

Stable queue task IDs identify identity, role, unclassified and orphan backlink tasks. Evidence ready means structurally complete enough for a source-content review, never complete worldwide coverage or certified legal ownership. Legacy source-only rows remain pending; missing dates stay null. Duplicate source records do not increase evidence strength. Known-label pending counts are separate from former combined promoter/label gap IDs, and global coverage remains null.

## Duplicate candidates

The detector compares historical records with same local date, country/city and venue ID; similar meaningful title terms or at least two common nominal artists create a candidate. Explicit manual pairs can include distinct venues/dates. It does not search the full universe of near-date or renamed venues, and it performs no merging.

A `duplicateReviews` row must appear identically on both exact event records, with schemaVersion=1, sorted eventIds, decision distinct_listings_keep_both or source_conflict_keep_both, note, and one observation per event. Each observation requires eventId, distinct HTTPS source URL, checkedAt after event date, recordDate and recordVenueId matching the catalog, optional observed scheduledStart, sourceNote. Same-date/same-venue pairs cannot be asserted distinct merely from title. A reviewed source conflict is still unresolved as event identity; both records retained. Separate listings are not proof that either actually occurred.

A future or missing-date record is outside this historical review. No event ID deletion, automated aliasing, attendance or price/interest aggregation, or celebration inference occurs.
