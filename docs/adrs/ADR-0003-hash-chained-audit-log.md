# ADR-0003: Hash-chained audit log with monotonic sequence numbers

- **Status:** Accepted
- **Date:** 2026-08-31

## Context

Audit trail requirements: any silent edit to history must be detectable, without
introducing external infrastructure (no blockchain service, no extra DB engine). The
obvious design — `hash_n = sha256(hash_{n-1} || entry_n)` — hides two traps we hit
during implementation:

1. **Ordering.** Entry IDs are UUIDs (unordered) and `created_at` can tie within a
   second; "previous entry" is not well-defined from timestamps alone.
2. **Timestamp instability.** SQLite round-trips tz-aware datetimes as naive values,
   so including `created_at` in the hash payload produced hashes that did not verify
   after a read-back.

## Decision

1. Add an explicit monotonic `seq` integer column; the chain tail is
   `ORDER BY seq DESC` and verification walks `ORDER BY seq`.
2. Exclude `created_at` from the hash payload entirely; hash covers
   `prev_hash, seq, actor, action, resource_type, resource_id, status, request_id, metadata_json`.
   Timestamps remain on the row for display, but integrity is defined over content fields only.
3. `record_event` flushes the row first (so column defaults materialize), computes the
   hash, then flushes again; call sites own the commit.
4. `GET /api/v1/audit/verify` recomputes the whole chain and reports the first broken IDs.

## Consequences

- Tamper with any field of any historical row → every subsequent hash mismatches →
  verify reports it (covered by a unit test that performs a real tamper).
- Ordering is stable across databases and restore-from-backup scenarios.
- Dropping timestamps from the payload slightly weakens the chain (an attacker who
  could rewrite a timestamp wouldn't break it) — accepted, because timestamps are
  display metadata and the DB write path is the protected surface.
- SQLite/PostgreSQL portability is preserved; no engine-specific crypto features used.
