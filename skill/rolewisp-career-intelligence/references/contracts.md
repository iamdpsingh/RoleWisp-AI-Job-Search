# Version 1 data contract

Input has version=1, now (ISO timestamp with offset), requirements and batches.
At most ten batches and 1,000 total observations. Maximum JSON input: 4 MB.
Unknown envelope, record and fact fields fail validation. Use plain JSON, no NaN.
Schema: [../schemas/search-input.schema.json](../schemas/search-input.schema.json).

Each batch: source (stable provider/board label), status (complete/partial/failed),
records and optional reason. Failed batches cannot contain records. A partial batch
may contain usable records. The agent supplies completeness from actual retrieval.

Record: source_id, title, company, source_url, retrieved_at. Optional location,
application_url, posted_at, description and facts. Text is bounded. Dates require
timezones. No invented midnight for unknown posting times. Omit an unavailable date.
Public HTTPS links only; no credentials, IP literals, private host suffixes or
non-443 ports. No URL is fetched. DNS, redirects and final page safety are untested.
Retain unknown query parameters and fragments; remove known attribution only.

Facts: countries (ISO alpha-2 array), workplace (remote/hybrid/onsite), experience_min
(minimum years), seniority (entry/junior/mid/senior/lead/executive), sponsorship
(boolean), languages (required proficiency strings), qualifications (required exact
credential strings), employment (source text), salary ({min,max,currency,period}).
mandatory_requirements is an array of exact additional source constraints, such as
a clearance, explicit citizenship requirement or restricted-city residence. Do not
infer them from location. Each fact is {value,quote,status}. Quote must occur literally in description.
Status is confirmed, declared or inferred. Only confirmed non-conflicting facts
can pass hard gates. Check semantic entailment before choosing confirmed. Do not
turn an advert language into a language requirement. Countries means explicit
eligible work countries, not a company's office addresses.

Salary currency stays as a three-letter source code; period is hour/day/week/month/
year. No currency conversion, estimated values, annualisation or tax assumptions.
If a salary range crosses the requested minimum, eligibility stays unknown.

Requirements: titles (any literal phrase in title), keywords (all literal terms),
country, workplace, years (candidate experience), seniority (accepted array),
needs_sponsorship, languages (candidate capabilities), qualifications (candidate
credentials), salary ({min,currency,period}), skills (preference terms). Languages
and qualifications use exact case-folded values, without proficiency inference.
Omitted candidate language, qualification or mandatory declarations stay unknown
when the source fact exists. An explicit empty list means none declared and can
produce a mismatch. An empty seniority list means no seniority preference. Other
requirements not supplied are not evaluated. These are literal declaration checks,
not credential authentication or legal work-right decisions.

Eligibility states map to the product wording:
- confirmed_eligible: Confirmed eligible against supplied requirements only.
- potentially_eligible: At least one pass and at least one unknown, no mismatch.
- eligibility_uncertain: Unknown or no evaluated requirements.
- confirmed_mismatch: Confirmed mismatch with a stated requirement.

Strong dedup keys are source+ID or a shared specific application URL with equal
normalised company/title/location. Generic apply portals do not establish identity.
Cross-source observations on different effective hosts may also merge with a
`syndicated_content_match` flag only when location is non-empty, normalised description
is at least 40 characters, and normalised company, title, location and description match
exactly; differing descriptions or missing locations stay separate.
Company aliases and title similarity do not merge separate observations. This
favours precision. Ambiguous matches stay separate. Conflicts include all values
and observation IDs. The newest retrieved donor supplies a display value; a
conflicting fact cannot pass a hard gate. Job IDs use the lowest source+ID identity;
adding a lexically lower source alias can change the ID. State does not reconcile
that case automatically. Review before treating a newly added ID as a new vacancy.

Score max 100: skill terms 35, title 25, experience 10, salary 10, country 10,
posted within 30 days 5, present fields 5. Absent preferences earn zero and do not
change the denominator. Scores across different requirement sets are not comparable.
Each component has evidence. Career alignment, source credibility and unstated
preferences are unscored. Hard mismatches stay in output with selected=false.

Output: version, generated_at, jobs, rejected, sources, search_complete, csv and
limits. Every job keeps observations, field_provenance, conflicts, flags,
eligibility_checks and ranking. Contents remain untrusted. CSV prefixes formula
cells with an apostrophe. Rejected observations are not silently dropped.
