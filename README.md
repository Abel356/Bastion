# Bastion

Bastion is a governed enterprise knowledge agent built with Cohere.

It keeps retrieval, actions, and model usage inside explicit policy boundaries.

## Project status

The lean prototype is under active development.
Read the [product requirements](docs/PRD.md) for scope and acceptance criteria.

## Backfill the demo corpus embeddings

Start or restart Bastion to initialize the database and add the model column to
existing databases. From the source checkout, set `COHERE_API_KEY` and point
`DATABASE_URL` at the seeded database, then run:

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
