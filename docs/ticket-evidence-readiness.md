# Ticket Intelligence evidence readiness

`python3 -B scripts/ticket_readiness.py --madrid agenda.json --world catalog/world-events.json --as-of YYYY-MM-DD --output /private/new-ticket-receipt.json`

This offline model independently reconciles canonical event records, advertised amount/currency/channel/source, date and history. It preserves older tariffs, unknown currencies, explicit conflicts and undated records. Exact price-source/date correlation is distinguished from a separately dated advertisement; an event-level check is not a tariff-specific receipt. Historical/expired/cancelled or postponed listings cannot be inferred as current offers. Named-channel availability is not event inventory: sold-out or guest-list text fails closed unless structured and exact-source bound; even structured reports never certify current inventory. Zero price never proves free entry. Fees are checked only when both explicit components exist; no conversion, direct checkout, purchase, sale, scraping, provider authorization or revenue inferred. Unknown data remains null. Stored records are not fresh source review or global coverage.

`python3 -B scripts/test-ticket-readiness.py` verifies negative and positive contracts. The output is private and not a public catalog, and the script never edits input files.
