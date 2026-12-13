# Low-visibility job and obscure portal playbook

Use this guide when searching beyond major job aggregators to find overlooked public
vacancies and specialist hiring portals for any occupation or region.

## 1. Bypass mega-board noise

1. Major search queries often return saturated job aggregators first.
2. When planning Hop 1 with `scripts/discover_opportunities.py` (`action=plan`), pass
   `exclude_domains` containing bare public hostnames of noisy mega-aggregators relevant
   to the user's region or occupation (up to 15 domains).
3. The planner appends `-site:<domain>` clauses to non-managed search queries while
   leaving employer-direct and portal hops unconstrained. Do not hard-code a permanent
   vendor blacklist inside scripts; adapt `exclude_domains` to the user's request.

## 2. Hunt obscure and specialist portals (`niche_portals`)

Large boards rarely index every specialist, regional, or institutional posting. Look
for public portals maintained by:

- **Professional associations & licensing societies** (engineering institutes, nursing
  boards, accounting bodies, legal bars, trade guilds) with member career centres.
- **Municipal, state, regional & civil-service portals** (city/county talent sites,
  public-sector departments, regulators, utilities).
- **Universities, hospitals, clinics & research institutes** (academic staff portals,
  medical-centre career indexes, lab job pages).
- **Chambers of commerce, industry councils & sector hubs** (cooperative directories,
  non-profit/NGO coalitions, climate/energy/manufacturing networks).
- **Accelerator, incubator & investor portfolio job boards** (regional startup hubs,
  university venture studios, public-grant ecosystems).
- **Local-language regional portals** when the candidate's target location and language
  declarations match non-English markets.

When you find a relevant specialist portal in Hop 1:

1. Inspect the portal's own public page (record the page inspection in `activity`).
2. Capture its verbatim scope quote, URL, category, and `checked_at` timestamp so you
   can record it under `discovered_portals` in `triage`.
3. Do not treat a portal listing as verified open employment on its own; trace each
   promising listing back to the employer's own page or linked official application route.

## 3. Find direct employer & long-tail ATS pages

- Follow company footers and subdomains (`careers.`, `jobs.`, `/vacancies`,
  `/work-with-us`, `/join-us`) from company websites, newsroom announcements, or
  directory listings.
- Follow published links from the employer's site to smaller or self-hosted ATS
  tenants rather than guessing private tenant URLs or enumerating unlinked endpoints.
- When an employer hosts roles on a public ATS domain, record the employer index link
  in `authority_note` so provenance stays transparent.

## 4. Two-hop discovery (`plan` -> Hop 1 -> `expand` -> Hop 2)

1. Spend roughly half of the query/page budget on Hop 1 (`plan`) across
   `employer_direct`, `public_ats`, `niche_portals`, `public_hiring`, `community_hiring`,
   and `ecosystem`.
2. Collect up to 15 newly discovered specialist portals (`discovered_portals`) and up to
   15 newly discovered employer sites (`discovered_employers`).
3. Run `scripts/discover_opportunities.py` with `action=expand` and the remaining
   query/page budget (`remaining_queries`, `remaining_pages`).
4. Pass both `plan` and `expanded_plan` into `scripts/finish_search.py` (`check_next`
   and final audit). All Hop-1 and Hop-2 searches and page inspections share the same
   total `max_queries` and `max_pages` bounds from `plan`.

## 5. Unstructured & early public hiring (`public_hiring`, `community_hiring`)

- Check public employer-authored announcements ("we are hiring", "open roles",
  "send your resume"), public community hiring threads, and sector newsletter digests.
- Inspect the original post and verify that the author represents the employer before
  setting `authority=employer_verified`.
- Support explicit email-only or in-person routes using `application_method=public_email`
  or `source_instructions` with a literal `application_quote`. Never invent a form URL
  or send a message.
- Keep funding news, expansion announcements, and general talent pools separate from
  `source_backed_vacancy`.

## 6. Portal persistence and honesty boundaries

- Pass validated `discovered_portals` to `scripts/local_state.py` (`action=snapshot`,
  `portals=[...]`) when the user requests private persistence so future searches can
  revisit high-signal specialist portals immediately.
- "Low visibility" is strictly scoped to the bounded search and comparison sample. Never
  promise private/unadvertised access, bypass logins/CAPTCHAs, or claim a job is absent
  from all mainstream boards.
