<!-- Written 2026-11-06 by the lead session from the study subagent's returned report (a harness rule stopped the subagent writing files). Content is the subagent's; V marks mean read through a summarising fetch tool. Not re-checked by the lead. -->
# Claim integrity: clean-room findings for KH-01 to KH-08

Written 2026-11-06 by an analysis subagent (web reading only; nothing cloned, installed or run). Subject: requirements KH-01 to KH-08 in `../../10-srs.md`. Implementation sessions are meant to work from this file alone.

## How to read this file

- **V** = read this session in the named source or official page. **C** = claimed by a source I did not open myself, or reached only through a search-result snippet. **U** = unknown or not established. Marks appear in square brackets after each statement.
- **Limit on every V:** pages were read through a fetch tool that passes the page to a small summarising model. A V here means "the fetch of that URL returned this", not "I read the raw bytes". GitHub file views were cut at roughly 49,000 characters, so long source files were seen only in part; where that matters it is said.
- No third-party code or text is reproduced. Short identifiers and numeric constants are quoted as facts.
- Tools 4 and 5 are IDEAS ONLY (non-commercial and copyleft licences); they appear as one-liners.
- Anything labelled **PROPOSAL** is my own design, not taken from a tool.
- Arithmetic I did myself (confidence intervals, rates derived from published counts) is marked **(computed)** and carries no V/C/U mark.

---

## 1. Per-target findings

### 1.1 RefChecker (markrussinovich/refchecker)

Licence
- MIT, copyright line names "RefChecker", 2025. [V] https://github.com/markrussinovich/refchecker/blob/main/LICENSE

What it checks
- Existence and bibliographic identity of references; it does not check whether a source supports the claim citing it. Its own paper says the scope is the citation layer only. [V] https://arxiv.org/html/2607.00738v2

Index order
- The paper's figure gives the lookup order as Semantic Scholar, OpenAlex, Crossref, DBLP, ACL Anthology. [V] same paper
- The source file for the combined checker shows a slightly longer chain: local database copies first, then Semantic Scholar API, OpenAlex, Crossref, OpenReview, DBLP, ACL Anthology; DataCite is a last resort and only when a DOI is present. [V] https://github.com/markrussinovich/refchecker/blob/main/src/refchecker/checkers/enhanced_hybrid_checker.py (file seen in part)
- References carrying an arXiv id are sent to an arXiv checker and Semantic Scholar in parallel, and arXiv's own record is treated as the authority. [V] same file
- A local Semantic Scholar miss skips the live call only when the local copy reports complete coverage. [V] same file
- USENIX Security items missing from the indexes are checked against the official programme pages with a 10-second crawl delay. [V] https://github.com/markrussinovich/refchecker (README)
- Inside the Semantic Scholar checker the order is: direct corpus-id URL, then DOI, then arXiv id (accepted only if the returned title is similar enough to the cited one), then exact-title match endpoint, then relevance search of up to 10 candidates, then a last search using first author plus a few title words. [V] https://github.com/markrussinovich/refchecker/blob/main/src/refchecker/checkers/semantic_scholar.py (seen in part)

Matching thresholds
- Settings file: overall similarity threshold 0.8; a title value of 0.8; an author value of 0.7; year tolerance 1 year. [V] https://github.com/markrussinovich/refchecker/blob/main/src/refchecker/config/settings.py
- The settings names for the title and author values read as "maximum" similarity; how each is applied in the comparison code was not visible. [U]
- The title-similarity algorithm itself (edit distance, token overlap or other) was beyond the visible part of the text utilities file. [U]
- Title normalisation before comparison: strip markup, fold accents, lowercase, drop leading labels such as "review:", remove all non-alphanumeric characters. [V] https://github.com/markrussinovich/refchecker/blob/main/src/refchecker/utils/text_utils.py (seen in part)
- README says formatting variants such as hyphenation differences are tolerated; a year off by one or a venue variant is treated as minor. [V] README
- arXiv versions: when a reference matches an older arXiv version better than the latest, the differences are downgraded from errors to warnings; this requires the title threshold and, when authors are given, author overlap of at least 0.6. [V] semantic_scholar.py
- Wrong-paper guard: a candidate from an index is rejected and the next index tried when (a) years differ by 5 or more and no surname is shared, (b) the cited title has 3 words or fewer and no surname is shared, (c) years differ by 2 or more, venue differs and no surname is shared, or (d) short cited title, title-length ratio 3.0 or more and venue differs. Matches anchored on DOI, arXiv id or PMID are exempt. [V] enhanced_hybrid_checker.py

Deterministic pre-filter (decides whether a reference goes to the web-search model)
- README version: escalate when the reference is unverified in all sources; when author overlap is below 60% (only for references with 3 or more authors); when a DOI or arXiv id resolves to a different paper; when a cited URL fails or points elsewhere. Minor year or venue differences alone do not escalate. [V] README and paper
- Source version adds detail: warning-only results are skipped; code, dataset and software citations are skipped and given UNLIKELY without a model call; parser artefacts (title equal to venue, ISBN-like title, publisher as author) are given UNCERTAIN without a model call; API or processing failures are excluded from escalation; a title shorter than 10 characters is not escalated. [V] https://github.com/markrussinovich/refchecker/blob/main/src/refchecker/core/hallucination_policy.py (seen in part)
- Author overlap is computed as matched cited authors divided by cited authors, over at most the first 10 cited authors, after removing "et al." markers and organisation names; with two or fewer cited authors a partial match yields no score at all. [V] same file
- Thresholds in that file: 60% for unverified references; 40% for verified ones in the code, while a comment and the docstring in the same file give 30% and 20%. The documentation and code disagree with each other. [V] same file
- A separate name-order check returns UNLIKELY when at least half the names match and at least one is a first/last swap. [V] same file

Verdict tiers
- Per-reference result types: error, warning, suggestion, unverified, hallucination flag. [V] README
- Hallucination verdicts LIKELY / UNCERTAIN / UNLIKELY. [V] README
- A candidate found by the web-search model is re-verified against the cited title, authors and year; if it matches, earlier errors can be cleared and the source is recorded as model-found. [V] README and paper
- The paper counts a reference as "likely hallucinated" only when LIKELY survives that re-verification and either nothing matched or the best match's author list differs substantially; UNCERTAIN is never counted. [V] paper
- The code path mapping a verdict to a final status was beyond the visible part of the policy file. [U]

Rate limits and failures
- Per-index concurrency caps: 2 for arXiv, DBLP, OpenReview, ACL; 3 for Semantic Scholar, Crossref, OpenAlex. [V] enhanced_hybrid_checker.py
- Retry: 1-second base delay, factor 1.5, cap 20 seconds; Semantic Scholar checker uses up to 3 retries and sleeps on HTTP 429. [V] enhanced_hybrid_checker.py, semantic_scholar.py
- Timeouts 30 seconds for search and DOI, 15 seconds for id and title-match lookups. [V] semantic_scholar.py
- On HTTP 401/403 the Semantic Scholar key is dropped once and the call retried anonymously. [V] semantic_scholar.py
- Failure is kept apart from absence: each checker's outcome is recorded as either "not found" or failed (throttled, timeout, server error, other), and the final message lists both groups. [V] enhanced_hybrid_checker.py
- No counter that permanently disables a failing index was seen. [V] same file (in the visible part)
- README states about 1 to 2 seconds per reference with a Semantic Scholar key and 5 to 10 without. [V] README
- Offline copies of the indexes are supported through local database files; Crossref offline population is not automated. [V] README

Evaluation
- The tool's own paper reports no precision, recall or false-positive rate and no size for its manual audit; it says most flags the authors checked by hand were not hallucinations, and names false positives as the primary limitation, with PDF extraction noise a leading cause and not-yet-indexed works near-certain false positives. [V] https://arxiv.org/html/2607.00738v2
- Scan cost: about 157 US dollars for 3,703 papers and 221,281 references (one venue-year), a small model for extraction and a small model with web search for the deep check; a larger deep-check model cut false positives at higher cost (no figures). [V] same paper
- Third-party evaluation: Badalova and Mayr, "Detecting Hallucinated and Suspicious Citations: What Current Tools Can and Cannot Do", arXiv:2607.22693 (v2, 28 July 2026). [V] https://arxiv.org/abs/2607.22693
- Test set: 104 references from three documents, 71 verified good, 33 problematic, hand-checked. [V] https://arxiv.org/html/2607.22693v2
- RefChecker: caught 32 of 33 problematic, missed 1, and flagged 36 of the 71 good references. [V] same
- (computed) RefChecker sensitivity 97%, false-alarm rate 51%.
- Other tools on the same set (caught / missed / good flagged): CheckIfExist 31 / 2 / 34; Hallucinator 29 / 4 / 28; HalluCiteChecker 18 / 15 / 20; HalRef 24 / 9 / 53. [V] same
- The evaluation attributes weaknesses across tools to reference-extraction errors, incomplete metadata, index coverage gaps and inconsistent results. [V] same
- The set is small and comes from three documents; rates should not be read as general. [V] (stated sizes; the caution is mine)

### 1.2 PaperQA2 (Future-House/paper-qa)

Licence
- Apache-2.0, copyright 2024 FutureHouse. [V] https://github.com/Future-House/paper-qa/blob/main/LICENSE

Retrieval
- Three phases: paper search, gather evidence, generate answer; an agent may call them in any order. [V] https://github.com/Future-House/paper-qa (README)
- Documents are cut into chunks of 5,000 characters with 250 overlap by default. [V] https://github.com/Future-House/paper-qa/blob/main/src/paperqa/settings.py
- The question is embedded and the nearest chunks fetched with a maximal-marginal-relevance search; default 10 chunks (`evidence_k`); the diversity setting defaults to 1.0, i.e. pure similarity. [V] settings.py and https://github.com/Future-House/paper-qa/blob/main/src/paperqa/docs.py

Scoring and cut-off
- Each retrieved chunk goes to a summarising model with the question and the chunk's citation; the model returns a short summary and an integer relevance score. [V] https://github.com/Future-House/paper-qa/blob/main/src/paperqa/core.py
- The JSON form of the prompt asks for a 0 to 10 score, with 0 and an empty summary when nothing is relevant; the plain-text form asks for 1 to 10 and "not applicable". [V] https://github.com/Future-House/paper-qa/blob/main/src/paperqa/prompts.py
- A chunk becomes evidence only if its score is above zero; the documented cut-off default is 1 (inclusive). The cut-off therefore removes only chunks the model called irrelevant; it is not a strict quality bar. [V] docs.py, settings.py
- At most 5 sources go into the answer by default (`answer_max_sources`). [V] settings.py
- Score parsing is defensive: it repairs fractions such as "8/10", stray text and malformed JSON; an unparseable reply gets one retry, then the chunk is dropped. No explicit clamp to the 0 to 10 range was seen. [V] core.py
- With no summarising model configured, a chunk passes through with a default score of 5. [V] core.py
- If no evidence survives, the answer model is not called and a fixed cannot-answer reply is returned. [V] docs.py

Binding a citation to a passage
- Each evidence item is an object holding the summary, the score, a copy of the source chunk and the chunk's parent document record, with a generated id. [V] https://github.com/Future-House/paper-qa/blob/main/src/paperqa/types.py (seen to about line 1000 of 1383)
- The answer model is told to cite only by the ids of the evidence items it was given, in parentheses at sentence ends; author-year citations are forbidden. [V] prompts.py
- After generation, ids in the answer are replaced by chunk names (example form: citation key plus a page range), a numbered reference list is built from the cited documents, and any id that matches no evidence item is removed from the formatted answer. [V] types.py; example form from README
- Chunk names carry page ranges because the PDF readers report page numbers; the code that composes the name was not in the visible text. [C] README statement only
- There is no step that goes back to the page and confirms the cited sentence is there; the binding is "this answer sentence used this chunk", made by the model. [V] (absence in docs.py, core.py, types.py as seen)

Metadata
- Clients exist for Crossref, Semantic Scholar, OpenAlex, Unpaywall, journal quality and retractions. [V] https://github.com/Future-House/paper-qa/tree/main/src/paperqa/clients
- Crossref client: title search takes only the top hit and accepts it when title similarity is at least 0.75; authors are added to the query as a hint but not checked afterwards; a DOI lookup requires the returned DOI to match exactly; 10-second default timeout. [V] https://github.com/Future-House/paper-qa/blob/main/src/paperqa/clients/crossref.py
- Semantic Scholar client: title-match endpoint; an exact title is accepted outright; otherwise it needs title similarity of at least 0.75 and a loose author check (one position-aligned surname agreeing is enough); with no authors supplied only an exact title passes. [V] https://github.com/Future-House/paper-qa/blob/main/src/paperqa/clients/semantic_scholar.py
- Crossref contact address: taken from an environment variable; when unset the code warns once and sends a built-in placeholder address. [V] crossref.py
- A lookup that fails for any reason (HTTP error, bad JSON, empty list, low similarity) raises the same not-found error, so failure and absence are not separated at this layer. [V] crossref.py

Retraction check
- A local CSV of retractions is downloaded once and by default never refreshed (cache window set to never expire). [V] https://github.com/Future-House/paper-qa/blob/main/src/paperqa/clients/retractions.py
- Rows whose nature is "Retraction" contribute both the notice DOI and the original paper's DOI to a set; a document is marked retracted when its DOI is in the set. A document without a DOI is skipped. [V] same file
- If the set is empty the code raises an error rather than reporting "not retracted". [V] same file
- The exact download address of the CSV sits in the Crossref helper and was not seen. [U]

Models
- README advises large models and says 7B models perform poorly. [V] README

### 1.3 CiteScan (aivolcano/CiteScan) and CheckIfExist (arXiv:2602.15871)

CiteScan
- MIT, copyright 2026. [V] https://github.com/aivolcano/CiteScan/blob/main/LICENSE
- Sources: arXiv, Crossref, DBLP, Semantic Scholar, OpenAlex, and Google Scholar by scraping; README says "priority order" without giving it. [V] https://github.com/aivolcano/CiteScan
- The priority order itself. [U]
- Title rule: a similarity ratio, and for titles under 100 characters also an edit-distance similarity, taking the lower; a title matches only at 0.99 or above. [V] https://github.com/aivolcano/CiteScan/blob/main/src/analyzers/metadata_comparator.py
- Author rule: surnames paired one to one, score is matched pairs over the union of both lists (Jaccard); match at 0.5 or above. [V] same file
- Year rule: exact string equality, no tolerance; a missing year raises no issue. [V] same file
- Venue is not compared in that file. [V] same file
- A reference "matches" when title and authors both pass; year does not affect it. Confidence is 0.5 title + 0.3 authors + 0.2 year factor (1.0 same, 0.5 different). [V] same file
- Crossref fetcher: 1-second spacing between calls, 30-second timeout, no retries; every error (network, HTTP status, empty list, malformed record) returns nothing to the caller, so an unreachable index looks like "no such paper" at this layer. [V] https://github.com/aivolcano/CiteScan/blob/main/src/fetchers/crossref_fetcher.py
- That fetcher ships with a contact address hard-coded as a default and sends it in the User-Agent header. [V] same file
- README lists its own false-positive causes: truncated author lists, abbreviated venues, preprint versus published year, non-academic sources. [V] README
- No accuracy, false-positive or false-negative numbers are given. [V] README
- README says claim-to-paper relevance is checked with rule-based algorithms; the config has the relevance check switched off by default. [V] README and https://github.com/aivolcano/CiteScan/blob/main/config.yaml
- How that relevance check works. [U]

CheckIfExist paper (Abbonato, arXiv:2602.15871, 27 Jan 2026)
- A web tool checking references against Crossref, Semantic Scholar and OpenAlex; MIT per its availability statement. [V] https://arxiv.org/abs/2602.15871 and https://arxiv.org/html/2602.15871v1
- Cascade: Crossref first (top 3 candidates); Semantic Scholar if Crossref returns none; if the best score is below 70 or any issue is found, Semantic Scholar and OpenAlex are both queried to cross-check. [V] html
- Title similarity: one minus edit distance over the longer length, after lowercasing and stripping non-alphanumerics. Author similarity: share of family names found. [V] html
- Constants: "exists" when best score is above 50; title condition at 80; author condition at 90; fallback trigger at 70; +10 bonus when at least 2 authors are confirmed across sources; penalties of 20 for title or author mismatch and 10 to 20 for venue or each suspected fake author. [V] html
- The paper says these were "empirically calibrated" and gives no data. [V] html
- Batch mode waits 800 ms between entries. [V] html
- The paper reports no evaluation: no dataset, accuracy or error rates. [V] html
- Independent result (same evaluation as 1.1): caught 31 of 33, flagged 34 of 71 good references; its "partial match" label is undefined. [V] https://arxiv.org/html/2607.22693v2
- (computed) CheckIfExist sensitivity 94%, false-alarm rate 48%.

### 1.4 Academic Research Skills (Imbad0202) — IDEAS ONLY

- Licence CC BY-NC 4.0. [V] https://github.com/Imbad0202/academic-research-skills/blob/main/LICENSE
- README version v3.24.2 dated 2026-11-06. [V] https://github.com/Imbad0202/academic-research-skills
- Idea: an existence gate that is deterministic and consults four indexes before any model judgement. [V] README
- Which four indexes, the match rule and the behaviour on lookup failure. [U] (README does not say; changelog page would not render)
- Idea: every citation carries a locator anchor so a later audit can go to the exact place in the source. [V] README
- Idea: a citation with no anchor is itself a blocking finding when the audit is on. [V] README
- Idea: the claim audit is opt-in, fetches the source at the anchor and judges support, with distinct finding classes for unsupported claim, fabricated reference, missing anchor and violated constraint. [V] README
- Calibration, per its own README: a runner measures a reviewer's miss rate and false-alarm rate against a gold set the user supplies; the shipped example is a 25-item synthetic set with targets of miss rate under 0.15 and false-alarm rate under 0.10; the shipped test uses a stub judge that returns the gold labels, so it tests the tooling and not a judge; no live-judge result is recorded and live reviews are labelled not calibrated. [V] README
- README reports false-claim rates of 1.5% to 12.9% in panel output from a pre-release audit of 805 claims. [V] README
- README says its integrity checks are sampled or model-mediated and do not establish that procedures were performed, data are authentic or results reproduce; a consistently reported fabrication can pass. [V] README
- README says Windows behaviour is untested. [V] README

### 1.5 llm-for-zotero (yilewang) — IDEAS ONLY

- Licence AGPL-3.0. [V] https://github.com/yilewang/llm-for-zotero/blob/main/LICENSE
- Idea: a citation in generated text is a link that opens the source at the passage or page. [V] https://github.com/yilewang/llm-for-zotero
- Idea: a citation's label stays cautious until the page location has been verified. [V] README
- What the label says before and after verification. [U]
- Idea: citations are held as protected placeholders through an edit, and an edit that would lose one is refused unless deletion was asked for. [V] README
- Idea: library writes need confirmation and can be undone step by step. [V] README

### 1.6 Public APIs (official documentation)

Crossref REST API
- No sign-up. Three pools: public (no identification), polite (a contact address given in a `mailto` query parameter or in the agent header), plus (paid key). [V] https://www.crossref.org/documentation/retrieve-metadata/rest-api/access-and-authentication/
- Limits since 1 December 2025: public pool 5 requests per second for single records and 1 per second for list queries, concurrency 1; polite pool 10 per second for single DOI records and 3 per second for list queries, concurrency 3. [V] https://crossref.org/blog/announcing-changes-to-rest-api-rate-limits/ (post dated 5 Nov 2025)
- Plus pool 150 with no concurrency cap. [V] access-and-authentication page (interval not stated there)
- Over the limit returns HTTP 429; manual blocks return 403. Response headers report the limit, interval and concurrency limit. [V] access-and-authentication page
- Etiquette: cache, do not repeat identical requests, identify yourself, watch response times and back off, finish earlier requests before sending new ones. [V] same page
- Metadata: the documentation says almost none of it is subject to copyright and it may be used for any purpose; some abstracts may be copyrighted. [V] https://www.crossref.org/documentation/retrieve-metadata/rest-api/
- `select` narrows returned fields; `rows` defaults to 20, maximum 1000; cursors for deep paging. [V] https://www.crossref.org/documentation/retrieve-metadata/rest-api/tips-for-using-the-crossref-rest-api/
- A free-text bibliographic query parameter exists for matching a whole reference string. [C] (known from general use; not on the pages opened)
- Field names for title, authors, issued date, container title, volume, pages, type. [C] (as mapped by the two tools read above; the Swagger page was not opened)

Retraction Watch data via Crossref
- Retractions appear in a work record's `update-to` field; entries from Retraction Watch carry a source value distinguishing them from publisher-supplied notices; a filter on update type lists retractions. [V] https://www.crossref.org/documentation/retrieve-metadata/retraction-watch/
- The full dataset is a CSV in a public git repository, updated every working day; 20 columns including the original paper's DOI, the notice's DOI, retraction nature, reason and dates. [V] same page
- The page gives no per-DOI recipe; the natural check is to read the update fields on the work's record, or look the DOI up in the CSV. [V] (absence), inference mine
- Dataset licence. [U] (page states only the site's own licence)

OpenAlex
- Current rate-limit page (last updated 3 November 2026): 10 requests per second with no key, 30 with a free key, 50 on an annual plan; a daily budget measured in US dollars (a free account gets 1 dollar a day; a free key gives ten times the keyless budget); exceeding either returns HTTP 429 with a retry-after header; usage headers are returned. [V] https://help.openalex.org/how-to-use-the-api/rate-limits-and-authentication
- That page does not mention a polite pool or a `mailto` parameter. Tools and older guides that send a contact address to OpenAlex for better treatment are describing an earlier policy. [V] same page (absence)
- No key is needed for basic queries; paging past the first page with cursors needs a free key. [V] same page
- Work record fields useful here: title, authorships, publication year and date, DOI, other ids, primary location and source, volume/issue/first and last page, type, `is_retracted`, open-access status and best open location. [V] https://help.openalex.org/api-entities/works/work-object
- `is_retracted` is stated to come from the Retraction Watch database; the matching method is not described. [V] same page
- One work can have several DOIs (preprint and published); the record shows one canonical DOI. [V] same page
- Data licence. [U] (not stated on the pages opened)

Semantic Scholar Graph API
- Endpoints: paper by id (prefixes for DOI, arXiv, PubMed, corpus id, URL and others), relevance search (at most 100 per page, 1,000 results), bulk search, a title-match endpoint that returns the single closest title or a 404, and a batch endpoint taking up to 500 ids. [V] https://api.semanticscholar.org/graph/v1/swagger.json (first 100,000 characters read)
- Paper fields include title, authors, year, venue, publication venue, external ids, publication types and date, journal, open-access PDF, abstract. [V] same
- Unauthenticated calls share one pool of 1,000 requests per second across all users and may be throttled; a new key starts at 1 request per second on all endpoints. [V] https://www.semanticscholar.org/product/api
- Licence agreement: non-transferable licence; attribution to Semantic Scholar required in published material; no redistribution or resale of the API; rate limits must not be exceeded or circumvented; access can be ended at any time; underlying data carry their own licences, some non-commercial. [V] https://www.semanticscholar.org/product/api/license
- No retraction field was seen in the paper schema. [V] swagger (in the part read)

Unpaywall
- The official documentation pages returned no content to the fetch tool. [U]
- A search snippet of the official API page says: version 2 only; a DOI lookup endpoint; every request must carry an email parameter; users are asked to stay within 100,000 calls a day. [C] https://unpaywall.org/api/v2 (snippet only)
- The old support address for the documentation now redirects to the OpenAlex help centre. [V] redirect observed from support.unpaywall.org
- OpenAlex work records already carry open-access status and a best open location, which may make a separate Unpaywall call unnecessary. [V] work-object page; the inference is mine

Contact-address ("mailto") summary, as a design question and nothing more
- Crossref: optional; gives the faster polite pool. Unpaywall: reported as required. OpenAlex: no longer part of its documented scheme. Semantic Scholar: uses a key, not an address. (Marks as given on the lines above.)
- Two of the tools read ship a fallback address in code (a placeholder in one, a real-looking default in the other). An implementation must not do that. The owner's address must not be used or proposed here; see open questions.

### 1.7 Research literature on "does the cited source support the claim"

Each entry: what was measured; how well an automated judge did; identifier opened.

1. Gao, Yen, Yu, Chen, "Enabling Large Language Models to Generate Text with Citations" (ALCE). arXiv:2305.14627. [V] abstract page and ar5iv body
   - Citation recall: a statement scores 1 only if it has a citation and the cited passages together entail it. Citation precision: a citation scores 1 unless it cannot support the statement alone and the others suffice without it. [V]
   - Judge: an entailment model (11B parameters, tuned on inference datasets). [V]
   - Against human labels on 100 samples from each of two datasets: agreement 85.1% for recall (kappa 0.698) and 77.6% for precision (kappa 0.525). [V]
   - Stated weakness: the judge cannot detect partial support. [V]
   - Finding about systems: the best models lacked complete citation support about half the time on the hardest dataset. [V]
2. Liu, Zhang, Liang, "Evaluating Verifiability in Generative Search Engines". arXiv:2304.09848. [V] abstract only
   - Human audit of four commercial systems: 51.5% of sentences fully supported by their citations; 74.5% of citations supported their sentence. [V]
   - No automated judge is assessed in the abstract. [V]
3. Li, Yue, Liao, Sun, "AttributionBench: How Hard is Automatic Attribution Evaluation?". arXiv:2402.15089. [V] abstract and html body
   - Seven existing datasets recast as one binary task (attributable or not; "partially supported" counts as not); 13,322 training, 1,610 in-distribution test, 1,686 out-of-distribution test items. [V]
   - Macro-F1: best zero-shot large model 73.3 in-distribution and 78.9 out; fine-tuned large model 77.7 and 81.9; fine-tuned small models 73.8 (770M parameters) to 78.5 (11B) in-distribution, up to 84.2 out-of-distribution. [V]
   - Error analysis of 321 misses: 66.0% from insensitivity to fine-grained information; about 26.8% from the judge seeing less than the human annotator saw; 11.2% label problems. [V]
4. Yue, Wang, Chen, Zhang, Su, Sun, "Automatic Evaluation of Attribution by Large Language Models". arXiv:2305.06311. [V] abstract and ar5iv body
   - Three labels: attributable, extrapolatory (source lacks the information), contradictory. [V]
   - Hand-labelled test set of 242 items from a live search system; simulated set of about 4,000. [V]
   - Hand-labelled set, overall F1: best large model zero-shot 85.1; a mid-size hosted model 55.0; an untuned 7B open model 34.3; an untuned 13B open model 41.4. [V]
   - Fine-tuned small models: best 75.2 on the hand-labelled set (3B parameters); a 330M model reached 65.0 on the simulated set. [V]
   - The contradictory class is much the hardest (best zero-shot F1 45.0 on the hand-labelled set). [V]
   - Failure causes for the best model: fine-grained details such as numbers and dates (30.6%), misreading the label definitions (22.2%), symbolic operations (13.9%). [V]
5. Wadden et al., "Fact or Fiction: Verifying Scientific Claims" (SciFact). arXiv:2004.14974. [V] abstract and ar5iv body
   - 1,409 expert-written claims against 5,183 abstracts; labels supports (556), refutes (337), no information (516); rationale sentences annotated. [V]
   - Claims were rewritten from citation sentences without seeing the cited abstract; refuting claims were written by hand as negations avoiding obvious cue words. [V]
   - Human agreement on 232 re-annotated pairs: kappa 0.75 for the label, 0.71 for which sentences are the rationale. [V]
   - Baseline: about 82% label accuracy when handed the correct rationale sentences; F1 around 46 to 47 when it must also find the abstract and sentences. [V]
6. Tang, Laban, Durrett, "MiniCheck: Efficient Fact-Checking of LLMs on Grounding Documents". arXiv:2404.10774. [V] abstract and html body (first 100,000 characters)
   - Benchmark of 10 existing datasets, about 13,000 test items, binary supported or not, scored by balanced accuracy with a fixed threshold and no per-dataset tuning. [V]
   - Balanced accuracy: large hosted model 75.3; purpose-trained 770M model 74.7; purpose-trained 355M models 72.6 to 72.7; an earlier alignment scorer 70.4; a mid-size hosted model 69.6. [V]
   - Cost about 400 times lower for the small model. [V]
   - Splitting a claim into atomic parts did not reliably help and multiplied cost 2 to 4 times. [V]
   - Limits: no indication of which span failed; mostly single-document; English only. [V]
7. Wu et al., "How well do LLMs cite relevant medical references?" (SourceCheckup). arXiv:2402.02008. [V] abstract and html body
   - Judge sees the statement and the downloaded source text and answers found or not found. [V]
   - Against three physicians on 284 statement-source pairs: judge matched the majority 88.0%; the physicians agreed with each other 85.2% on average (pairs 88%, 83%, 85%). [V]
   - Finding about systems: between about half and nine tenths of responses were not fully supported by their sources. [V]
8. Sadeghi et al., "DeepSciVerify: Verifying Scientific Claim–Citation Alignment via LLM-Driven Evidence Escalation". arXiv:2605.27710. [V] html body
   - 656 citation sentences derived from SciFact (251 supports, 225 contradicts, 180 not enough information); test split of 91. [V]
   - Abstract first, full text only when the abstract verdict is "not enough information"; full text chunked, top 2 chunks by embedding similarity (threshold 0.5) passed to a second judge. [V]
   - Three-class micro-F1: single large models 74.4 to 82.4; the two-stage pipeline 86.7; two-class (support or not) 86.5 to 93.2. [V]
   - On the larger development portion, models differed sharply in bias: one sent about a third of true "supports" to "not enough information"; another sent about a third of true "not enough information" to "supports". [V]
   - Full text could be fetched for 80.8% of papers; the full-text stage turned 7 test items wrong. No small or local models were tested; no human agreement reported. [V]

Supporting, not counted among the eight
- Jergas and Baethge, "Quotation accuracy in medical journal articles", DOI 10.7717/peerj.1364: 28 studies; pooled quotation error rate 25.4% (95% CI 19.5 to 32.4), of which major errors (source does not support the claim at all) 11.9% and minor 11.5%. This is the base rate in human-written, peer-reviewed text. [V] https://pmc.ncbi.nlm.nih.gov/articles/PMC4627914
- A 2025 update by the same authors (46 studies, about 32,000 quotations) found no improvement over time. [C] search snippet
- Bohnet et al., "Attributed Question Answering", arXiv:2212.08037: human judgement as gold, an automatic metric found correlated enough for development; no figures in the abstract. [V] abstract only
- Shi et al., "CiteAudit", arXiv:2602.23452: existence and metadata only (not claim support); 9,442 references. Open-weight chat models asked to judge existence unaided scored F1 0.14 to 0.26 on real-world errors; large hosted models flagged a quarter to a half of real references as fake on that set; a pipeline that looks references up scored F1 0.838. [V] https://arxiv.org/html/2602.23452
- (computed, by the fetch summariser from the paper's confusion tables) false-alarm rates quoted for CiteAudit are derived, not printed in the paper.

---

## 2. Comparison table: matching rules and thresholds

All rows [V] from the sources named in section 1 unless a cell says otherwise.

| Rule | RefChecker | PaperQA2 (metadata clients) | CiteScan | CheckIfExist |
| :-- | :-- | :-- | :-- | :-- |
| Indexes | Semantic Scholar, OpenAlex, Crossref, OpenReview, DBLP, ACL; arXiv; DataCite last | Crossref, Semantic Scholar, OpenAlex, Unpaywall, journal quality, retractions | arXiv, Crossref, DBLP, Semantic Scholar, OpenAlex, scraped Google Scholar | Crossref, Semantic Scholar, OpenAlex |
| Order | local copy, then the list above in order; first acceptable match wins; wrong-paper guard moves on | per client; all clients queried and merged | "priority order", not stated [U] | Crossref first; others on empty result, score under 70, or any issue |
| Identifier first? | yes: corpus id, DOI, arXiv id before title | yes: DOI lookup requires exact DOI | DOI lookup exists; precedence [U] | not stated [U] |
| Title similarity | config value 0.8; algorithm not seen [U] | 0.75; exact title bypasses author check | 0.99 (lower of two measures for short titles) | 80 of 100, normalised edit distance |
| Title normalisation | strip markup, fold accents, lowercase, drop non-alphanumerics | not seen [U] | "normalised", detail not seen [U] | lowercase, drop non-alphanumerics |
| Authors | overlap = matched / cited; escalate under 60% (3+ authors, unverified) or 40% (verified) | one aligned surname agreeing is enough | Jaccard over surnames, pass at 0.5 | share of family names; condition at 90 |
| Year | tolerance 1; off-by-one is a warning | not compared | exact match, no tolerance | averaged into score; rule not stated [U] |
| Venue | variation is minor; used in wrong-paper guard | not compared | not compared in comparator | averaged; 10 to 20 point penalty |
| "Exists" decision | found by any index and passes guard; else unverified, then web-search model | found if any client returns a record passing its threshold | title and authors both pass | best score above 50 |
| Failure vs not found | separated and reported | merged into one not-found error | merged (errors return nothing) | not stated [U] |
| Rate handling | per-index concurrency 2 or 3; backoff 1 s x 1.5, cap 20 s; 3 retries | 10 s timeout; retries on flaky SSL; key headers | 1 s spacing; 30 s timeout; no retry | 800 ms between entries |
| Verdict labels | error / warning / suggestion / unverified; LIKELY / UNCERTAIN / UNLIKELY | none (metadata fill only) | verified / issues list / confidence | verified / partial match / issues; "exists" flag |
| Measured error rates | third party: 32 of 33 caught, 36 of 71 good flagged | none found [U] | none published | third party: 31 of 33 caught, 34 of 71 good flagged |

Reading of the table (mine): the strictest rules (0.99 title, exact year) and the loosest (one surname, 0.75 title, top hit only) both exist in shipped tools, and the only independent measurement shows that tools tuned to miss nothing flag about half of good references. None of the four publishes a threshold that was set on labelled data.

---

## 3. What a calibrated claim-support check needs

What the literature measures
- Labels. Three-way schemes are standard: supports / contradicts-or-refutes / not enough information (SciFact, AttrScore, DeepSciVerify). Benchmarks that collapse to two classes put "partially supported" on the negative side (AttributionBench, MiniCheck). [V] section 1.7
- The owner's planted case, a claim that overstates its source, is the "partially supported" or "extrapolatory" class. It is the class automated judges handle worst: the entailment judge in ALCE cannot detect partial support, and fine-grained details are the leading cause of judge error in two separate error analyses (66.0% and 30.6%). [V] section 1.7
- Human agreement. Kappa 0.75 on labels among trained annotators (SciFact); 85.2% raw agreement among physicians (SourceCheckup); kappa 0.525 to 0.698 between an automated judge and humans (ALCE). A judge cannot be shown to be better than about 85 to 90% agreement, because the humans it is scored against agree with each other at about that level. [V] section 1.7; the ceiling inference is mine
- Judge accuracy to expect. Binary support, best available judges: about 75% balanced accuracy on mixed benchmarks, 78 to 84 macro-F1 after fine-tuning, 85 to 93 on cleaner scientific two-class data, 88% agreement with experts in one medical study. Three-class: 74 to 87 micro-F1. [V] section 1.7
- Label noise exists in the benchmarks themselves (11.2% of analysed misses were label problems). [V] section 1.7

What a calibration set must contain (PROPOSAL)
- Unit: one claim sentence from a draft, one passage from the cited source (the text of the cited page plus one page either side), one human label.
- Labels: SUPPORTS, DOES NOT, CANNOT TELL, plus a second field for the reason when not SUPPORTS: OVERSTATES (hedge or scope changed), WRONG NUMBER, WRONG DIRECTION, NOT IN PASSAGE, DIFFERENT SUBJECT. The reason field lets sensitivity be printed per error type.
- Source of items: the owner's own field and his own library, because the published benchmarks are biomedical, news and web text and their rates will not transfer. [U] whether they transfer; none of the papers tests humanities or social-science prose
- Two labellers, or the owner labelling twice a week apart, on at least a quarter of the items, with agreement reported. If the owner disagrees with himself on an item, the item is CANNOT TELL by definition.
- Negatives must be realistic. Hand-written near-misses (the SciFact method: change direction or strength without cue words) are better than machine negation; DeepSciVerify's machine-negated contradictions are easier than real overstatement. [V] construction methods; the judgement is mine

How to measure
- Sensitivity = of the pairs a human labelled not-SUPPORTS, the share the judge also flagged (DOES NOT or CANNOT TELL). False-alarm rate = of the pairs labelled SUPPORTS, the share the judge flagged. Report both with the counts and a 95% interval, and report sensitivity separately for OVERSTATES.
- Abstentions are reported as their own rate, never folded into either number.
- Fixed threshold chosen once on a development half; the printed numbers come from the held-out half (MiniCheck's practice of a fixed, untuned threshold is the model to follow). [V] practice; adoption is PROPOSAL
- The calibration run is repeated whenever the model, prompt, passage window or text extractor changes, and its date and configuration hash are printed with every result.

Set size
- (computed) Wilson 95% intervals: 8 caught of 10 gives 49% to 94%; 16 of 20 gives 58% to 92%; 80 of 100 gives 71% to 87%. 2 false alarms in 10 gives 6% to 51%.
- KH-04's minimum of 40 pairs (about 20 positive, 20 negative) can therefore only distinguish "roughly works" from "does not work". The owner's proposed bar of "8 of 10" cannot separate a 50% judge from a 90% one.
- PROPOSAL: start at 40 to prove the machinery, state the interval every time, and grow to about 100 positive and 100 negative pairs (with at least 40 OVERSTATES) before the numbers are used to let anything through a gate. Compare ARS's shipped example of 25 synthetic items with targets of 0.15 miss and 0.10 false alarm: those targets cannot be demonstrated on 25 items. [V] ARS figures; the inference is computed

---

## 4. PROPOSAL: design for KH-02, KH-03 and KH-04

Everything in this section is my own design. D = deterministic step (no model). M = needs a model. H = human.

### KH-02: existence and metadata (all D, no model at any point)

1. D. Parse each bibliography entry from the reference manager's structured record, never from PDF text. (Extraction noise is the leading cause of false flags in the tools studied.)
2. D. Normalise: fold accents, lowercase, strip markup and punctuation for titles; surnames only for authors; four-digit year; DOI lowercased with any URL prefix removed.
3. D. If a DOI is present, look it up directly in index A and index B. A DOI that resolves to a record whose title does not match is its own finding (DOI POINTS ELSEWHERE), not a pass.
4. D. If no DOI, or the DOI fails to resolve, search by title in index A and index B, take the top few candidates, and score each on title, surnames and year.
5. D. Compare field by field and emit one reason code per difference: NOT FOUND, TITLE DIFFERS, AUTHOR DIFFERS (which names), YEAR DIFFERS (cited, found), VENUE DIFFERS, DOI POINTS ELSEWHERE.
6. D. Year rule: any difference is reported. A difference of exactly one year where the index shows both an earlier online or preprint date and a later print date is reported as YEAR VARIANT (information); every other difference is WRONG YEAR. This keeps the KH-02 planted wrong year detectable while not flagging the commonest benign case.
7. D. Author rule: compare surname sets in order; report missing, extra and reordered names separately. A truncated cited list ("et al.") is compared only over the names given.
8. D. Verdict per citation: CONFIRMED (both indexes found it and no field differs), CONFIRMED WITH DIFFERENCES (found, reason codes attached), SINGLE INDEX ONLY (one found it, the other answered "none"), NOT FOUND (both answered "none"), UNCHECKED (any index failed to answer; cause recorded). A failure never becomes NOT FOUND and never becomes CONFIRMED (KH-05).
9. D. Metadata shown to the owner or written to the ledger is copied from the index response, with the index name and retrieval date.
10. D. Retraction (KH-06): for every item with a DOI, read the update fields on the Crossref record and the retraction flag on the OpenAlex record; optionally check a dated local copy of the Retraction Watch CSV. Record which sources were consulted and the date of the data. "No DOI" is reported as RETRACTION NOT CHECKABLE, not as clean.
11. D. Politeness: one request at a time per index, spacing set from the documented public limits, cache every response on disk keyed by query, back off on 429 using the server's retry hint, and stop after a fixed number of attempts with UNCHECKED.
12. H. Items NOT FOUND or SINGLE INDEX ONLY go to the owner by name. No web-search model is used to "rescue" them in the first version; books, chapters, reports and older humanities sources are expected to be missing from these indexes, and the tool must say "not in these indexes", which is not the same as "invented".

Starting thresholds (to be fixed on the fixture, not trusted as given): title accept at 0.90 normalised similarity; 0.75 to 0.90 is POSSIBLE MATCH and shown to the owner; below 0.75 is no match. Rationale: the shipped tools span 0.75 to 0.99, the 0.99 tool reports its own false flags, and the 0.75 tools accept wrong papers unless an author check backs them.

Choice of two indexes: Crossref and OpenAlex are the natural pair (no account needed for basic use, both carry retraction information). Semantic Scholar is a third option where its licence terms are acceptable. This is a judgement, open to the owner.

### KH-03: locator check against the library copy (D, with one optional M step)

1. D. Resolve the cited source to the library file and to its page-text layer. No text layer means LOCATOR NOT CHECKABLE (request OCR), not a pass.
2. D. Build the page map: printed page labels to PDF page index. Journal articles start at page 213, books have roman front matter; a locator of "p. 214" is a printed label. If labels cannot be read from the file, derive the offset from the record's first-page field and say so; if neither works, check by PDF index and mark the result LOW CONFIDENCE.
3. D. Page exists: the cited page or range lies within the source's page range. Outside it is PAGE OUT OF RANGE.
4. D. Quoted text: normalise both sides (hyphenation at line ends, ligatures, quotation marks, whitespace, case) and search the cited page, then one page either side, then the whole document. Outcomes: QUOTE ON PAGE; QUOTE NEARBY (page given); QUOTE ELSEWHERE (page given, so WRONG PAGE); QUOTE NOT FOUND. Near-exact matching with a small edit allowance; any difference in wording is shown as a diff (a quotation that differs from the source is a finding in itself).
5. D. Paraphrase: rank the sentences of the cited page and its neighbours against the claim by word overlap on content words, numbers and names. If nothing on those pages shares the claim's key terms, numbers or names, report NO MATCHING PASSAGE ON PAGE and run the same ranking over the whole document to offer where it might be.
6. M (optional). Meaning-based ranking with a local embedding model, used only to suggest candidate passages when step 5 finds nothing. It never produces a verdict.
7. D. Output per citation: the located passage (page, character span, text), the outcome code, and the method used. The passage span is stored in the ledger so the owner can jump to it and so KH-04 judges exactly that text.

### KH-04: claim-support judgement (M, wrapped in D checks)

1. D. Input is one claim sentence and the passage located by KH-03 (cited page plus one either side). No located passage means CANNOT TELL with cause NO PASSAGE; the judge is not called.
2. D. Pre-checks that need no model and catch the commonest fine-grained errors: every number, percentage, date and proper name in the claim is searched for in the passage; hedging and strength words are extracted from both sides from a fixed list (for example "suggests", "may", "is associated with" against "shows", "proves", "causes") and scope words likewise ("some", "in this sample" against "all", "generally"). Differences are attached as findings (NUMBER NOT IN PASSAGE, STRENGTH RAISED, SCOPE WIDENED). These findings stand on their own and are shown whatever the model says.
3. M. The judge is asked one question about one pair and must return one of SUPPORTS / DOES NOT / CANNOT TELL plus the sentence of the passage it relied on. A returned sentence that is not found verbatim in the passage voids the verdict (CANNOT TELL, cause JUDGE CITED TEXT NOT IN PASSAGE). This is a D check on an M output.
4. D. Combination rule: SUPPORTS is recorded only when the judge says SUPPORTS, its quoted sentence is real, and no pre-check finding is open. Any disagreement between the pre-checks and the judge is CANNOT TELL and goes to the owner.
5. D. Calibration gate: before the run, the same judge configuration is run on the calibration set. Sensitivity (overall and for OVERSTATES), false-alarm rate, abstention rate, counts, intervals, set size, date and configuration hash are printed at the top of the report. If sensitivity is under the owner's threshold, or the calibration set is missing or older than the current configuration, the judge's SUPPORTS verdicts are not written; every claim stays UNCHECKED and the report says why. The pre-check findings from step 2 are still reported.
6. D. A judge error, time-out or malformed reply is CANNOT TELL with the cause; never SUPPORTS.
7. H. DOES NOT and CANNOT TELL are listed for the owner with the claim, the passage and the reason; the owner's ruling is stored and, with his consent, added to the calibration set.

### What a small local model can and cannot do, on the evidence

- Cannot: decide whether a reference exists. Open-weight chat models asked directly scored F1 0.14 to 0.26 on real-world citation errors; existence must be an index lookup. [V] CiteAudit
- Cannot (untuned, general chat model of 7B to 13B): three-way support judgement. Overall F1 34 to 41, with near-zero scores on the contradictory and extrapolatory classes. [V] AttrScore
- Cannot be assumed: following long multi-step instructions; one tool's own documentation says 7B models perform poorly in its pipeline. [V] PaperQA2 README
- Can: binary supported / not supported on a short passage, when the model is one trained for exactly that task. Models of 355M to 770M parameters scored 72.6 to 74.7 balanced accuracy against 75.3 for a large hosted model; fine-tuned 770M to 3B models reached 73.8 to 77.7 macro-F1 in-distribution. [V] MiniCheck, AttributionBench
- Can, but with a known blind spot: the errors all judges make most are fine-grained (numbers, dates, strength of wording). That is why step 2 of KH-04 handles those deterministically instead of leaving them to the model. [V] error analyses; the design response is mine
- Not established: how any of these models do on humanities or social-science prose, on book-length sources, or on overstatement specifically. No paper read measures it. [U]
- Not established: whether a current local general model of 20B to 70B does materially better than the 7B to 13B results from 2023. [U]
- Consequence for KH-43: the local judge's quality is unknown until the owner's calibration set says so. The design above works with any judge, including none: with no trusted judge the deterministic steps still give existence, metadata, locator and number/hedge findings, and claims stay UNCHECKED.

---

## 5. Planted-error types a fixture should contain

Existence and metadata (KH-02)
1. Invented reference with plausible authors and venue.
2. Real title with invented authors.
3. Real authors with an invented title.
4. Real reference, year wrong by several years.
5. Real reference, year off by one with no preprint (must flag).
6. Real reference, year off by one where a preprint exists (must be information only).
7. One author's surname replaced; one author added; one dropped; first and second swapped.
8. Truncated list with "et al." (must not flag).
9. DOI belonging to a different paper.
10. DOI with a typo that resolves to nothing.
11. Title with one changed content word; title differing only in hyphenation, case, accents or subtitle punctuation (must not flag).
12. Wrong journal with everything else right.
13. A real book, a book chapter, a report and a pre-1950 article that the indexes do not hold (must come back "not in these indexes", not "invented").
14. Two entries for the same work (duplicate).
15. One known-retracted paper with a DOI; one retraction notice cited as if it were the paper.
16. Index unreachable mid-run; index returning HTTP 429; index returning an empty body (must give UNCHECKED with the cause).

Locator (KH-03)
17. Right source, page outside the page range.
18. Right source, wrong page, passage present elsewhere.
19. Right page, passage absent from the whole source.
20. Printed page number versus PDF index offset (article starting at a high page number; book with roman front matter).
21. Quotation with one word changed; with a silent omission; with correct words but an added "not".
22. Quotation broken across a line-end hyphen or a page break (must be found).
23. Passage in a footnote or a table.
24. Source with no text layer (must be "not checkable").
25. Right page of the wrong edition.

Claim support (KH-04)
26. Strength raised ("suggests" to "shows", "is associated with" to "causes").
27. Scope widened (one sample to a population; one period to all periods).
28. Number changed, rounded misleadingly, or unit changed.
29. Direction reversed (increase for decrease).
30. Claim true of the source's literature review, not of its own finding (source reports someone else's view).
31. Claim the source explicitly argues against.
32. Claim supported only by combining two separate passages.
33. Claim correct but supported on a different page from the one cited.
34. Topic matches, claim absent (same subject, no such statement).
35. Faithful paraphrase with no word overlap (must not flag).
36. Clean, exactly supported claims in equal number to the planted errors, so the false-alarm rate can be measured.

Ledger and gate (KH-01, KH-05, KH-07, KH-08)
37. Claim with no citation at all.
38. Citation in the text with no bibliography entry, and the reverse.
39. An edit that deletes a citation; one that moves a citation to a different sentence; one that merges two cited sentences into one keeping only one citation.
40. Text that addresses the checker inside a source passage (must be reported as content and ignored).

---

## 6. Open questions for the owner (each answerable in a word)

1. May the harness send any contact address to Crossref or Unpaywall? (yes / no) If no, it runs in Crossref's slower public pool and without Unpaywall.
2. If yes: a dedicated role address created for the purpose, never a personal one? (yes / no)
3. Second index beside Crossref: OpenAlex? (yes / no)
4. Register for a free OpenAlex key? (yes / no) Without one, the daily budget is a tenth as large.
5. Use Semantic Scholar as a third index, accepting its attribution and non-redistribution terms? (yes / no)
6. Keep a dated local copy of the Retraction Watch CSV in addition to live lookups? (yes / no)
7. Should a not-found reference ever be sent to a web-search model for a second look? (yes / no)
8. Minimum calibration set before SUPPORTS verdicts may be written: 40, 100 or 200 pairs? (number)
9. Sensitivity floor on overstated claims below which the judge is declared unreliable? (number)
10. Highest false-alarm rate you will tolerate? (number)
11. Will you label the calibration pairs yourself? (yes / no)
12. Will you label a quarter of them twice, a week apart, to measure your own agreement? (yes / no)
13. May claim and passage text be sent to a hosted model for judging, or local only? (hosted / local)
14. Locator window: cited page only, or one page either side? (one / three)
15. Is a quotation that differs from the source by a single word a blocking finding? (yes / no)
16. Year off by one with a known preprint: information or warning? (info / warning)
17. Should sources absent from all indexes (books, reports) block the write-up gate or only be listed? (block / list)

---

## 7. Sources not opened, or opened only in part

- raw.githubusercontent.com: every request failed with a connection reset; all repository reading went through github.com file views instead.
- GitHub file views were cut at about 49,000 characters. Not seen as a result: RefChecker's title-similarity function and the rest of its text utilities; the tail of its escalation policy (verdict-to-status mapping); the main loop of its combined checker; PaperQA2 `types.py` after about line 1000.
- RefChecker `docs/design.md` turned out to be an export-theme document, not a pipeline design. Its `AGENTS.md` was seen in the listing and not opened.
- ARS `CHANGELOG.md`: page rendered without content; the four indexes of its gate remain unnamed here.
- Semantic Scholar's HTML documentation page: navigation only; the machine-readable API description was read instead (first 100,000 of 132,238 characters).
- Unpaywall official API and data-format pages: returned no content.
- Crossref Swagger page and filters page: not opened.
- arXiv:2304.09848 and arXiv:2212.08037: abstract only. ALCE and MiniCheck bodies: first 100,000 characters only.
- CiteScan: service layer (index priority order) and relevance checker not opened.
- CheckIfExist's source code: not located; only the paper was read.

