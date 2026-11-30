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
