# TODO — December 1, 2026

**Use model-matched pgvector candidates for governed document search.** When
PostgreSQL has authorized vectors tagged with the configured Cohere model, embed
the query once and select up to 20 candidates using SQL authorization and cosine
distance before scanning and reranking. Keep lexical search for SQLite and for
requests with no authorized matching vectors. Verify that wrong-model and
unauthorized rows stay out of the shortlist and that quarantined passages never
reach Cohere Rerank.
