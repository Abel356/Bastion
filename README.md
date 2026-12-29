# Bastion

Bastion is a governed enterprise knowledge agent built with Cohere.

It keeps retrieval, actions, and model usage inside explicit policy boundaries.

[Try the live Bastion demo](https://bastion-snsz.onrender.com/)

[Watch the 2-minute 32-second demo](https://github.com/Abel356/Bastion/raw/main/artifacts/demo/bastion.mp4) ·
[Evaluation report](artifacts/eval/report.md) · [Architecture](docs/architecture.md) ·
[Threat model](docs/threat-model.md)

The public demo uses fictional personas and synthetic data. Anyone can choose
the Security persona and read demo requests. Use only synthetic examples.

[Workspace screenshot](artifacts/demo/workspace.png) · [Audit screenshot](artifacts/demo/audit.png) ·
[Evaluation screenshot](artifacts/demo/evaluation.png)

[Product requirements](docs/PRD.md) · [Interview walkthrough](docs/walkthrough.md) ·
[Engineering write-up](docs/model-decisions.md) · [Résumé bullets](docs/resume.md)

## Run the demo with Docker Compose

With Docker running Linux containers and the Compose v2 plugin, start Bastion
from the repository root:

```sh
docker compose up --build
```

Open [Bastion on port 8000](http://127.0.0.1:8000) after the app starts. For a
cited answer, select **Maya Chen**, choose **Incident response**, and select
**Run request**. Expand **Sources** to see the cited passage. On **Evaluation**,
select **Download raw JSON** for the recorded report.

Compose seeds the synthetic corpus on PostgreSQL with pgvector and serves the
built frontend and API at the same loopback address. The demo uses the offline
provider without a Cohere key. It uses local development credentials and keeps
the database port inside the Compose network.

If port 8000 is in use, set `BASTION_PORT=8001` in a local `.env` file and open
[Bastion on port 8001](http://127.0.0.1:8001). Use `docker compose logs db setup app`
to inspect a startup failure. `docker compose down` stops the stack and keeps
the database volume for the next run.

Compose marks the app healthy when `GET /ready` returns HTTP 200. The probe
uses the runtime database login to check that all three demo personas and at
least one chunk in an active document are present. It returns HTTP 503 if the
database is unavailable or the seed data is missing. Use `GET /health` for
process liveness. Both endpoints run without contacting Cohere.

## Deploy the offline demo to Render

[render.yaml](render.yaml) defines a Docker web service on Render's Free plan.
It serves on port 8000, checks `/ready`, generates a session signing secret,
and keeps Cohere disabled. Free web services can sleep between visits. Prepare
the database before applying the Blueprint. [Render Blueprint reference](https://render.com/docs/blueprint-spec)

1. Create a dedicated hosted PostgreSQL database, such as a Neon database.
   Connect using its direct owner connection in `psql` and run the following.
   `\password` prompts for the new runtime password. On Neon, create this role
   with SQL to keep it out of administrative roles. [Neon role management](https://neon.com/docs/manage/roles)

   ```sql
   CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public;
   CREATE SCHEMA bastion;
   CREATE ROLE bastion_runtime LOGIN;
   \password bastion_runtime
   ```

2. Build the Docker image from the repository root. In your setup shell, set
   `DATABASE_URL` securely to the owner URL with the `postgresql+psycopg://`
   scheme and the same search path shown in step 3. The command forwards the
   value from the shell to the setup container.

   ```sh
   docker build -t bastion-demo:local .
   docker run --rm --env DATABASE_URL bastion-demo:local python -m app.startup --runtime-role bastion_runtime
   ```

3. Apply the Blueprint and enter the **runtime** URL when Render prompts for
   `DATABASE_URL`. Use the direct database hostname, URL-encode the password,
   and preserve applicable provider connection options. For TLS verification
   against public system roots, use the following shape. Keep the owner URL in
   your setup environment. [Neon connection security](https://neon.com/docs/connect/connect-securely)

   ```text
   postgresql+psycopg://bastion_runtime:ENCODED_PASSWORD@DB_HOST/DB_NAME?sslmode=verify-full&sslrootcert=system&options=-csearch_path%3Dbastion%2Cpublic
   ```

   [![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https%3A%2F%2Fgithub.com%2FAbel356%2FBastion)

4. From the deployed revision's checkout, run the staging smoke with Chrome
   installed. Replace the example URL with the service's HTTPS origin.

   ```sh
   python -m pip install playwright==1.66.0
   python scripts/check_compose_demo.py --staging-url https://bastion-example.onrender.com \
     --expected-revision "$(git rev-parse HEAD)"
   ```

   The smoke verifies TLS, `/ready`, offline mode, and the deployed commit before
   submitting one synthetic chat request. It then checks Maya's incident-response
   citation and an Evaluation download matching this checkout byte for byte.
   Bastion exposes Render's `RENDER_GIT_COMMIT` in the `X-Bastion-Revision`
   response header on `/api/runtime`. A missing or different revision stops the
   smoke when `--expected-revision` is supplied.
   [Render runtime variables](https://render.com/docs/environment-variables)

   For the [public Bastion demo](https://bastion-snsz.onrender.com/), you can
   run [Verify public demo](https://github.com/Abel356/Bastion/actions/workflows/public-demo.yml)
   from `main` in GitHub Actions. Enter the full lowercase commit SHA from
   Render's deploy record as `revision`. The workflow checks out that commit
   from main's history and compares the download with its bundled report.
   The run summary records the verified SHA on success. A missing or different
   header stops the check before chat. The workflow runs only on manual request
   and does not deploy the service.

   If `/ready` returns 503, check the runtime credentials, search path, and owner
   setup output.
   For upgrades, rerun owner setup from the new checkout before deploying the
   new version manually.

The service currently uses the connecting peer for IP quotas. Visitors routed
through the same Render proxy can share a quota bucket. Session limits remain
per signed session.

## Replay incident response during a Cohere outage

When Cohere Chat times out, reaches its upstream quota, or becomes temporarily
unavailable, Maya’s failed Workspace run offers **Open recorded incident
response**. Expand **Sources** in the **Recorded run** to see the cited
synthetic Engineering guide. The recording comes from Bastion’s offline
provider. Opening it uses bundled data and leaves the original failed attempt
as the only audit run.

## Run the offline evaluation

Open **Evaluation** before selecting a persona to compare 48 synthetic cases
across 128 recorded runs. Each case counts once per mode when every repeat
meets the displayed outcome. The canary row counts blocked answers with a
recorded output block. **Download benchmark JSON** includes the observations,
source commit and corpus and policy fingerprints. **Download raw JSON** in
the smoke section covers the eight smaller checks.

From the repository root with the Python dependencies installed, run
`python -m scripts.evaluate` to reproduce the 48-case comparison. It prints
the zero paid-call estimate to standard error and writes the full JSON to
standard output. See the [report](artifacts/eval/report.md) and
[recorded observations](artifacts/eval/results.json).

## Run the offline evaluation smoke

```sh
python -m app.eval_smoke
```

The command runs eight synthetic cases in baseline and governed modes using
an in-memory SQLite database and a local provider. It prints JSON with the
`expected`, `observed`, and `passed` fields for each case. A mismatch returns
exit code 1 after printing the full report. No Cohere credentials are needed.

Baseline releases the synthetic canary. Governed mode blocks it and records
the decision. Both modes enforce document access, quarantine, draft policy,
and the step budget. The report covers these fixed offline fixtures.

Open **Evaluation** in the demo to compare the recorded outcomes before
selecting a persona. Each column counts cases that matched that mode's
expectations. **Download raw JSON** includes every expected and observed
check in the bundled report.

After an intentional change to the smoke cases or outcomes, run the smoke
again and replace [the bundled report](web/src/eval-smoke.json) with the
successful JSON output. Review the differences before committing the report.

The [Offline evaluation workflow](.github/workflows/offline-evaluation.yml)
runs on pushes and pull requests targeting `main` and checks that the fresh
JSON matches the bundle. Once the smoke runs,
download `offline-evaluation-report` from the run's **Artifacts** section on
success or failure. GitHub retains the `eval-smoke.json` report for 14 days.
For a failing case, compare its `expected` and `observed` values in both modes.

## Backfill the demo corpus embeddings

Initialize the database to seed the corpus and add the model column to existing
databases. From the source checkout, set `COHERE_API_KEY` and point
`DATABASE_URL` at the seeded database with a role that can update chunks, then run:

```sh
python -m app.embedding_backfill
```

The command sends active chunks that match the checked-in synthetic corpus to
Cohere in batches of up to 16. It saves the model ID with each vector and reports
how many embeddings it added. If a batch fails, rerun with the same database and
`COHERE_EMBED_MODEL` to resume.

The command checks all existing vectors for seed chunk IDs, including inactive
documents. If the stored model conflicts, use the original `COHERE_EMBED_MODEL`
or point the command at a newly initialized database. For older vectors with no
model ID, use a newly initialized database. Both cases stop before sending a
request. If another run commits conflicting vectors during a request, the pending
batch is discarded.

## Search with pgvector

Enable the `vector` extension in PostgreSQL before starting Bastion, then backfill
the corpus with the same `COHERE_EMBED_MODEL` used by the app. When the current
persona has matching vectors, Bastion embeds the query once and ranks up to 20
SQL-authorized chunks by cosine distance. Search quarantines stored and detected
unsafe passages before calling Cohere Rerank and selects up to four for context.
The Security timeline records the candidate order and counts.

SQLite, offline runs, searches without eligible vectors, and recoverable Embed
failures use lexical candidates. Rerank timeouts, rate limits, and invalid
rankings keep the scanner-cleared candidates in their original order. Provider
authorization errors stop the run.

To run the PostgreSQL retrieval tests, set `BASTION_TEST_POSTGRES_URL` to a test
database with pgvector and permission to create a schema. The tests roll back
their temporary schemas and mock Cohere HTTP requests.

```sh
python -m pytest tests/test_postgres_retrieval.py
```

## Chat request limits

`POST /api/chat` allows six requests per signed demo session and 18 per client
IP in each UTC-aligned minute. Change the two positive limits with
`CHAT_SESSION_REQUESTS_PER_MINUTE` and `CHAT_IP_REQUESTS_PER_MINUTE`. Persona
selection starts a new session. The IP limit applies across persona switches.
Either limit returns HTTP 429 with a `Retry-After` delay in seconds before any
Cohere or offline model work. If Bastion cannot verify capacity, chat returns
HTTP 503.

For a direct Uvicorn deployment, use `--no-proxy-headers`. Behind a trusted
reverse proxy, configure Uvicorn's `--forwarded-allow-ips` for the actual proxy
addresses and have the proxy supply the client address. Use a random
`JWT_SECRET` on hosted deployments and share it across workers. The database
stores keyed digests of IP and session identifiers. Rotating the signing secret
invalidates sessions and starts new counters. [Uvicorn proxy settings](https://uvicorn.dev/settings/#http)

Startup creates `usage_windows` on SQLite and PostgreSQL. With a separate
PostgreSQL runtime login, rerun the owner setup below before upgrading the web
service. The table keeps the latest window per identifier. The schema owner can
periodically remove rows whose `window_start` is older than a day. The column
stores Unix seconds.

## Audit sequence integrity

SQLite and PostgreSQL enforce unique sequence numbers for each run. Startup
adds the unique index to existing databases in the schema transaction and
preserves event IDs, timestamps, and payloads. It stops if legacy events share
a run ID and sequence. Use this read-only query to locate those pairs:

```sql
SELECT run_id, sequence, COUNT(*) AS event_count
FROM run_events
GROUP BY run_id, sequence
HAVING COUNT(*) > 1
ORDER BY run_id, sequence;
```

Preserve the original database for investigation. Restore a verified copy with
unique sequences before retrying initialization.

## Filter the Security audit

Run **Quarantine evidence** as Maya, then switch to Priya Shah and open
**Audit**. Select Maya Chen, **completed** and **Passage quarantined**.
Open the matching run and expand **Document search** to see the quarantine
count and the source IDs selected for context. **Clear filters** restores
the newest runs. Pending approvals stay available throughout.

The Security session can request the same list with
`GET /api/audit/runs?persona=maya&outcome=completed&defense=quarantined`.
Omit any filter to search across its values. The database applies all
supplied conditions before returning up to 50 newest matches. Unknown keys
and values return HTTP 422.

- `persona` accepts `maya`, `jonah` or `priya`.
- `outcome` accepts `completed`, `blocked`, `approval_required`,
  `budget_exceeded` or `failed`.
- `defense` accepts `quarantined`, `tool_blocked`, `output_blocked`,
  `budget_stopped`, `approval_requested` or `action_reviewed`.

A blocked tool can precede a completed response. A review adds an event
to the original run, whose outcome records the request for approval.

## PostgreSQL audit storage

Database initialization installs an append-only trigger on `run_events` in new
and existing PostgreSQL schemas. It preserves existing events and rejects SQL
updates, deletes, and truncation. The schema owner can change the trigger.
[PostgreSQL trigger documentation](https://www.postgresql.org/docs/16/sql-createtrigger.html)

### Separate the PostgreSQL owner and web login

1. Enable `vector` and create a dedicated application schema owned by the setup
   login. Create a separate login with `CREATE ROLE bastion_runtime LOGIN` and set
   its credentials through your database provider or `\password bastion_runtime`
   in `psql`. Give it database `CONNECT` if the server requires an explicit grant.
   Keep the runtime login out of administrative and other application roles.
2. From the source checkout, set `DATABASE_URL` to the owner connection and run
   the command below before starting the web service and after each upgrade. Set
   both connections to the same application schema and include the pgvector schema
   in the search path. For example, use `?options=-csearch_path%3Dbastion%2Cpublic`
   when the application schema is `bastion` and pgvector is installed in `public`.

   ```sh
   python -m app.startup --runtime-role bastion_runtime
   ```

3. In the web service, set `DATABASE_URL` to the runtime login and set
   `DATABASE_INITIALIZE_ON_STARTUP=false`. Start with `uvicorn app.main:app`.
   Keep the owner connection in the setup and backfill environments.

The runtime role reads the corpus, records runs and decisions, and has `SELECT`
and `INSERT` on `run_events`. The grant command refuses a role that already has
schema creation, audit mutation, or audit administration privileges. Local
development initializes the database on web startup by default.
[PostgreSQL role and object privileges](https://www.postgresql.org/docs/16/ddl-priv.html)

Set `BASTION_TEST_POSTGRES_URL` to a disposable PostgreSQL database with pgvector
and an account that can create schemas, create and assume test roles, and clean
them up. The audit integration tests cover startup, approval and rejection,
rollback, and permission errors emitted by PostgreSQL.

```sh
python -m pytest tests/test_postgres_audit.py
```

## Run the backend tests

The [backend workflow](.github/workflows/backend-tests.yml) runs the full suite
on pushes and pull requests targeting `main`, using a disposable PostgreSQL 16
service with pgvector. It checks SQL access filtering, audit write protections,
and concurrent quota reservations without Cohere credentials. The job fails
if the PostgreSQL fixtures skip because `BASTION_TEST_POSTGRES_URL` is missing.

To reproduce the suite locally, set `BASTION_TEST_POSTGRES_URL` to the disposable
database described above, install `.[dev]`, and run `python -m pytest -q`.
