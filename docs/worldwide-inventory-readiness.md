# Worldwide inventory and horizon readiness

`python3 -B scripts/worldwide_readiness.py --madrid agenda.json --world catalog/world-events.json --as-of YYYY-MM-DD --output /private/new-worldwide-receipt.json`

Independent local model for the rolling three calendar-month horizon, exact date-range and canonical country/city/event keys, stored source URLs/granularity, coverage queue snapshots and independently evaluated source-access gate. Calendar-month end is clamped, inclusive; overlapping dated listings are identified, not validated as ongoing actual events. Past is retained. Cancelled, postponed and unknown status never count as announced horizon inventory. Madrid remains market scope. Coverage queue candidate geography is not verified municipality and no records/zero listings does not establish no events. Countries/cities absent from the queue are explicitly visible without adding real records. Distinct from city/venue evidence, no location verification or OCR promotion. Source gate evaluates offline, rights and robots unverified remains blocked; no fetch/ingest, no source freshness, global completeness, occurrence or availability certification.

Run `python3 -B scripts/test-worldwide-readiness.py` for guards. The output is private and source inputs stay unchanged.
