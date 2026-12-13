# End-to-end public discovery

The agent performs live acquisition. Each script runs unchanged by itself. The
user supplies natural-language criteria; the agent constructs JSON. Existing host
search/browser tools and Python execution are required. No hosted server is needed.

1. Collect roles, regions and supplied candidate facts. Keep identity and CVs local.
   Omit unknown capability lists; [] means none declared for languages,
   qualifications and mandatory requirements.
2. Run discover_opportunities.py action=plan (optionally supplying `exclude_domains`
   to suppress noisy mainstream aggregators and including `niche_portals` or
   `community_hiring`). These are proposed queries, not completed searches. Use actual
   host tool schemas and supported search syntax.
3. Before each Hop-1 or Hop-2 attempt, run finish_search.py with version=1,
   action=check_next, plan (and expanded_plan in Hop 2), activity and next_event. Events
   have kind search, page or employer_search. Search needs step_id and executed_query;
   the other kinds need url. A successful check returns may_execute=true and projected
   counts. It performs no action and grants no paid-tool approval.
4. Execute the attempt. Append its actual status: completed, unreadable, blocked
   or failed. Count retries, browser inspections and failures. Employer_search
   counts as a query and page. Use one ledger and process attempts in order. Stop
   at the bound. Never mark a timeout as a successful empty result.
5. When Hop 1 reveals relevant specialist portals or direct employer career hosts,
   run discover_opportunities.py action=expand within the remaining query/page budget
   to generate Hop-2 queries (`expanded_plan`), then preflight and execute Hop 2.
6. Inspect original employer content, its relationship to the ATS/portal and
   application route. A blank text reader can need the existing browser. Follow public
   pages only. Stop on login, CAPTCHA or security barriers. An unavailable-page statement
   can exclude a role. An internal posting deadline is not a public closure date.
7. Build the triage input with now, leads (tagging optional `discovery_channel`), and
   any inspected `discovered_portals`. Keep short factual excerpts and literal quotes.
   Include facts using {value,quote,status}. Triage preserves them; process_jobs.py
   validates and normalises them. Keep source relationship notes.
8. Pass triage.processing_batch unchanged into process_jobs.py with version=1,
   now and requirements. Never add, alter or remove processed jobs. Use
   mandatory_requirements for exact additional source constraints. Candidate
   declarations use the same strings. A declaration match does not authenticate a
   credential or establish legal work rights. Short excerpts may omit requirements.
9. Run finish_search.py with version=1, plan, optional expanded_plan, activity,
   triage, processed and paid_calls=0. It checks bounds, completed inspections (for
   both leads and discovered_portals), observation content, display donors, conflicts,
   field provenance, missing records, summary consistency and CSV rows. It cannot
   authenticate a caller's ledger or semantic extraction. Pass actual preceding script
   outputs. Managed acquisition uses the separate cost workflow; do not conceal paid
   activity in this public-only report path.
10. Deliver returned markdown, csv and JSON artifacts. CSV contains all processed
    jobs with eligibility labels. Markdown separates selected jobs, mismatches, and
    discovered niche portals. application_routes preserves email and source instructions.
    Do not invent form URLs for email-only roles. No message or application is sent.
11. For requested local storage, run local_state.py snapshot on selected jobs (and
    optional validated `portals`) plus user-supplied prior state. Save the result only
    in the user's private location. Unchanged jobs should produce no changes. Absence
    is not closure. Do not mark applied without the user's statement. No background
    schedule is created.
12. For application prep, interview prep, or sample summaries requested by the user,
    run `candidate_evidence.py` (`gap_map`, `review_draft`, `interview_brief`) and
    `local_state.py` (`career_summary`) offline using [application-and-interview.md](application-and-interview.md).

All scripts take bounded JSON stdin and return JSON stdout. Exit 2 means validation
failed. Retain the error, minimise sensitive data and correct only supported facts.
Keep source failures and rejected records visible. Do not fabricate an inspection,
quote, receipt or open status to complete a run.

Scripts use no sibling imports, network, credentials, subprocesses or file writes.
Use temporary copies and remove them after execution. The host saves authorised
result artifacts. Preflight and consistency checks use supplied data. They are not
signed execution proofs or an operating-system sandbox. A result does not establish
employer legitimacy, complete market coverage or a hiring outcome.
