# TODO — December 3, 2026

**Enforce direct-read authorization in SQL.** Use the same active-status,
department, and clearance predicates as retrieval to select a document by ID.
Verify on SQLite and PostgreSQL that missing, revoked, and unauthorized rows
return the same unavailable response and that authorized reads preserve source
evidence and quarantine decisions.
