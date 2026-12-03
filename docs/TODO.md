# TODO — December 4, 2026

**Enforce append-only audit events in PostgreSQL.** Reject direct updates and
deletes on `run_events`. Verify that startup installs the guards for fresh and
existing databases, preserves existing events, and still allows ordered event
appends and approval decisions to commit with their audit evidence.
