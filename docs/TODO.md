# TODO — December 19, 2026

**Restore the public Render demo.** In the authorized Render workspace, inspect
the deploy events for `bastion-snsz.onrender.com` and resolve the failure that
left Render returning `502` with `x-render-routing: no-deploy`. Use the seeded
pgvector database and restricted runtime connection. From the deployed revision,
run `python scripts/check_compose_demo.py --staging-url https://bastion-snsz.onrender.com`
and record the deployed commit and passing smoke in `docs/PROGRESS.md`.
