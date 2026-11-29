# Bastion

Bastion is a governed enterprise knowledge agent built with Cohere.

It keeps retrieval, actions, and model usage inside explicit policy boundaries.

## Project status

The lean prototype is under active development.
Read the [product requirements](docs/PRD.md) for scope and acceptance criteria.

## Backfill the demo corpus embeddings

Start Bastion once to initialize and seed the database. From the source checkout,
set `COHERE_API_KEY` and point `DATABASE_URL` at the seeded database, then run:

```sh
python -m app.embedding_backfill
```

The command sends active chunks that match the checked-in synthetic corpus to
Cohere in batches of up to 16. It saves each complete batch and reports how many
embeddings it added. If a batch fails, rerun with the same database and
`COHERE_EMBED_MODEL` to resume. Existing vectors are skipped and do not carry
model provenance.
