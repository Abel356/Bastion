# TODO — December 6, 2026

**Enforce unique audit sequence numbers per run.** Add a database constraint for
`(run_id, sequence)` on SQLite and PostgreSQL. Verify that startup preserves
existing history, rejects legacy duplicates with a clear diagnostic, and keeps
normal audit appends and action reviews working.
