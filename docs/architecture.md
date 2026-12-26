# Bastion architecture

Bastion serves a React workspace and FastAPI on one origin. The application
owns the policy decisions. A provider can return text, citations, or a tool
proposal. Only the server can select evidence, persist a draft, or release
an answer.

## Request path

```mermaid
sequenceDiagram
    participant UI as Browser
    participant API as FastAPI
    participant DB as PostgreSQL or SQLite
    participant Agent as Agent runtime
    participant Provider as Cohere or offline provider
    UI->>API: Select a fictional persona
    API-->>UI: Signed session cookie
    UI->>API: POST /api/chat
    API->>DB: Reserve session and IP capacity
    API->>Agent: Governed run with server-resolved persona
    Agent->>DB: Start run and append request event
    loop Up to three model calls
        Agent->>Provider: Messages, tools, output cap
        Provider-->>Agent: Tool proposal or answer
        Agent->>DB: Append usage
        opt Search or direct read
            Agent->>DB: Query with active, department and clearance filters
            DB-->>Agent: Authorized evidence
            Agent->>Agent: Quarantine suspect passages
            Agent->>Provider: Cleared evidence on next call
        end
    end
    Agent->>Agent: Check release policy or stop for approval
    Agent->>DB: Record outcome and finish run
    API-->>UI: Answer with sources or stop reason
```

[Chat entry point](../app/api/chat.py) · [Runtime](../app/agent/runtime.py) ·
[Tool executor](../app/governance/executor.py)

The server resolves the signed persona from its own registry. A missing or
invalid cookie fails before the run. The chat endpoint accepts only governed
mode. Fixed windows allow six requests per session and eighteen per IP per
minute. The database reserves both counters together. Storage failure returns
503 and a full window returns 429 with a retry delay.

## Trust boundaries

```mermaid
flowchart LR
    subgraph Guest["Public browser"]
        UI["Workspace, Audit, Evaluation"]
    end
    subgraph Server["Application boundary"]
        API["Signed session and quota checks"]
        Agent["Agent loop and policy"]
        Tools["SQL access, scanning and draft gate"]
        Release["Output scanning"]
    end
    subgraph Storage["Database boundary"]
        DB[("Documents, vectors, runs, drafts")]
    end
    subgraph Remote["External provider boundary"]
        Embed["Cohere Embed"]
        Rerank["Cohere Rerank"]
        Chat["Cohere Chat"]
    end
    UI --> API --> Agent
    Agent --> Tools
    Tools -->|"Authorized query"| DB
    DB -->|"Candidate evidence"| Tools
    Tools -->|"Query only"| Embed
    Tools -->|"Query and cleared passages"| Rerank
    Agent -->|"Conversation and tool evidence"| Chat
    Chat -->|"Untrusted proposal or text"| Agent
    Agent --> Release --> UI
    Agent -->|"Audit events"| DB
```

The external paths require Cohere configuration. The public deployment uses
the offline provider. With Cohere enabled, a separate owner-run backfill sends
synthetic corpus passages to Embed as `search_document`. Runtime embeddings
use `search_query`. The [threat model](threat-model.md) describes the data
that crosses each boundary.

## Retrieval and release

[SQL predicates](../app/repositories/documents.py) restrict active documents
to the persona's departments or Company and enforce the clearance ceiling.
Direct reads use the same predicates. The vector path matches the configured
embedding model and ranks up to 20 authorized chunks by cosine distance.
When vectors are unavailable, lexical retrieval uses up to six candidates.

The [scanner](../app/governance/scanner.py) excludes quarantined labels and
suspicious text before reranking. Cohere Rerank can reorder the remaining
passages. Rate limits, timeouts, or invalid rankings retain the original
order. At most four passages per search become tool documents. Each carries
a stable ID. The [Cohere adapter](../app/providers/cohere.py) preserves the
provider's citation spans and source IDs. The local provider cites its first
passage.

The runtime checks projected input before each call, tracks reported usage
afterwards and caps each call at 800 output tokens or the remaining budget.
A run has three steps, 8,000 input tokens and 1,000 output tokens. A provider
overrun stops the run before the answer or tool is released. A temporary Chat
failure can expose an explicitly labeled recording for Maya's incident prompt.

## Drafts and evidence

The server validates tool arguments and applies role, recipient and provenance
checks. An internal proposal stops in a pending state. Security can review it
once. The [review transaction](../app/repositories/actions.py) commits the
decision and audit event together. There is no outbound email integration.

The [audit repository](../app/repositories/audit.py) assigns ordered event
numbers per run. Search events store counts and selected IDs. The PostgreSQL
runtime role can append events but lacks mutation privileges on those rows.
SQLite uses triggers for local development. The public demo uses a restricted
database connection after separate owner setup. See the
[deployment guide](../README.md#deploy-the-offline-demo-to-render).
