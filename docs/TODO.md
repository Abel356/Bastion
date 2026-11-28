# TODO — November 29, 2026

**Add an opt-in Cohere embedding backfill for the seeded corpus.** In a dedicated command,
fill missing chunk embeddings in bounded batches using Cohere's `search_document` input type.
Validate each batch of 1,024-dimensional vectors before committing it. Verify with mocked
HTTP that a failed batch can be retried, completed chunks are skipped, and source IDs stay stable.
