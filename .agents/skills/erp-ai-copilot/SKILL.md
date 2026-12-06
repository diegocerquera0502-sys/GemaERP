---
name: erp-ai-copilot
description: >-
  Runbook and architecture guide for implementing enterprise AI capabilities in FastAPI/SQLite/Web ERPs
  (GemaERP, APIShoes, PymeControl) following the 9-ERP consensus voting roadmap (Text-to-SQL read-only copilot,
  Function Calling with Human-in-the-Loop approval, OCR, RAG, anomaly detection, and MCP).
  Use when adding, extending, or replicating AI assistants in any of the user's ERP or POS programs.
---

# ERP AI Copilot Implementation Skill

Follow this standardized 5-phase methodology (ranked by market consensus across 9 ERPs: SAP, Dynamics 365, NetSuite, Odoo, Acumatica, Zoho, Shopify, Alegra, and Siigo) whenever implementing AI in **GemaERP**, **APIShoes**, **PymeControl**, or related Python/FastAPI/SQLite apps.

For the full 9-ERP voting matrix and rationale, read [benchmark_voting_matrix.md](./references/benchmark_voting_matrix.md).

## Core Security Guardrails (Non-Negotiable)

1. **Read-Only Engine Isolation:** Never execute LLM-generated SQL against a read-write connection. For SQLite, open `file:<abs_path>?mode=ro` with `uri=True`.
2. **Strict SQL Validation:** Allow only single-statement `SELECT` or `WITH` queries. Block `INSERT`, `UPDATE`, `DELETE`, `DROP`, `ALTER`, `CREATE`, `REPLACE`, `ATTACH`, `PRAGMA`, `VACUUM`, `TRIGGER`, and semicolons inside the query. Enforce a default `LIMIT 100`.
3. **RBAC Table Filtering:** Always block `usuarios` (credentials/password hashes). Restrict `empleados`, `nominas`, `nominas_detalle`, `auditoria`, `configuracion`, and `comprobantes*` to `ADMIN`/`AUDITOR` roles. Return HTTP 200 with `allowed=False` on unauthorized prompts if the frontend auto-logouts on HTTP 403.
4. **No Secrets in Git:** Store API keys in environment variables (`GEMINI_API_KEY`) or gitignored config files (`database/ia_config.json`). Never commit keys.
5. **Human-in-the-Loop (HITL) for Writes:** In Phase 2+, AI agents only create drafts/proposals via validated service classes and require explicit human approval recorded in `auditoria`.

## Implementation Phases

### Phase 1: Conversational Copilot + Read-Only Text-to-SQL (9/9 Market Votes)
1. Create `apps/ia/copilot_logic.py` with:
   - `validate_readonly_sql(sql, user_role)`
   - Curated schema summary string of allowed tables/columns
   - Dual engine: Gemini REST API (`gemini-2.5-flash` via `httpx`, with 1 automatic syntax self-correction retry) + deterministic offline intent fallback for core KPIs when no API key is set.
2. Expose FastAPI routes in `main.py`:
   - `GET /ia/status`
   - `POST /ia/config` (Admin only, writes gitignored `database/ia_config.json`)
   - `POST /ia/ask` (Authenticated, passes user role)
3. Add a slide-over AI Copilot drawer in `frontend/` (`data-preserve-case="true"` on the prompt input so uppercase UX listeners do not mangle natural language).
4. Verify with `TestClient` tests covering SQL injection/mutation blocking, RBAC table blocking, offline queries, and mocked Gemini Text-to-SQL execution.

### Phase 2: Function Calling + HITL Drafts (8/9 Votes)
- Expose curated business tools (`draft_purchase_order`, `draft_warehouse_transfer`, `draft_quote`) that return a preview card before invoking `apps/compras/` or `apps/inventarios/` endpoints.

### Phase 3: Multimodal Invoice OCR + Business RAG (6/9 Votes)
- Add image/PDF upload in `/compras/entradas` using Gemini multimodal structured output to pre-fill supplier, items, quantities, and unit costs for human review.

### Phase 4: Anomaly Auditor + Predictive Reordering (5/9 Votes)
- Scheduled/on-demand analyzer scanning `cajas_turnos`, `cajas_movimientos`, `kardex` adjustments, negative-margin sales, and `existencias` vs `punto_reorden` + `proveedores.lead_time_dias`.

### Phase 5: MCP Server Integration (4/9 Votes)
- Wrap read-only KPIs and HITL draft tools behind a local MCP server for external Gemini/Claude clients.
