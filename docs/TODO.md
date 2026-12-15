# TODO — December 16, 2026

**Add a Render Blueprint for the governed demo.** Point the Docker web service
at `/ready` and a host-managed PostgreSQL runtime connection with startup
initialization disabled. Document how to prepare and seed the pgvector database
with the schema owner before starting the restricted web service. Validate the
Blueprint and verify that its runtime settings start the seeded, cited demo
using synthetic data and the offline provider.
