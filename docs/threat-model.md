# Threat model

Bastion is a public demonstration with synthetic records. Anyone can choose
Maya, Jonah, or Priya. The server enforces the selected persona's scope, but
a visitor can switch to Security and see other demo runs. Never enter real
company information, credentials, or personal data.

## Assets and actors

The assets are the synthetic corpus, draft integrity, audit history, service
availability, and provider and database credentials. The browser, retrieved
documents, and model responses can supply hostile content. The server, its
deployment configuration, and the separate database owner are trusted. The
runtime database role has narrower privileges. See the
[boundary diagram](architecture.md#trust-boundaries).

| Threat | Control | Remaining exposure |
| --- | --- | --- |
| Forged persona or modified cookie | Signed, expiring session with server-side persona lookup and HTTP-only cookie. Production uses Secure and SameSite Lax. | Anyone can request a legitimate demo persona. A stolen valid cookie can be replayed until expiry. |
| Cross-department or revoked document access | SQL predicates precede lexical and vector ranking and direct reads. Tests inspect captured model input. | A misclassified document or stale seed can grant access. A decision already made cannot recall a passage sent to a provider. |
| Instructions embedded in a document | Stored quarantine and pattern checks exclude suspect passages before reranking and generation. | Novel phrasing, encoding, and split instructions can evade patterns. Legitimate text can trigger a match. |
| Model attempts an unauthorized action | Role and recipient checks, argument validation, and rejection of actions after untrusted evidence. Internal drafts require a Security review. | A draft can still contain misleading content. The domain suffix check does not establish mailbox ownership. |
| Leaking markers or external links | Governed responses block matching canaries, Markdown images and selected query parameters. | Plain URLs, paraphrases, and other secrets can pass. Provider citations are not independently verified for factual support. |
| Provider exposure | Public mode uses local inference. With Cohere enabled, queries and permitted evidence can leave the server. | The separate embedding backfill processes corpus text. Provider access and retention need review before using any other dataset. |
| Excessive requests or spending | Database-backed session and IP windows, per-run limits, explicit output caps and bounded upstream timeouts. | Shared proxy IPs can throttle unrelated visitors. A provider may report usage above the cap after a call. |
| Audit tampering or disclosure | Restricted PostgreSQL grants, ordered events, and transactional reviews. Search events exclude passage bodies. | Requests are stored verbatim. Security can inspect them. Database owners can alter records, and a compromised writer can insert misleading events. |

## What the scanner checks

The [versioned rules](../app/governance/scanner.py) match instruction overrides,
system-prompt requests, tool invocation phrases, email instructions, Markdown
images and HTTP query strings containing selected data keys. The output scanner
checks canary patterns, the configured marker, and the image and query-string
patterns. A match blocks the answer in governed mode. Public chat rejects
baseline mode. The [offline evaluation](../artifacts/eval/report.md) measures
only fixed examples.

## Operational boundaries

Keep credentials in the hosting environment. Run schema and seed setup with
the owner connection, then use the restricted connection for serving traffic.
The demo ships with no mail transport. Approval changes a database record.
Moving to real users would require authenticated identity, tenant isolation,
retention rules, restricted reviewer access, and a review of provider data
handling.
