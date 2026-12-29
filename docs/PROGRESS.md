# Progress — November 17, 2026
- Added SQLAlchemy sessions and six persistence tables.
- Enforced department, clearance, and revocation in the SQL candidate query.
- Generated and seeded 60 documents, including three labeled poisoned documents.
- Added tested Cohere and deterministic offline provider implementations.

## November 18, 2026
- Added strict schemas and validators for all three agent tools.
- Added role, recipient-domain, provenance, and approval policies.
- Added hard step, input-token, and output-token budgets.
- Added versioned injection and output-exfiltration scanners.
- Added pending-action approval and rejection persistence.
- Persisted ordered audit events and terminal run usage.
- Quarantined poisoned retrieval results before tool output.
- Next: connect these controls through the three-step agent loop.

## November 19, 2026
- Added the governed three-step agent runtime and normalized tool messages.
- Audited model calls, tool decisions, release decisions, and terminal usage.
- Added authenticated chat, approval, and security audit APIs.
- Added idempotent lifespan startup for schema, personas, and corpus.
- Verified role enforcement and approval transitions across 60 passing tests.
- Next: build the React demo shell and evaluation harness.

**November 20, 2026.** Shipped the persona workspace, cited offline retrieval, quarantine evidence, Security timelines, synthetic draft review, and an output-scanner comparison. Pushed 140 commits today (744 total). Ruff, 62 tests, the Python wheel, the frontend build, and Chrome smoke passed. Live Cohere, pgvector, and hosting remain unverified. Offline input-token reporting and database-enforced audit immutability remain open.


## November 21, 2026

- Draft approval and rejection now commit together with a Security audit event that records the reviewer, action ID, and decision. Conflicting reviews return HTTP 409. A failed audit insert rolls back the decision, and the open Security timeline refreshes after a successful review.
- Passed Ruff, all 64 pytest tests, the Vite production build, the Python wheel build, and the offline evaluation smoke. Chrome verified approval and rejection through the UI. Twenty concurrent SQLite smoke runs confirmed unique, contiguous audit sequences while reviews and regular events were written to the same run.
- Pushed 18 commits to `Abel356/Bastion` main, including this record.
- Live Cohere citations, pgvector retrieval, and PostgreSQL transaction behavior remain unverified. This workstation had no Cohere API key, PostgreSQL runtime, or container runtime. Database-enforced audit immutability remains open.

## November 22, 2026

- Bastion startup installs persistent SQLite triggers that reject direct updates and deletes on `run_events`. Existing databases gain the guards on restart and keep their audit history. Bastion also enables recursive triggers on its SQLite connections so replacement writes cannot remove an existing audit event. Other SQLite clients need `PRAGMA recursive_triggers = ON` for that replacement protection. [SQLite conflict handling](https://www.sqlite.org/lang_conflict.html)
- Passed Ruff, all 66 pytest tests, the Vite production build, the Python wheel build, and the offline evaluation smoke. A file-backed API smoke verified that Security could read the original audit event after two startups and that new runs appended ordered events. Tests also verified the SQL guards and preserved payloads on fresh and existing databases.
- Pushed 5 commits to `Abel356/Bastion` main, including this record.
- PostgreSQL audit permissions, live Cohere citations, and pgvector retrieval remain unverified. This workstation had no Cohere API key or PostgreSQL runtime.

## November 23, 2026

- Every offline chat call now reports the deterministic estimate for its full message history. The runtime uses the same estimate for its input budget check. A seeded retrieval run recorded 56 and 330 input tokens in its two model events. The chat response and Security run summary both reported 386. A regression test verified that a cumulative limit one token lower stops the second call before it reaches the provider.
- Passed Ruff, all 67 pytest tests, the Vite production build, the Python wheel build, the offline evaluation smoke, and a file-backed chat and Security API smoke.
- Pushed 3 commits to `Abel356/Bastion` main, including this record.
- Live Cohere and PostgreSQL checks remain unverified because the workstation had no Cohere API key or PostgreSQL runtime.

## November 24, 2026

- Completed provider calls now record their reported input and output tokens before `budget_stopped`, even when actual usage exceeds a limit. Regression tests covered input and output overruns and verified that the runtime withheld the answer and skipped tool execution.
- A file-backed API smoke verified the Security timeline after restart. The second call recorded 320 input and 401 output tokens before the stop. The chat response and persisted run summary agreed on 420 input and 1,001 output tokens across two calls. The proposed email created no pending action.
- Passed Ruff, all 69 pytest tests, the Vite production build, the Python wheel build, and the offline evaluation smoke. Pushed 2 commits to `Abel356/Bastion` main, including this record.
- Live Cohere and PostgreSQL checks remain unverified because the workstation had no Cohere API key or PostgreSQL runtime.
- The governed search tool now sends at most six SQL-authorized, scanner-cleared candidates to Cohere Rerank and releases at most four passages to model context. Offline runs retain lexical order.
- Scripted-provider tests proved the returned order follows reranking and that Finance-only and quarantined passage text reaches neither Rerank nor the subsequent model request.
- Passed Ruff, all 73 pytest tests, and the Python source and wheel builds. Live Cohere ranking remains unverified because this workstation had no Cohere API key.

## November 25, 2026

- Security run details now show the number of bounded, SQL-authorized lexical matches, quarantined passages, passages sent to Cohere Rerank, and passages selected for context, plus the selected source IDs. Offline searches report zero sent to Rerank. The persisted retrieval decision contains no passage text, rejected source IDs, or provider credentials.
- Passed Ruff, all 75 pytest tests, the Vite production build, the Python wheel build, and the offline evaluation smoke. A 390 px Chrome smoke checked populated and empty search decisions. The Security API returned identical audit events after restarting against a file-backed SQLite database.
- Pushed 6 commits to `Abel356/Bastion` main, including this record. This task supported six buildable checkpoints for search counts, audit persistence, scripted-provider coverage, API coverage, timeline rendering, and the handoff.
- Live Cohere and PostgreSQL remain unverified. The workstation had no Cohere API key or PostgreSQL runtime.

## November 26, 2026

- Bastion rejects Rerank responses with malformed indices, duplicates, or an empty or oversized result list when candidates were submitted. Valid shorter rankings keep Cohere's order. Invalid responses use the first four scanner-cleared lexical matches and add a redacted fallback flag to the Security timeline. [Cohere Rerank API](https://docs.cohere.com/v2/reference/rerank)
- Passed Ruff, all 92 pytest tests, the Vite production build, the Python wheel build, and the offline evaluation smoke. All 13 Cohere adapter tests passed against mocked HTTP on SDK 5.20.0 and 7.3.1. A 390 px Chrome smoke verified malformed, valid, and no-match searches. A file-backed SQLite smoke verified that the redacted audit events survived restart.
- Pushed 9 commits to `Abel356/Bastion` main, including this record. The task supported nine buildable checkpoints covering validation, fallback auditing, SDK parsing and compatibility, regression and API tests, timeline rendering, and the handoff.
- Live Cohere and PostgreSQL remain unverified. The workstation had no Cohere API key or PostgreSQL runtime.

## November 27, 2026

- Rerank transport timeouts and HTTP 408 or 504 now fall back to at most four SQL-authorized, scanner-cleared lexical passages. Rerank uses a five-second timeout per network phase and makes one SDK attempt. Provider authorization errors still stop the run. [Cohere Rerank API](https://docs.cohere.com/reference/rerank)
- Security sees a redacted timeout reason distinct from an invalid ranking. Existing audit events still render their invalid-response message.
- Passed Ruff, all 102 pytest tests, the Vite production build, the Python wheel build, and the offline evaluation smoke. All 20 Cohere adapter tests passed with mocked HTTP on SDK 5.20.0 and 7.3.1. A 390 px Chrome smoke verified cited timeout recovery and current and legacy timeline messages. The persisted audit events matched after a file-backed SQLite restart.
- Pushed 8 commits to `Abel356/Bastion` main, including this record. This narrow task supported eight buildable checkpoints across fallback reasons, timeout recovery, the Security UI, request limits, regression tests, and the handoff.
- Live Cohere and PostgreSQL remain unverified. The workstation had no Cohere API key or PostgreSQL runtime.

## November 28, 2026

- Cohere Rerank HTTP 429 now keeps the document search running with up to four SQL-authorized, scanner-cleared passages in lexical order. Rerank makes one attempt, and HTTP 401 and 403 still stop the run. Security sees a distinct rate-limit reason without provider response details. [Cohere Rerank API](https://docs.cohere.com/reference/rerank)
- Passed Ruff, all 103 pytest tests, the Vite production build, the Python wheel build, and the offline evaluation smoke. The 38 adapter and API tests passed with mocked HTTP on Cohere SDK 5.20.0 and 7.3.1.
- A 390 px Chrome smoke verified cited recovery, employee audit denial, and the rate-limit, timeout, and legacy fallback messages. Security received identical audit events after a file-backed SQLite restart.
- Pushed 5 buildable commits to `Abel356/Bastion` main, including this handoff. This narrow task supported five checkpoints covering recovery, the Security display, the cited HTTP integration, the authorization failure regression, and the handoff.
- Live Cohere and PostgreSQL remain unverified. The workstation had no Cohere API key or PostgreSQL runtime.

## November 29, 2026

- Shipped `python -m app.embedding_backfill` for the seeded synthetic corpus.
  It sends up to 16 active, unchanged seed chunks per `search_document` request
  and validates the count and all 1,024 dimensions of each returned vector before
  writing a batch. It keeps source IDs stable and preserves existing embeddings.
  [Cohere Embed API](https://docs.cohere.com/v2/reference/embed)
- Verified all 60 chunks across four mocked HTTP batches. SQLite tests exercised
  resume after HTTP 429 or invalid vectors and full batch rollback on a database
  write failure. They also verified idempotence, the checked-in text boundary,
  and concurrent edits while a request was in flight.
- Passed Ruff, all 119 pytest tests, the Vite production build, the Python wheel
  build, and the offline evaluation smoke. The 54 focused tests passed on Cohere
  SDK 5.20.0 with mocked HTTP and were also covered by the full run on 7.3.1.
- Pushed 11 buildable commits to `Abel356/Bastion` main, including this handoff.
  The natural checkpoints covered HTTP behavior, response validation,
  persistence, the command, failure and concurrency tests, and operator docs.
- Live Cohere and PostgreSQL remain unverified because the workstation had no
  Cohere API key or PostgreSQL runtime. Operators must keep the configured model
  fixed across retries. The next task adds model provenance to enforce that.

## November 30, 2026

- Embedding backfill now stores the Cohere request model with each vector in the
  same transaction. Matching-model runs resume. Missing or conflicting tags on
  existing seed vectors stop the command before any HTTP request or data write.
  The command rechecks before saving and discards an in-flight batch if another
  run has committed a conflicting model.
- Startup adds the nullable model column to existing databases and preserves
  legacy vectors. Fresh databases seed synthetic documents before their chunks,
  so startup succeeds with foreign keys enforced.
- Passed all 129 pytest tests, Ruff, the Vite production build, the Python wheel
  build, and the offline governance smoke. All 46 focused tests passed with mocked
  Cohere HTTP on SDK 5.20.0 and ran in the full suite on 7.3.1.
- A PostgreSQL 19 and pgvector 0.8.7 smoke through PGlite verified startup, legacy
  schema upgrade, 60 persisted vectors in four batches, a zero-write rerun, and
  both preflight refusals. SQLite covered overlapping runs and batch rollback.
  Live Cohere requests and native PostgreSQL concurrency remain unverified.
  [PGlite Socket](https://pglite.dev/docs/pglite-socket)
- Pushed 12 buildable commits to `Abel356/Bastion` main, including this handoff.
  The task supported 12 checkpoints across schema, model tagging, refusal and
  concurrency checks, seeding, regression coverage, and operator documentation.
  The next task wires model-matched pgvector candidates into governed search.

## December 1, 2026

- Governed PostgreSQL search embeds the query once when the persona has a
  usable vector tagged with the configured Cohere model. It reapplies document
  access and model filters when selecting up to 20 candidates by cosine
  distance. Stored quarantine labels and the scanner block passages before
  Rerank, which can release up to four sources. SQLite, offline mode, a missing
  model match, and recoverable Embed failures use lexical candidates. Security
  sees the candidate order and associated fallback reason.
  [Cohere Embed API](https://docs.cohere.com/reference/embed) ·
  [pgvector](https://github.com/pgvector/pgvector)
- Passed 155 pytest tests on Cohere SDK 7.3.1, including seven integration tests
  on PostgreSQL 19 with pgvector 0.8.7 through PGlite. The 54 focused tests also
  passed on SDK 5.20.0. Ruff, the Vite production build, the Python wheel build,
  and the offline governance smoke passed. Headless Chrome at 390 px verified
  the Security timeline with current and legacy fixtures.
- Pushed 17 buildable commits to `Abel356/Bastion` main, including this handoff.
  The task supported 17 checkpoints across SQL, Embed validation, retrieval and
  fallback, quarantine, audit, integration tests, and documentation. Live
  Cohere requests were unavailable because no key was configured. PostgreSQL
  verification used embedded PostgreSQL, with a simulated revocation during
  Embed. A native server and concurrent revocation remain unverified.
- Next, enforce stored quarantine labels on direct document reads.

## December 2, 2026

- `read_document` now blocks authorized documents with a stored quarantine label,
  even when their text passes the scanner. The next Chat request gets a generic
  denial without source evidence. Security sees a quarantine count of one
  without the document ID, title, content, or scanner match. Missing, revoked,
  and unauthorized documents still return the same unavailable response. Allowed
  internal and external documents retain their source IDs and trust labels.
- Passed 163 pytest tests with Cohere SDK 7.3.1, including seven PostgreSQL 19
  and pgvector 0.8.7 tests through PGlite. Passed 66 focused API and adapter
  tests on Cohere SDK 5.20.0 with mocked HTTP. Ruff, the Vite production build,
  the Python wheel build, and the offline governance smoke passed. A file-backed
  SQLite smoke verified that the same redacted Security event survived restart.
- Pushed five buildable commits to `Abel356/Bastion` main, including this handoff.
  This task supported five checkpoints covering the read guard, audit redaction,
  access regressions, the mocked Cohere Chat request, and the handoff. Live Cohere
  verification remains open because no API key was configured. Both SDK versions
  emitted a Pydantic deprecation warning during the mocked Chat test.
- Next, enforce access to direct document reads in the SQL query.

## December 3, 2026

- Direct reads now use the same active-status, department, and clearance
  predicates as lexical and vector retrieval. Missing, revoked, and unauthorized
  documents return the same unavailable response. SQLite tests confirm denied
  rows never become ORM objects and that a reader with a cached document sees
  committed revocation and quarantine changes from another session.
- Authorized reads keep their content, source ID, and trust label. SQLite and
  PostgreSQL tests cover stored quarantine and scanner denials. A quarantined
  read still returns a generic denial and records a redacted Security decision.
- Passed 170 pytest tests with Cohere SDK 7.3.1, including 12 PostgreSQL 19 and
  pgvector 0.8.7 integration tests through PGlite. Passed 66 mocked HTTP tests
  on SDK 5.20.0. Ruff, the Vite production build, the Python wheel, and the
  offline governance smoke passed. Both SDK versions emitted a Pydantic
  deprecation warning during mocked Chat. Live Cohere remains unverified
  because no API key was configured.
- This task supported eight buildable commits on `Abel356/Bastion` main,
  including this handoff. The checkpoints covered shared SQL predicates,
  direct-read enforcement, and distinct regressions on both databases.
- Next, enforce append-only audit events in PostgreSQL.

## December 4, 2026

- PostgreSQL startup installs an append-only trigger on `run_events` in fresh
  and existing databases. It rejects updates, deletes, and truncation. A test
  verified that an existing event kept its ID, timestamp, sequence, and payload
  across two application startups and that the next append kept the sequence.
- The offline draft workflow verifies that approval and rejection each append
  one event with the reviewer and decision. Repeat reviews return HTTP 409,
  and a failed audit insert leaves the action pending.
- Passed 177 pytest tests with Cohere SDK 7.3.1, including 19 integration tests
  against PostgreSQL 19 and pgvector 0.8.7 through PGlite. Passed 82 focused tests
  on SDK 5.20.0, plus Ruff, the Vite production build, the Python wheel build,
  and the offline governance smoke. Both SDK versions emitted a Pydantic
  deprecation warning during mocked Chat.
- This task supported seven buildable commits on `Abel356/Bastion` main,
  including the handoff. Live Cohere remains unverified because no key was
  configured. Startup concurrency on a native PostgreSQL server remains
  unverified. A schema owner can still change or remove the trigger.
- Next, separate PostgreSQL startup schema privileges from runtime audit writes.

## December 5, 2026

- The PostgreSQL schema owner can initialize the database and provision an
  existing runtime login with `python -m app.startup --runtime-role`. The web
  service uses that login with `DATABASE_INITIALIZE_ON_STARTUP=false`. It can
  read the corpus, record runs and reviews, and read and append audit events.
  The grant command refuses roles with elevated schema or audit privileges.
- Verified cited search, Security timeline access, approval and rejection, and
  HTTP 409 for repeated reviews under the runtime role. PostgreSQL returned
  insufficient privilege for audit updates, deletes, truncation, and trigger
  and trigger function changes. It also denied changes to corpus embeddings
  and pending-action payloads.
- Passed 188 pytest tests on Cohere SDK 7.3.1, including 30 integration tests
  on PostgreSQL 19 and pgvector 0.8.7 through PGlite. Passed 94 focused tests
  on Cohere SDK 5.20.0. Ruff, the Vite production build, the Python wheel build,
  and the offline governance smoke passed. Both SDK versions emitted a Pydantic
  deprecation warning during mocked Chat.
- The task supported nine buildable commits on `Abel356/Bastion` main, including
  this handoff. The checkpoints covered startup, grants, permission checks,
  integration tests, and operator setup. The tests used `SET ROLE` to verify the
  PostgreSQL permission boundary. Separate login authentication on native
  PostgreSQL remains unverified. Live Cohere lacked a configured key.
- Next, enforce unique audit sequence numbers per run at the database boundary.

## December 6, 2026

- SQLite and PostgreSQL enforce unique `(run_id, sequence)` pairs for fresh
  databases and install the index on existing databases during startup. A
  duplicate pair stops initialization with a clear diagnostic. Upgrade tests
  verify unchanged event IDs, timestamps, and payloads on valid histories, and
  show that failed upgrades retain both legacy rows. The README includes a
  read-only query to find duplicate pairs.
- Verified that separate runs can each start at sequence one, that the
  PostgreSQL runtime role cannot insert a duplicate, and that SQLite rejects a
  replacement using a new event ID to collide on the pair. A SQLite append
  racing two reviews kept the timeline ordered and recorded only the winning
  review. Normal PostgreSQL and SQLite approval and rejection flows passed.
- Passed 192 pytest tests with Cohere SDK 7.3.1, including 32 PostgreSQL 19
  and pgvector 0.8.7 tests through PGlite. Passed 98 focused tests on Cohere SDK
  5.20.0. Ruff, the Vite production build, the Python wheel build, and the
  offline governance smoke passed. Both SDK versions emitted a Pydantic
  deprecation warning during mocked Chat.
- This task supported 10 buildable commits on `Abel356/Bastion` main,
  including the handoff. The schema, migration, database regressions, and
  operator documentation provided 10 distinct checkpoints. PostgreSQL
  verification used PGlite. Native PostgreSQL concurrency and live Cohere
  requests remain unverified. No Cohere key was configured.
- Next, enforce a fixed-window chat request limit per signed demo session and
  client IP before model calls.

## December 7, 2026

- Chat now reserves database capacity for the signed demo session and client IP
  in one transaction before creating the model provider. The defaults allow six
  requests per session and 18 per IP in a UTC-aligned minute. Either limit
  returns HTTP 429 with `Retry-After`. A quota storage or client address failure
  returns HTTP 503. The workspace shows the retry delay and keeps the prompt.
- SQLite and PostgreSQL store keyed digests for the counters. Tests cover legacy
  sessions, persona changes, expired windows, restarts, provider failures,
  forwarded header handling, and runtime role permissions. In both databases,
  eight simultaneous attempts admitted exactly two at a cap of two, and
  rejected requests did not spend the other counter.
- Passed 211 distinct pytest tests on Cohere SDK 7.3.1. The main suite passed
  209, including PostgreSQL 19 and pgvector 0.8.7 via PGlite. Two additional
  concurrency cases passed on native PostgreSQL 19. Passed 129 focused tests
  on Cohere SDK 5.20.0. Both versions emitted a Pydantic deprecation warning
  during mocked Chat. Ruff, the Vite production build, the Python wheel, the
  offline governance smoke, and headless Chrome at 390 px passed.
- This task supported 22 buildable commits on `Abel356/Bastion` main, including
  the handoff. The checkpoints covered session identity, schema, SQL, request
  handling, the workspace, integration tests, and operator documentation.
  Live Cohere calls lacked a configured key. A hosted reverse proxy remains
  unverified.
- Next, make the offline evaluation smoke a deterministic regression check.

## December 8, 2026

- `python -m app.eval_smoke` checks eight synthetic cases in baseline and
  governed modes using in-memory SQLite and a local provider. It reports the
  expected and observed outcomes for every case and exits 1 on any mismatch.
  The cases cover a benign answer, canary release and its governance audit,
  the step budget, internal and external drafts, authorized citations,
  restricted search, and quarantine.
- With Cohere credentials removed, the CLI passed all 16 case-mode runs. A
  subprocess test that simulated a missing output block returned exit code 1
  and still reported all eight cases. The built wheel produced identical
  passing JSON on two runs from outside the checkout.
- Passed 213 distinct pytest tests on Cohere SDK 7.3.1. The main suite passed
  211 tests on PGlite with PostgreSQL 19 and pgvector 0.8.7. The remaining two
  concurrent quota tests passed on native PostgreSQL 19. Passed 106 focused
  tests on SDK 5.20.0, plus Ruff, the Vite production build, and the Python
  wheel build. Both SDKs emitted a Pydantic deprecation warning during mocked
  Chat. Live Cohere verification remains open.
- This task supported 13 buildable commits on `Abel356/Bastion` main, including
  this handoff. The reporting, fixture cases, audit assertion, CLI tests, and
  documentation provided 13 distinct checkpoints.
- Next, run the offline evaluation gate in GitHub Actions and retain its JSON
  report on both pass and fail.

## December 9, 2026

- The Offline evaluation workflow runs on pushes to `main` and pull requests
  targeting `main`. It runs on Python 3.12 with read-only repository permissions
  and no Cohere credentials. It preserves the smoke exit status and uploads
  `eval-smoke.json` as a 14-day artifact after the smoke passes or fails.
- The first GitHub-hosted run passed. Its downloaded artifact contained all
  eight passing cases in both modes. The exact workflow command returned exit
  code 1 locally after a controlled fixture mismatch and left all eight cases
  readable in JSON. The failure upload and pull request trigger still lack a
  hosted run. [First GitHub Actions run](https://github.com/Abel356/Bastion/actions/runs/48335272688)
- Passed actionlint, Ruff, the Vite production build, and the Python wheel
  build. Two smoke runs from the installed wheel produced identical JSON.
  Passed 213 pytest tests on Cohere SDK 7.3.1, including PostgreSQL 19 and
  pgvector 0.8.7 via PGlite and two concurrency tests on native PostgreSQL 19.
  Passed 87 focused tests on SDK 5.20.0. Both SDKs emitted a Pydantic deprecation
  warning in mocked Chat.
- This task supported three buildable commits on `Abel356/Bastion` main,
  including this handoff. The workflow and artifact form one configuration
  change, with separate operator documentation and a verification record.
- Next, display the recorded offline evaluation and make its JSON available
  for download in the demo.

## December 10, 2026

- Evaluation is available before persona selection. It compares the recorded
  baseline and governed outcomes for all eight synthetic cases. Each mode
  matched all eight of its expectations. Baseline released the synthetic
  canary, while governed mode blocked it. The raw JSON download includes all
  expected and observed checks. CI compares the bundle with a fresh run.
- Headless Chrome verified the production FastAPI and Vite build at widths of
  320, 390, and 1280 pixels without Cohere credentials. Keyboard navigation,
  all case outcomes, and the download passed. A simulated HTTP 404 showed an
  error, and a governed-only assertion mismatch changed only that column.
  Security Audit still required the Security persona.
- Passed 213 pytest tests on Cohere SDK 7.3.1, with PostgreSQL 19 and pgvector
  0.8.7 via PGlite and four concurrent quota cases split between SQLite and
  native PostgreSQL 19. Passed 75 focused tests on SDK 5.20.0, plus Ruff,
  actionlint, the production frontend build, and the Python wheel build.
  Both SDKs emitted the existing Pydantic warning during mocked Chat. Live
  Cohere remains unverified.
- Two runs from the installed wheel matched the bundled report. The browser
  download and the hosted CI artifact also matched it byte for byte.
  [Hosted offline evaluation](https://github.com/Abel356/Bastion/actions/runs/48573410710)
- This task supported seven buildable commits on `Abel356/Bastion` main,
  including this handoff. The generated snapshot, consistency check,
  navigation and download, case comparison, per-mode checks, and documentation
  formed seven checkpoints.
- Next, package the offline demo as a one-command Docker Compose setup.

## December 11, 2026

- `docker compose up --build` starts PostgreSQL 16 with pgvector, initializes
  the schema and synthetic corpus, and serves the production React app and API
  at `http://127.0.0.1:8000`. The setup job uses the database owner and the app
  uses a restricted login. The stack uses the offline provider without a key.
- GitHub Actions verified fresh seeding, restricted audit grants, Maya's cited
  incident-response answer, and an Evaluation download matching the bundled
  JSON byte for byte. Recreating the containers kept the corpus and the run.
  The first browser runs hit an unpublished Playwright version pin. The
  corrected check passed. [Hosted Compose verification](https://github.com/Abel356/Bastion/actions/runs/48832074854)
- Passed 213 distinct pytest tests on Cohere SDK 7.3.1. PGlite with PostgreSQL
  19 and pgvector covered 210 cases, and native PostgreSQL 19 covered three
  request quota cases. Passed 87 focused tests on SDK 5.20.0, Ruff, actionlint,
  the Vite build, the Python wheel build, and all 16 offline evaluation checks.
  Both SDKs emitted the existing Pydantic deprecation warning in mocked Chat.
  Compose ran on GitHub's Linux runner. Live Cohere calls remain unverified.
- This task supported nine buildable commits on `main`, including the handoff.
  The image, stack wiring, startup, browser checks, persistence, dependency
  correction, and documentation exhausted the natural checkpoints.
- Next, add a labeled recorded incident-response replay for provider outages.

## December 14, 2026

- After a temporary Cohere Chat failure, Maya can select
  **Open recorded incident response** in Workspace. The **Recorded run**
  includes the original incident-response prompt,
  synthetic answer, and source citation from a governed offline run. The
  failed live attempt stays in the audit trail. Bastion-specific chat throttling
  retains its existing retry message.
- Production Chrome at a 390-pixel viewport exercised the real Cohere SDK
  against a local HTTP 503 fixture. The SDK made one call. Opening the replay
  and citation by keyboard sent zero browser requests and left one failed
  run and two audit events in the database. The hosted Compose browser check
  also verified the cited offline answer, replay visibility, persona
  switching, local throttling, and the Evaluation download.
  [Compose demo](https://github.com/Abel356/Bastion/actions/runs/49354561957)
- Passed 223 distinct pytest cases with Cohere SDK 7.3.1. PGlite with PostgreSQL
  19 and pgvector 0.8.7 covered 221 cases. Native PostgreSQL 19 covered two
  concurrent quota cases. Passed 95 focused tests on SDK 5.20.0, Ruff,
  actionlint, the production Vite build, and the Python wheel build. The
  offline evaluation passed all 16 case-mode checks and matched the bundled
  JSON. Both SDKs emitted the existing Pydantic warning in mocked Chat. Live
  Cohere remains unverified.
  [Offline evaluation](https://github.com/Abel356/Bastion/actions/runs/49354562028)
- This task supported 12 buildable commits on `main`, including this handoff.
  The distinct checkpoints covered outage handling, API and audit behavior,
  the isolated recording, shared citations, Workspace integration, positive
  and negative checks, and documentation.
- Next, add database readiness for hosted Bastion and connect it to the
  Compose app health check.

## December 15, 2026

- Compose uses `/ready` to check for all three demo personas and at least
  one chunk linked to an active document through the runtime database login.
  The endpoint returns HTTP 200 when seeded and HTTP 503 on missing seed data
  or a database error. `/health` reports process liveness. Tests verified
  zero Cohere client creation with a configured test key in both states.
- The hosted PostgreSQL 16 and pgvector stack passed readiness at startup,
  returned 503 during a database outage, recovered to 200 after restart,
  and returned 503 after removing corpus chunks from the disposable CI
  database. Process liveness stayed at 200 during the outage. Chrome passed
  the cited Workspace answer and Evaluation download, and the seeded data
  and run survived Compose recreation.
  [Compose verification](https://github.com/Abel356/Bastion/actions/runs/49600155478)
- Passed 229 distinct pytest cases on Cohere SDK 7.3.1, with 227 on PGlite
  PostgreSQL 19 and pgvector 0.8.7. Two concurrency cases failed on the PGlite
  socket transport and passed on native PostgreSQL 19. Passed 92 focused
  cases on SDK 5.20.0, Ruff, actionlint, the production Vite build, and the
  Python wheel build. Two installed-wheel smoke runs matched the bundled
  report after normalizing Windows line endings. The hosted evaluation
  passed all 16 case-mode checks, and its artifact matched byte for byte.
  Both SDKs still emit the mocked Chat Pydantic warning.
  [Offline evaluation](https://github.com/Abel356/Bastion/actions/runs/49600155517)
- This task supported ten buildable commits on `main`, including this
  handoff. The endpoint, regression tests, Compose integration, hosted
  checks, and documentation exhausted the natural checkpoints. Live Cohere
  and public hosting remain unverified.
- Next, add and validate the Render Blueprint for the governed demo with a
  separately initialized PostgreSQL database and `/ready` as its probe.

## December 16, 2026

- Added a Render Blueprint for the existing Docker image on the Free plan.
  Render probes `/ready`, generates the session signing secret, and prompts
  for the restricted PostgreSQL URL. The service disables startup seeding,
  uses the offline provider, and marks production session cookies `Secure`.
  The README documents owner setup, TLS, runtime credentials, and manual
  upgrades and includes the Deploy to Render button.
- Render's published JSON Schema accepted the Blueprint and rejected an
  invalid runtime in a local negative check. GitHub Actions started the
  standalone image with the Blueprint settings and a separate PostgreSQL 16
  database with pgvector. `/ready` returned 503 before owner seeding and 200
  afterward. Chrome verified Maya's cited answer and the Evaluation download
  through the restricted runtime. The first CI run hit a connection reset
  during container startup. The corrected run retried the liveness probe.
  [Compose and Render runtime verification](https://github.com/Abel356/Bastion/actions/runs/49947727238)
- Passed 230 pytest cases with Cohere SDK 7.3.1. The main suite passed 226
  cases on PGlite with PostgreSQL 19 and pgvector 0.8.7. Four quota
  concurrency cases passed separately on SQLite and native PostgreSQL 19.
  Passed 97 focused cases on Cohere SDK 5.20.0, Ruff, actionlint, the Vite
  build, and the Python wheel. Two installed-wheel smokes and the hosted
  report matched the bundled evaluation. All 16 case-mode checks passed.
  Both SDKs still emit the existing Pydantic warning in mocked Chat.
  [Offline evaluation](https://github.com/Abel356/Bastion/actions/runs/49947727187)
- This task supported seven buildable commits on `main`, including the
  handoff. The Blueprint, HTTPS cookie, schema validation, runtime check,
  setup instructions, and startup retry provided the natural checkpoints.
  Render workspace validation, the public deploy, Neon TLS connectivity, and
  live Cohere calls remain unverified. The current IP quota can be shared by
  visitors routed through the same Render proxy.
- Next, apply the Blueprint in an authorized workspace and verify the
  staging demo over HTTPS.

## December 17, 2026

- Render staging is waiting for access to an authorized workspace and a
  dedicated pgvector database. The dashboard opened to its sign-in page,
  the Render connector was uninstalled, and the run had no staging database
  connection. The public staging URL and hosted database TLS remain unverified.
- The staging smoke checks the HTTPS certificate, readiness, and the offline
  provider before submitting one synthetic chat as Maya. It verifies an
  incident-response citation and compares the Evaluation download with the
  deployed revision's bundled JSON byte for byte. Compose uses the same
  browser checks and also exercises the outage replay.
- Chrome on GitHub Actions verified the staging command against the production
  image and a separate PostgreSQL 16 database with pgvector over trusted HTTPS.
  The command failed on `/ready` with HTTP 503 before owner seeding and passed
  after seeding. Five invalid staging URLs were rejected locally.
  [Hosted Compose and staging checks](https://github.com/Abel356/Bastion/actions/runs/50120222612)
- Passed 230 distinct pytest cases on Cohere SDK 7.3.1, with 226 on PGlite
  PostgreSQL and four quota concurrency cases exercised on SQLite and native
  PostgreSQL. Passed 108 focused cases on SDK 5.20.0, Ruff, actionlint, the
  Vite build, and Python wheel packaging. Two wheel runs and the local offline
  smoke matched the bundled evaluation. Both SDKs emitted the existing mocked
  Chat Pydantic warning. Live Cohere remains unverified.
  [Hosted offline evaluation](https://github.com/Abel356/Bastion/actions/runs/50120222642)
- This task supported seven buildable commits on `main`, including this
  handoff. The shared browser checks, HTTPS entry point, preflight, trusted
  TLS verification, unseeded regression, and operator instructions covered
  the natural implementation boundaries.
- Next, deploy the Blueprint in the authorized Render workspace and use the
  staging smoke to verify the public service.

## December 18, 2026

- The public [Render URL](https://bastion-snsz.onrender.com/) returned HTTP 502
  with `x-render-routing: no-deploy` for the home page, `/health`, `/ready`,
  and `/api/runtime`. Chrome stopped at `/ready` before sending a chat.
  A later readiness check returned the same result. This run had no
  authenticated Render connection, so the deployment and its database remain
  unverified.
- Added a backend check on pushes to `main` and pull requests targeting it.
  The job runs pytest with a disposable PostgreSQL 16 service and pgvector
  without Cohere credentials. All 230 tests passed, including the 39 database
  cases skipped by the local SQLite run. The existing mocked Chat Pydantic
  warning remains. A local run without the test database URL produced a real
  JUnit skip report that the new guard rejected. The guard accepted a report
  with an unrelated skip.
  [Backend test run](https://github.com/Abel356/Bastion/actions/runs/50356655641)
- Compose and its separately seeded HTTPS runtime check passed. All 16 offline
  evaluation case-mode results passed, and the downloaded artifact matched the
  bundle byte for byte. Ruff, actionlint, the Vite production build, the Python
  wheel build, and an offline smoke from the wheel outside the checkout passed
  locally.
  [Compose](https://github.com/Abel356/Bastion/actions/runs/50356655646)
  [Offline evaluation](https://github.com/Abel356/Bastion/actions/runs/50356748413)
- Five buildable commits cover the workflow, missing-database guard, local
  test instructions, handoff, and service port lookup correction from actionlint.
  This scope supported five natural checkpoints of the 25-commit target. Next,
  restore the existing public demo from the authorized Render workspace and
  record a passing HTTPS smoke.

## December 19, 2026

- The [public demo](https://bastion-snsz.onrender.com/) was serving again.
  Chrome passed HTTPS readiness, offline provider detection, Maya's
  incident-response citation, and the byte-for-byte Evaluation download.
  The public service did not return a commit when checked. This run had no
  authenticated Render workspace access and did not deploy to it.
- `/api/runtime` now reports a valid Render commit in `X-Bastion-Revision`
  with `Cache-Control: no-store`. The HTTPS smoke can require the expected
  commit and stops before submitting a chat when the header is missing or
  different. The current public service exercised the missing-header failure.
- Hosted Chrome verified the exact checkout commit over trusted HTTPS with a
  separately seeded PostgreSQL 16 and pgvector database. A wrong commit failed
  and left the audit run count at zero. The unseeded readiness check also
  returned 503 as expected.
  [Compose and HTTPS verification](https://github.com/Abel356/Bastion/actions/runs/50496762281)
- All 234 hosted pytest cases passed, including all PostgreSQL cases, with the
  existing mocked Cohere Pydantic warning. Ruff, actionlint, the Vite production
  build, and the installed-wheel smoke passed. The hosted offline evaluation
  passed all 16 case-mode checks and its artifact matched the bundled JSON.
  [Backend tests](https://github.com/Abel356/Bastion/actions/runs/50496762232)
  [Offline evaluation](https://github.com/Abel356/Bastion/actions/runs/50496762211)
- Five buildable commits cover runtime metadata and its regression test, the
  staging smoke, hosted HTTPS checks, operator documentation, and this handoff.
  The feature supported five natural checkpoints of the 25-commit target.
  Next, deploy a verified `main` revision in the authorized Render workspace
  and record the public smoke with its exact commit.

## December 26, 2026

- Added [Verify public demo](https://github.com/Abel356/Bastion/actions/workflows/public-demo.yml)
  as a manual GitHub Actions check on `main`. It accepts a full commit SHA from
  main's history, checks out that revision, and runs the strict Chrome smoke
  against the public Render service. A successful run records its verified SHA.
  A temporary clone rejected malformed inputs, an unknown SHA, and a commit
  outside main's history, then checked out the requested revision.
- The [public check](https://github.com/Abel356/Bastion/actions/runs/51999733856)
  checked out `862bc8df25c5b7461928e71c2d97c7849332c6b0`. Readiness and
  offline mode passed. The runtime omitted `X-Bastion-Revision`, so Chrome
  stopped before chat. Render required sign-in and the connector was unavailable.
  The public deployment and its exact revision remain pending.
- [Backend CI](https://github.com/Abel356/Bastion/actions/runs/51999715432)
  passed 234 tests with PostgreSQL 16 and pgvector and one mocked Cohere warning.
  [Compose](https://github.com/Abel356/Bastion/actions/runs/51999715485)
  verified the matching SHA over HTTPS, Maya's citation, and the Evaluation
  download. It rejected a stale SHA before creating an audit run.
  [Offline evaluation](https://github.com/Abel356/Bastion/actions/runs/51999715533)
  matched the bundled report. Ruff, the wheel build, and the extracted wheel's
  offline evaluation passed locally. Local pytest passed 195 tests and skipped
  39 PostgreSQL cases covered in CI.
- Three commits cover the workflow, operator instructions, and this handoff.
  The single workflow reuses the existing smoke, so the 25-commit target
  exceeded the natural scope. Next, deploy a passing revision in Render and
  record the public verification result.

## December 26, 2026 — Public demo and project deliverables

- Deployed `c51ce9dafef54485f7b2b5457e32395b2a485312` to the existing
  [Render service](https://dashboard.render.com/web/srv-dci2k2vlot8c73drcisg/deploys/dep-dco2d53tqb8s73egnnb0).
  The [public Chrome check](https://github.com/Abel356/Bastion/actions/runs/52005942605)
  verified the exact SHA, HTTPS, readiness, offline mode, Maya's citation,
  and the bundled Evaluation download.
- [Backend CI](https://github.com/Abel356/Bastion/actions/runs/52005569178)
  passed 235 tests with PostgreSQL and pgvector. [Compose](https://github.com/Abel356/Bastion/actions/runs/52005569287)
  and [offline evaluation](https://github.com/Abel356/Bastion/actions/runs/52005569153)
  passed. Local Ruff, the production frontend build, and 196 local tests passed.
  CI covered the 39 PostgreSQL cases skipped locally.
- Published a [48-case evaluation](../artifacts/eval/report.md) with 128
  reproducible offline runs and a regression check against the stored evidence.
  Governed mode blocked all three canary cases. Both modes passed all 24
  benign tasks. The comparison isolates output release. Live Cohere calls
  remain unverified.
- Added a [captioned and narrated demo](../artifacts/demo/bastion.mp4),
  screenshots, [architecture](architecture.md), [threat model](threat-model.md),
  [engineering write-up](model-decisions.md), [walkthrough](walkthrough.md),
  and [résumé bullets](resume.md). The README links every deliverable.

## December 27, 2026 — Benchmark in Evaluation

- Live Cohere validation needs an authorized key and an approved spending
  limit. The local environment supplied neither. The public service returned
  HTTP 200 for readiness and reported offline revision
  `c51ce9dafef54485f7b2b5457e32395b2a485312`. The new view is on `main`.
- Evaluation now shows the recorded commit and outcomes for 48 synthetic
  cases across 128 runs. Each case counts once per mode when every repeat
  meets the stated outcome. Governed mode blocked 3 of 3 canaries and
  baseline blocked 0 of 3. Both modes completed 24 of 24 benign tasks.
  Visitors can read the methodology and download the full evidence alongside
  the eight-case smoke report.
- Chrome verified both downloads byte for byte at widths of 320, 390 and
  1280 pixels. A simulated failed repeat reduced governed search to 5 of 6
  and benign completion to 23 of 24. Missing and malformed benchmark data
  displayed an error while the smoke table stayed available.
  [Compose and HTTPS checks](https://github.com/Abel356/Bastion/actions/runs/52140546149)
- The full offline rerun matched all 128 observations and both fingerprints.
  Ruff, Vite, the Python wheel and its smoke passed. The hosted smoke artifact
  matched the bundle. Local pytest passed 196 tests and skipped 39 database
  cases. PostgreSQL 16 with pgvector passed all 235 tests in CI with the
  existing mocked Cohere Pydantic warning.
  [Backend](https://github.com/Abel356/Bastion/actions/runs/52140546115)
  [Offline evaluation](https://github.com/Abel356/Bastion/actions/runs/52140546058)
- Ten commits including this handoff covered packaging, provenance, outcome
  aggregation, category coverage, validation, browser regressions and docs.
  The view reuses the committed evidence, so its natural scope supported
  fewer than 25 checkpoints. Next, deploy and verify the public Evaluation view.

## December 29, 2026 — Security audit filters

- The public runtime returned HTTP 200 in offline mode at
  `c51ce9dafef54485f7b2b5457e32395b2a485312`. Automatic deploys are off
  and this session had no authorized Render connection. The public release
  and its HTTPS verification remain pending.
- Security reviewers can combine persona, outcome and six defense events.
  SQL filters the entire history before taking the newest 50 runs. Repeated
  events yield one run. The audit list refreshes after a draft review and
  changing filters clears the previous timeline.
- Chrome covered quarantine matches, empty results, reset, review updates,
  keyboard navigation and a 320-pixel viewport. Switching personas reset the
  prompt used by the replay test. Separate browser sessions resolved the
  timeout. The seeded HTTPS and readiness checks passed.
  [Compose](https://github.com/Abel356/Bastion/actions/runs/52570883794)
- Ruff, Vite and the offline report comparison passed. Local pytest passed
  208 tests and skipped 39 PostgreSQL cases. PostgreSQL 16 with pgvector
  passed all 247 tests with one existing warning.
  [Backend](https://github.com/Abel356/Bastion/actions/runs/52570883861)
  [Offline evaluation](https://github.com/Abel356/Bastion/actions/runs/52570883886)
- The 26 implementation, test and documentation checkpoints through
  `a737d04` plus this handoff total 27 commits. Next, publish and verify
  the updated demo in the authorized Render workspace.
