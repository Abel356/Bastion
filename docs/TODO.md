# TODO — December 18, 2026

**Deploy the offline demo to Render staging.** Use an authorized Render
workspace and a dedicated pgvector database. Seed the synthetic corpus as the
database owner, then apply the Blueprint with the restricted runtime URL.
Run `python scripts/check_compose_demo.py --staging-url <HTTPS origin>` from
the deployed revision and record the public URL and passing smoke evidence.
