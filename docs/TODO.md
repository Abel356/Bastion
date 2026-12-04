# TODO — December 5, 2026

**Separate PostgreSQL startup and runtime privileges.** Provision a runtime role
with `SELECT` and `INSERT` on `run_events`, and use the schema owner to install
the audit guard. Verify that the runtime role can append events, read timelines,
and commit reviewed actions, while PostgreSQL denies audit mutations and trigger
changes at the permission boundary.
