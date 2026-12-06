# TODO — December 7, 2026

**Enforce a fixed-window chat request limit.** Use database-backed counters for
the signed demo session and client IP on PostgreSQL and SQLite. Return HTTP
429 with `Retry-After` before model work when either limit is reached. Verify
concurrent requests, window expiry, and that switching personas cannot bypass
the IP cap.
