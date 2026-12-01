# TODO — December 2, 2026

**Enforce stored quarantine labels on direct document reads.** Have the
governed `read_document` tool block a document marked quarantined before its
content enters the Chat request, even when the text passes the scanner. Verify
that an otherwise authorized direct read returns a redacted tool decision and
that allowed, revoked, and unauthorized reads retain their current behavior.
