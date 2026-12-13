# Managed source workflow

This candidate has no selected Agensi data tools. Its supported discovery path uses
the host's existing public web tools. Do not enable managed_tools capability merely
because an Agensi connection exists. The following policy is retained for a future
explicitly tool-enabled release, not as a claim that managed acquisition works now.
Use authenticated discovery to verify exact selected IDs, input/output contracts,
regions, pagination, usage rights and live behaviour before enabling that path.
No invented provider request fixture or tool price is included.

Use the actual MCP schema for `find_tools`, `quote_tool`, `run_tool`, `quote_status`,
`read_result` and `check_job`. These are platform operations, not selected source
IDs. Do not invent their parameter names from the local ledger schema.
At most ten working source tools may be selected. The current candidate selects
none. Any future selection requires a deliberate coverage/cost decision and tests.

Use exponential backoff only for read-only, free discovery/status checks and within
the host's limits. For rate limits, respect Retry-After and stop at the plan bound.
A failed quote or exhausted budget does not permit another source's paid call.
For ambiguous run failures, check existing quote status before any new quote.
Record partial results on timeout. Never fabricate a successful empty response.

Input adaptation checklist: parameter types, supported regions, explicit query
syntax, allowed filters, page token, page size, maximum depth, timeout and quote
binding. Output checklist: source IDs, original URLs, title/company, field units,
timezone, next cursor, complete/partial indicator, async result handle and errors.
Preserve provider labels in the source text used for structured fact quotes.

Search completeness is scoped to the requested bounded plan. Even every source
marked complete cannot establish full market coverage. Do not redistribute raw
provider datasets until usage rights are established. Deliver a personal research
shortlist and provenance; do not imply a blanket redistribution licence.

Local ledger example: init uses `approval` with explicit=true, decimal-string
budget, currency, integer call_cap and a reference to the user's instruction.
Reserve uses ledger, now, request (exact provider request object), and quote with
id, tool_id, amount (decimal string), currency, expires_at and request_sha256.
These fields are RoleWisp's envelope, mapped from actual quotation data. A quote
ID must not be reused. The hash is computed by the script's `digest` convention.
Settle uses quote_id, outcome (succeeded, failed_confirmed or ambiguous), and for
confirmed outcomes actual (decimal string) plus receipt. Failed_confirmed requires
an actual zero charge. Never mark an unknown outcome failed to release money.

Tool charges are separate from the skill price. No prices are embedded here.
Do not send a CV to a source to improve a general job search. Keep candidate
location as a search region only; omit name, address, email and personal history.
