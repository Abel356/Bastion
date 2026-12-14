# TODO — December 15, 2026

**Add a database readiness check for hosted Bastion.** Add `/ready` and use it
for the Compose app health check. Verify that it returns 200 with the seeded
PostgreSQL database, returns 503 when the database is unavailable or unseeded,
and makes zero Cohere calls. Preserve `/health` for process liveness.
