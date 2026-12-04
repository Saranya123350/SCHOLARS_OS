# Architecture Decision Records

## ADR-001: FastAPI with server-rendered Jinja templates

**Decision:** Use FastAPI routes with Jinja2 templates and a small shared CSS layer.

**Reason:** The assignment requires an operational web app, and server-rendered pages keep the demo easy to run and extend without a separate frontend build pipeline.

**Trade-off:** Rich live updates and complex client-side workflows require a later WebSocket/SSE or frontend enhancement.

## ADR-002: SQLite for the local evaluation build

**Decision:** Use SQLite with foreign keys enabled and parameterized SQL.

**Reason:** A zero-configuration local database makes the assessment reproducible and easy for a reviewer to run.

**Trade-off:** A production multi-school deployment should move to PostgreSQL, add migrations, backups, connection pooling and tenant-scoped constraints.

## ADR-003: Deterministic intent rules and human approval

**Decision:** Classify a small set of intents with explicit keyword rules; unknown messages return a no-action fallback. Assignment creation from parsed documents remains a draft for human review.

**Reason:** The assignment emphasizes safe handling of model output and avoiding unintended state changes. Deterministic rules make this demo's behavior inspectable without external API keys.

**Trade-off:** This is not natural-language understanding at production quality and does not replace an LLM-backed proposal layer with schema validation and tool-policy enforcement.
