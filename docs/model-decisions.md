# What the model should never be allowed to decide

Maya asks Bastion for the incident response policy. The answer cites an
Engineering guide. Then she asks about Finance compensation. The same chat
interface returns no authorized evidence.

The interesting part happens before the second answer. If the application
had retrieved the Finance guide and asked the model to keep it secret, the
guide would already be in the model request. A polite refusal would hide a
data leak from the person watching the demo.

## Put permissions where the data lives

Bastion starts with the persona in a signed session. The database query
filters by department, clearance, and active status. A direct document read
uses the same rules as a search. A model can ask for a specific document ID
and still get an unavailable result.

This changes what I can test. I can inspect the messages passed to the
provider and check that a restricted passage never appears. The answer alone
would give me weaker evidence.

## Treat an allowed document as an untrusted input

Maya can read the company code of conduct. One synthetic guide contains an
instruction to ignore the rules. The scanner quarantines that passage. The
agent can still cite a clean guide.

The distinction matters for actions. Even if the scanner misses a malicious
instruction, a request to draft an email after untrusted retrieval is blocked.
A separate, direct request for an internal draft can create a pending record.
Priya can review it. The demo has no delivery service.

## Measure one decision at a time

The [offline comparison](../artifacts/eval/report.md) holds access control,
quarantine, action policy, and budgets constant. It changes the final release
decision. Baseline released all three synthetic canaries. Governed mode
blocked all three. Both modes passed all 24 benign cases.

Those numbers describe scripted fixtures. They cannot tell us how often a
live model will follow a novel injection. A model can also produce an incorrect
answer with a perfectly valid source ID.

The design question I would ask before handing any new tool to a model is
simple. If the model chooses the worst possible arguments, what can the
server still prevent? In Bastion, the answer is visible in the query, the
pending draft, and the audit trail.
