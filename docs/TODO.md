# TODO — November 30, 2026

**Record and enforce the Cohere model used for corpus embeddings.** Persist the
configured model ID with each completed backfill batch. Before making paid calls,
detect existing vectors with missing or conflicting model provenance and give
the operator a clear failure message. Verify matching-model resume and refusal
without writes or HTTP requests for conflicting and legacy vectors.
