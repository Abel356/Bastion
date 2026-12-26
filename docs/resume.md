# Résumé bullets

Select the bullets that fit the role. The links provide evidence for interview preparation.

- Built a governed knowledge agent with FastAPI, React, PostgreSQL and pgvector,
  enforcing department and clearance filters before ranking a 60-document
  synthetic corpus. [Retrieval implementation](../app/repositories/documents.py)
- Integrated Cohere Chat, Embed and Rerank with server-side tool validation,
  a four-passage search limit and human review for internal drafts.
  [Provider](../app/providers/cohere.py) · [Tool execution](../app/governance/executor.py)
- Evaluated 48 synthetic cases across 128 offline runs. Governed output
  scanning blocked all three planted canary cases while preserving all
  24 benign tasks. [Evaluation report](../artifacts/eval/report.md)
- Automated PostgreSQL integration testing and browser checks for a
  containerized demo, including a stale-revision check that stops before
  creating a chat run. [Backend CI](../.github/workflows/backend-tests.yml) ·
  [HTTPS verification](../.github/workflows/compose-demo.yml)
