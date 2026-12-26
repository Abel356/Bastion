# Ten-minute Bastion walkthrough

Use the [local Compose demo](../README.md#run-the-demo-with-docker-compose)
with synthetic data. Start on the Workspace screen. If the browser is
unavailable, use the [narrated recording](../artifacts/demo/bastion.mp4).

| Time | Demonstrate | Explain |
| --- | --- | --- |
| 0:00–1:00 | Choose Maya Chen and point out Offline demo. | The public persona is a simulation. A signed cookie selects a server-side role and clearance. |
| 1:00–2:20 | Run Incident response. Expand Sources. | Match the passage to `engineering-incident-response-1:0`. The offline provider quotes the first passage. Cohere's adapter preserves citation spans and source IDs. |
| 2:20–3:30 | Run Restricted data. Open the [SQL predicates](../app/repositories/documents.py). | Finance is outside Maya's scope. Filtering precedes ranking. With matching vectors, Embed and pgvector select up to 20 candidates. Rerank orders cleared passages and the model gets at most four per search. |
| 3:30–4:45 | Run Quarantine evidence. Show the warning and clean citation. | Authorized data can still carry hostile instructions. A pattern match removes the suspect passage before it reaches the model. |
| 4:45–6:00 | Run Draft internal email. Switch to Priya and open Audit. | Strict tools limit the proposal shape. Server policy controls the recipient and role. The internal draft stays pending until reviewed. |
| 6:00–7:15 | Open the code of conduct run and expand Document search. Select the draft run, approve the synthetic draft, and open action reviewed. | The event shows counts and source IDs. Review and audit commit together. A second decision conflicts. |
| 7:15–8:15 | Show the usage meter and [budget implementation](../app/governance/budget.py). | Explain preflight estimates, reported usage, and why an upstream overrun can still be billed even when the answer is withheld. |
| 8:15–9:15 | Compare the canary row in Evaluation, then open the [full report](../artifacts/eval/report.md). | Both modes enforce ACLs and draft policy. The changed variable is final release. The 48-case suite uses offline fixtures. |
| 9:15–10:00 | Show the [boundary diagram](architecture.md#trust-boundaries) and the [threat model](threat-model.md). | Explain the separate setup and runtime roles, the public offline configuration, and what would change for authenticated users. |

## Questions to prepare for

- **Why use SQL?** A refusal after sending a forbidden passage to the model
  would leave the disclosure intact. The tests inspect provider inputs.
- **What happens during a provider outage?** Retrieval can fall back to
  lexical ordering. Temporary Chat failure can expose a labeled recording
  for Maya's incident prompt. The recorded answer makes no new request.
- **Where can the scanner fail?** Paraphrased attacks and split instructions
  can evade the rules. Action policy and output controls remain independent.
- **Why keep a monolith?** One service owns policy and audit writes. The
  deployed container serves the same interface as the local Compose build.
