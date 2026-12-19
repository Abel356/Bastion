# TODO — December 20, 2026

**Verify the exact commit serving the public demo.** In the authorized Render
workspace, deploy a passing `main` revision containing `X-Bastion-Revision` to
the existing service. Keep the seeded pgvector database and restricted runtime
connection in place. From that revision's checkout, run the command below and
record the verified SHA and result in `docs/PROGRESS.md`.

```sh
python scripts/check_compose_demo.py --staging-url https://bastion-snsz.onrender.com \
  --expected-revision "$(git rev-parse HEAD)"
```
