# Skills survey for the knowledge harness: research, writing and project management

Date of survey: 2026-11-15. Scope: the skills installed in the owner's Claude Code set-up (baseline), then other skills, plugins, MCP servers and tools found on the web. Section 3 is my reading and is marked as such. Everywhere else, "Source says" is what the page states and "My reading" is my judgement.

Rule for the app: ideas may be taken, code and prompt text may not. Where a source is CC BY-NC, CC BY-NC-ND, CC BY-SA or has no licence, treat it as **ideas only** (an unlicensed repo grants no rights at all; BY-SA would force the app's licence if text were copied). MIT and Apache sources permit reuse with notice, but the brief is to write from scratch anyway.

---

## 1 Baseline skills installed

### 1.1 Academic Research Skills (ARS)

- Folder: `academic-research-skills/` (each skill is present twice, at top level and under `skills/`; the copies have the same line counts).
- Author: Cheng-I Wu (GitHub Imbad0202). Suite version 3.23.0 (2026-10-03).
- **Licence: CC BY-NC 4.0** (`LICENSE`, `package.json`, `CITATION.cff`). So: ideas only for any commercial use; no copying of prompts, agent files or templates into the app.
- `MODE_REGISTRY.md` counts 35 modes across 5 skills; my count from the tables is 34 plus the pipeline orchestrator (8 + 11 + 6 + 1 resume mode + 8), so the registry presumably counts the orchestrator itself.
- Citation formats: APA 7 (default), Chicago (notes-bibliography and author-date), MLA 9, IEEE, Vancouver. Output via Pandoc/LaTeX. The default report and bibliography formats are APA, and the design leans towards empirical and social-science work (IMRaD, PRISMA, risk of bias, meta-analysis). Humanities is not named as a target in the SKILL.md files.
- Slash commands (`commands/`): ars-3w, ars-abstract, ars-cache-invalidate, ars-citation-check, ars-disclosure, ars-format-convert, ars-full, ars-lit-review, ars-mark-read, ars-outline, ars-plan, ars-rebuttal-audit, ars-reviewer, ars-revision-coach, ars-revision, ars-unmark-read.

| Skill (version) | Mode | One-line function (from SKILL.md / MODE_REGISTRY.md) |
|---|---|---|
| **deep-research** (2.12.1), 13 agents | full | Full research report, 3,000-8,000 words, APA 7 |
| | quick | Research brief, 500-1,500 words |
| | review | Reviewer report on a supplied text |
| | lit-review | Annotated bibliography plus synthesis |
| | three-way-scan | WHY/HOW/WHAT paper shortlist with cross-paper synthesis |
| | fact-check | Claim-by-claim verification report |
| | socratic | Guided dialogue ending in a research plan and "INSIGHT" collection |
| | systematic-review | PRISMA 2020 review with optional meta-analysis |
| **academic-paper** (3.3.1), 12 agents | full | Complete paper draft |
| | plan | Socratic chapter-by-chapter plan |
| | outline-only | Detailed outline with evidence map |
| | revision | Revised draft with point-by-point responses to reviewers |
| | revision-coach | Turns reviewer or committee comments into a revision roadmap and response skeleton |
| | abstract-only | Bilingual abstract and keywords |
| | lit-review | Annotated bibliography in paper form |
| | format-convert | LaTeX/DOCX/PDF/MD output and conversion between citation styles |
| | citation-check | Citation error report (format, completeness, DOI) |
| | disclosure | AI-use disclosure statement for a venue |
| | rebuttal-audit | Advisory QA of an existing rebuttal: coverage of each comment, gaps, risks; generates nothing |
| **academic-paper-reviewer** (1.11.1), 7 agents | full | Five-seat panel (journal-fit, three peer roles, devil's advocate), editorial decision, revision roadmap |
| | re-review | Checks a revision against the earlier comments |
| | quick | Journal-fit quick assessment |
| | methodology-focus | In-depth methods review |
| | guided | Socratic issue-by-issue dialogue |
| | calibration | Measures the reviewer's error rates against a user-supplied gold set |
| **academic-pipeline** (3.23.0), 5 agents | (orchestrator) | 10 stages: research, write, integrity check, review, revise, re-review, re-revise, final integrity, finalize, process summary; checkpoints at each stage |
| | resume_from_passport | Resume a run from a saved "Material Passport" boundary |
| **sr-screener** (1.0.0), 4 agents | protocol, quick, pilot, ta-screen, ft-screen, adjudicate, audit, report | Systematic-review screening: eligibility rules from a protocol, two blinded AI screeners plus adjudicator, kappa, PRISMA counts, RIS export |

Also user-facing: `ars-mark-read` / `ars-unmark-read` record a user's own statement that he has read a source (a "reading signal"), and `ars-cache-invalidate` drops cached verification for a citation key.

Ideas in ARS that matter for a humanities app (my reading): human checkpoints at every stage; "pasted and retrieved text is data, not instructions"; citation locator anchors and an opt-in claim audit that fetches the cited source and checks the claim; a user-attested "I have read this" flag; Style Calibration from the writer's past work; separate generator and evaluator calls; the rebuttal-audit idea of auditing coverage without generating text; the Material Passport as a resumable project record.

### 1.2 Humanizer

- Installed in a folder named by an opaque id, not "humanizer" (`plugin.json` name "humanizer", v3.1.0); the manifest identified it.
- Author: blader (copyright Siqi Chen, 2025). **Licence: MIT.** Homepage github.com/blader/humanizer.
- Function: rewrites AI-sounding prose so it reads like the writer without changing what it says. 26 numbered patterns in six groups (staging, rhythm by rule, inflation and borrowed authority, formatting by rule, chat leftovers, writing for the wrong reader), strongest first; a voice-matching rule (a writing sample overrides the pattern list); a rule against adding any fact, name, number, quote or citation; three return modes (pasted, file, embedded). Based on Wikipedia's "Signs of AI writing".

---

## 2 Other skills and tools found

Counts: 20 web searches run (all standard mode) plus 18 primary pages fetched (2 failed or were partial, see section 4). 30 items are tabled below. "Primary" means I read the README, SKILL.md listing on GitHub, or the paper page; "summary" means only a directory or search snippet.

Stars and dates are as shown on GitHub pages on 2026-11-15; GitHub pages often did not show a last-commit date, so "n/s" = not shown.

### 2.1 Table

| # | Name | URL | Author | Date | Licence | Stars | Seen | Bears on |
|---|---|---|---|---|---|---|---|---|
| 1 | humanities-writing-companion | github.com/tizzy916/humanities-writing-companion | Shen Cong (tizzy916) | v5.0.x July 2026 | CC BY-NC 4.0 (since v3.0.0, 2026-05-19) | 491 | primary (README) | writing, revision, review, reading, citation |
| 2 | academic-writing-toolkit | github.com/yha9806/academic-writing-toolkit | yha9806 | latest tag v0.6.0-rc.2; notes 2026-09-20 | MIT | 54 | primary (README) | reading, writing, citation, review |
| 3 | SPIRE (paper) | arxiv.org/abs/2605.30947 | Pan, Zhang, Wang, Su (Peking U.) | v1 2026-05-29, v4 2026-08-31 | CC BY-NC-ND 4.0 (paper); code licence unknown | n/a | primary (abstract, HTML method section) | research, reading, writing |
| 4 | humanities-superpowers | github.com/icerain-cmd/humanities-superpowers | Lee Yong Wook (Jeonju U.) | v2.1.0, date n/s | MIT | 21 | primary | research, reading, writing, review, citation |
| 5 | humanities-thesis-skill | github.com/ganzhi-black/humanities-thesis-skill | ganzhi-black | n/s | MIT | 900 | primary | research, writing, revision, citation |
| 6 | research-superpowers | github.com/leiverkus/research-superpowers | Patrick Leiverkus | v0.47.0, 2026 | MIT | 9 | primary | research, reading, writing, revision, review, applications |
| 7 | humanities-skills (marketplace, 32 plugins) | github.com/kltng/humanities-skills | kltng | n/s (directories: Apr-Jun 2026) | MIT | 9 | primary | research (catalogues, gazetteers, Zotero, OCR, TEI), review |
| 8 | claude-education-skills (Historical Thinking domain) | github.com/garethmanning/claude-education-skills | Gareth Manning | v3.1.0, 2026-10-22 | CC BY-SA 4.0 | 986 | primary | reading (sourcing, close reading, corroboration), argument |
| 9 | AlterLab-FC-Skills | github.com/AlterLab-IEU/AlterLab-FC-Skills | Cem Ipek, AlterLab | n/s | MIT | 21 | primary (repo); film skill detail from directory summary | film analysis, citation (Chicago NB), lit review |
| 10 | lyndonkl/claude (skill library) | github.com/lyndonkl/claude | lyndonkl | n/s | none stated at repo level | 197 | primary | revision (structural review, hedges, rhythm), applications |
| 11 | grant-proposal-workflow | github.com/brunoasm/my_claude_skills | brunoasm | n/s | Apache-2.0 | 12 | primary | applications, review, project management |
| 12 | claude-research (87 skills) | github.com/flonat/claude-research | flonat | 2026 | MIT | 152 | primary (partial list) | citation, review, project management |
| 13 | zettelkasten-mcp | github.com/entanglr/zettelkasten-mcp | Entanglr | n/s | MIT | 168 | primary | reading notes, project memory |
| 14 | Zotero Integration (Obsidian) | github.com/obsidian-community/obsidian-zotero-integration | mgmeyers, now obsidian-community | n/s | GPL-3.0 | ~1.8k | primary (README thin); template method from forum summary | citation, reading notes |
| 15 | Citations / Pandoc Reference List / Longform (Obsidian) | community.obsidian.md (plugin pages) | Jon Gauthier; mgmeyers; kevboh | n/s | not checked | n/s | summary | citation, writing |
| 16 | zotero-mcp | github.com/54yyyu/zotero-mcp | 54yyyu | n/s | not checked | n/s | summary | research, citation |
| 17 | zotero-mcp (annotations) | github.com/cookjohn/zotero-mcp | cookjohn | n/s | not checked | n/s | summary | reading (highlights by colour/tag) |
| 18 | awesome-academic-skills (list) | github.com/o0000-code/awesome-academic-skills | o0000-code | badge 2026-11-03 | CC0-1.0 | 68 | primary | index only |
| 19 | performing-close-reading (in humanities-superpowers) | skillsmp.com listing | icerain-cmd | — | MIT | — | summary (listing) | reading, translation |
| 20 | ljg-read | awesomeskill.ai listing | lijigang | n/s | not checked | n/s | summary | reading, translation |
| 21 | History Research Guide | claudskills.com (wentorai) | wentorai | n/s | not checked | n/s | summary | primary sources, historiography |
| 22 | Source Analysis (gsd-skill-creator) | openskillindex.com | Tibsfox | n/s | not checked | n/s | summary | primary sources |
| 23 | Expository Writing (gsd-skill-creator) | openskillindex.com | Tibsfox | n/s | not checked | n/s | summary | argument, essay structure |
| 24 | essay-pipeline | skills.sh/dangeles/claude | dangeles | n/s | not checked | n/s | summary | thesis development |
| 25 | obsidian-claude-pkm (weekly, goal-tracking) | skills.sh/ballred/obsidian-claude-pkm | ballred | n/s | not checked | n/s | summary | project management |
| 26 | Bethww/lit-review | tomevault.io/tome/Bethww/lit-review | Bethww | n/s | MIT (per listing) | n/s | summary | lit review as argument |
| 27 | literature-review (ai-anthropology) | claudepluginhub.com, ai-anthropology-toolkit | author not recorded | n/s | NOASSERTION (per awesome list) | n/s | summary | annotated bibliography, grant |
| 28 | ai-peer-review-skill / manuscript-review-skill | github.com/alexwortega/..., github.com/shaowen-ye/... | various | n/s | MIT (per awesome list) | n/s | summary (list entry) | review |
| 29 | humanities CFP aggregators (EasyChair CFP by topic; UPenn CFP list) | easychair.org/cfp; call-for-papers.sas.upenn.edu | — | live | site terms | — | summary | opportunities |
| 30 | Humanities abstract guides (250-word formula) | strangescholar.substack.com; aaihs.org | various | — | site terms | — | summary | applications (abstracts) |

### 2.2 Notes on the most relevant (11)

**1. humanities-writing-companion (tizzy916).** *Source says:* a humanities writing assistant with 12 modes (A-L; the About text says 11): paragraph dialogue, chapter review, drafting from a conception, devil's advocate calibrated 1-5, writer's-block help with five unblocking strategies, draft revision comparing two versions, "blind reading" (does the paper deliver what it promises), Socratic question sharpening, literature mapping of sources already read (no searching), plan-only outlining with discipline-aware arcs, AI-use disclosure, and a defence/external-review workflow. Principle "My hand writes my voice"; four-layer critique (foundation, structure, paragraph, sentence); three simulated reviewers plus one "confused but friendly reader"; history section flags anachronism and counterfactual stress; intellectual history distinguishes Begriffsgeschichte from the Cambridge School; close reading for literature; Chicago author-date, MLA 9, APA 7, GB/T 7714. *My reading:* the closest existing match to the owner's needs, and humanities-native where ARS is empirical. Licence CC BY-NC 4.0, so ideas only. **Idea to take:** blind reading against the paper's own promises, and the "confused but friendly reader" as a reviewer seat.

**2. academic-writing-toolkit (yha9806).** *Source says:* local-first, evidence-controlled workflow: /read (page-anchored notes), /note (linted notes), /map (which sources feed which chapters, words against targets), /integrate (refuses sources read only in part), /review (findings as file:line rows), /readers (what a reader panel took away versus the author's intended points), /audit (citation fidelity, claim ledger, number ledger, claim positioning, prose fingerprint), /verify-refs (offline by default), /export. Fail-closed checks; clean-room review by a fresh-context subagent. *My reading:* the best fit for a local-model app, because its guarantees are structural (records and linters), not model judgement. MIT. **Idea to take:** the evidence-status firewall: each source carries how much of it was read (abstract, part, full, pages), and nothing can be cited beyond that status.

**3. SPIRE (arXiv 2605.30947).** *Source says:* a multi-agent framework for humanities scholarship built on a typology of "Scholarly Primitives": Discovering, Annotating, Comparing, Referring (provenance), Sampling (balanced evidence across works and traditions), Illustrating (bind each claim to passages under stable evidence IDs), Representing (write from bound claims). A reflection step can trigger up to two extra retrieval rounds. Tested on classical Chinese and Latin scholarship; gains attributed to targeted retrieval, structured evidence selection and claim-evidence binding. Code said to be at github.com/YatingPan/SPIRE (returned 404 to me). Paper licence CC BY-NC-ND. *My reading:* the strongest research basis for the app's reading pipeline. **Idea to take:** stable evidence IDs on passages, with every claim in a draft bound to IDs before prose is written.

**4. humanities-superpowers (icerain-cmd).** *Source says:* 13 skills plus a router: research question, argument boundary, concept lineage, literature as dialogue, argument planning, close reading (passages, images, media), structuring without ghostwriting, stress-testing, citation audit (existence and claim fit), terminology and translation consistency, manuscript review, response to review, PASS/CONDITIONAL/FAIL submission gate. Keeps verified evidence, interpretation, inference, hypothesis and unknowns apart. *My reading:* best humanities skill map found, and MIT. **Idea to take:** the router that diagnoses where the project is and picks the smallest route through the functions, plus the five-way evidence status labels.

**5. humanities-thesis-skill (ganzhi-black).** *Source says:* Chinese-first thesis copilot; three-round guided questioning; five-layer literature breakdown (metadata, argument structure, citable evidence, relevance, cross-paper comparison); `review.py` runs 21 deterministic rules, e.g. quotation with no analysis after it, consecutive assertions with no connective, causal claims with unargued premises, intensifiers with no evidence; each flag has a line number and fix. 900 stars, MIT. *My reading:* deterministic checks suit small local models. **Idea to take:** a rule-based argument linter (quote-without-analysis, unsupported intensifier, unargued causal claim) run before any model review.

**6. research-superpowers (leiverkus).** *Source says:* theology, archaeology, ancient history, DH. Stages brainstorm, plan (hermeneutic or quantitative templates), literature, acquisition (open access downloads; list of paywalled items), ingest (one PDF to a wiki source page, entity pages, BibTeX and a log line), drafting, paragraph revision with a revision ledger, two-pass peer review (constructive, then adversarial), finishing; plus wiki lint, drift report, grant finding. Ingest hard-stops when the original is missing; verbatim quotes with page numbers. *My reading:* closest to the harness's own wiki-like design. MIT. **Idea to take:** ingest produces a source page plus entity pages plus a log line in one step, and refuses without the original.

**7. kltng/humanities-skills.** *Source says:* 32 plugins: biographical databases (CBDB, JBDB), gazetteers, CJK calendar conversion, timelines, maps, many library catalogues (Alma SRU across 21 libraries, HathiTrust, LoC), Crossref, OpenAIRE, Europeana, Wikidata, local Zotero, local OCR with TEI/ALTO/PAGE export, local transcription, TEI validator, and "argue-against-me" (challenge a thesis from a chosen historiographical school). Directory notes they were mostly AI-built. MIT. **Idea to take:** "argue-against-me from a named school" as a review mode; and catalogue lookups as tools rather than prompts.

**8. claude-education-skills, Historical Thinking (garethmanning).** *Source says:* sourcing, contextualisation, corroboration and close reading as separate skills, drawn from the Reading Like a Historian curriculum. CC BY-SA 4.0. *My reading:* aimed at teaching, but the four moves are a clean primary-source protocol. **Idea to take:** a primary-source reading card with four fixed fields (source: who/when/why; context; close reading; corroboration). Ideas only (share-alike).

**9. lyndonkl/claude.** *Source says:* structural-review (argument flow, pivots, signposting), writing-revision (three passes: clutter, cognitive load, rhythm), paragraph-rhythm-check, hedge-detector (keep precise hedges, cut weak ones), grant-proposal-assistant (NIH/NSF), career-document-architect (research and teaching statements, CV). No repo-level licence stated: ideas only. **Idea to take:** revision as separate, ordered passes (structure first, then paragraphs, then sentences), with the hedge detector distinguishing earned from defensive hedges.

**10. grant-proposal-workflow (brunoasm).** *Source says:* starts from the funder's guidelines and every document they reference; works inside the funder's templates; consistency tracking of people, commitments, numbers and scope across documents; scripted checks (page fit, hidden content, budget arithmetic, citation cross-check); dated snapshots of collaborator-edited files; mock panel and red-team review; packaging. Apache-2.0. *My reading:* science-oriented but the structure transfers to fellowships. **Idea to take:** a requirements ledger built from the call text, with every requirement checked off against the draft before submission.

**11. zettelkasten-mcp (entanglr) and Obsidian Zotero plugins.** *Source says:* five note types (fleeting, literature, permanent, structure, hub) and typed links (extends, refines, contradicts, questions, supports, reference, related); Markdown with YAML frontmatter as the source of truth, SQLite index rebuildable from the files. Zotero Integration imports citations, bibliographies and PDF annotations via Better BibTeX (GPL-3.0); the Citations plugin makes literature notes from a .bib file without Zotero running. *My reading:* exactly the storage model the harness needs for Obsidian as viewer. **Idea to take:** Markdown files are the truth and every index is disposable; typed links ("contradicts", "refines") between notes.

Others in brief: AlterLab film analysis (summary) insists on timecoded formal evidence and no plot summary; flonat `proofread` reports without editing and `claim-verify` checks cited claims against source papers; ai-anthropology lit-review says annotations that only describe do no analytical work; obsidian-claude-pkm weekly review writes a dated review note that is the real record.

---

## 3 Proposed function list for the app (MY READING)

This section is my proposal, not a description of any source. "Baseline" names an existing skill of the owner's, described by function. "Licence" flags whether borrowed ideas come from ideas-only sources (NC, ND, SA or unlicensed). No prompt or code text is to be copied from any of them.

### 3.1 Research and reading

| Function | Baseline | Best ideas from others | Licence flag |
|---|---|---|---|
| Question sharpening (Socratic, ends in a written research question, scope boundary and contribution) | ARS deep-research `socratic`; an existing research-development skill (claim, method, falsification, contribution) | humanities-superpowers boundary scoping; humanities-thesis three-round questioning; tizzy916 Mode H | ARS, tizzy916: ideas only |
| Source intake and catalogue (one step: source note, entities, bibliography record, log line; refuse without the original) | none in ARS; existing ingestion skills cover cataloguing | research-superpowers ingest; kltng catalogue/gazetteer/Wikidata tools; Zotero MCP servers | MIT |
| Reading status per source (abstract / part / full, with pages; user attests) | ARS `ars-mark-read` | yha9806 evidence-status firewall | ARS: ideas only |
| Passage capture with stable evidence IDs, page/locator, edition and translation used | ARS locator anchors | SPIRE evidence IDs; yha9806 page-anchored notes; research-superpowers verbatim quotes with pages | SPIRE: ideas only |
| Primary-source reading card (sourcing, context, close reading, corroboration; observation kept apart from interpretation) | none | garethmanning historical thinking; humanities-superpowers evidence/interpretation/inference/hypothesis/unknown labels; History Research Guide triangulation | garethmanning: ideas only (SA) |
| Close reading of text, image and film (formal evidence with line or timecode; no summary) | none | humanities-superpowers close reading; AlterLab film analysis | MIT |
| Translation-aware reading (original and translation side by side; term table kept stable; flag which edition is quoted) | none | humanities-superpowers terminology consistency; humanities-thesis bilingual term table; ljg-read | MIT / unchecked |
| Comparison across sources and traditions (parallels and divergences; balanced sample across works) | ARS three-way-scan | SPIRE Comparing and Sampling | ideas only |
| Literature mapping and annotated bibliography (sources already read; evaluative not descriptive; literature as a conversation) | ARS `lit-review` (both skills) | tizzy916 Mode I; humanities-superpowers literature dialogue; ai-anthropology annotation rule; humanities-thesis five-layer breakdown | ARS, tizzy916: ideas only |
| Historiography and concept lineage (schools, anachronism check) | none | humanities-superpowers concept lineage; tizzy916 history/intellectual-history checks; kltng argue-against-me | tizzy916: ideas only |
| Notes graph (fleeting, literature, permanent, hub; typed links) | an existing capture skill | zettelkasten-mcp model; Markdown as truth, rebuildable index | MIT |

### 3.2 Writing and revision

| Function | Baseline | Best ideas from others | Licence flag |
|---|---|---|---|
| Argument plan (thesis, claims, reasons, bound evidence IDs, counter-arguments) before prose | ARS academic-paper `plan`, `outline-only` (argument_builder) | SPIRE claim-evidence binding; humanities-superpowers planning; Expository Writing (claim-evidence-reasoning, concession) | ARS, SPIRE: ideas only |
| Source-to-chapter map with word targets | ARS outline evidence map | yha9806 /map | ARS: ideas only |
| Drafting support that does not ghostwrite by default (paragraph dialogue; draft from the owner's conception only on request) | ARS `full` | tizzy916 Modes A and C; humanities-superpowers "structure without ghostwriting" | tizzy916: ideas only |
| Writer's-block help | none | tizzy916 Mode E | ideas only |
| Revision in ordered passes: foundation, structure (signposting, pivots), paragraph, sentence | ARS `revision` | tizzy916 four-layer critique; lyndonkl structural-review, writing-revision, hedge-detector; research-superpowers revision ledger | tizzy916, lyndonkl: ideas only |
| Deterministic argument and style lint (quote without analysis, unsupported intensifier, unargued causal claim, AI-pattern tells) | humanizer (MIT) | humanities-thesis `review.py` rules; yha9806 prose fingerprint against the project's own literature | MIT |
| Voice preservation (learn from the owner's past work; a sample overrides generic rules) | humanizer voice rule; ARS Style Calibration | tizzy916 "My hand writes my voice" | ARS, tizzy916: ideas only |
| Blind reading: does the text deliver what its introduction promises; what did readers take away versus what was intended | none | tizzy916 Mode G; yha9806 /readers | tizzy916: ideas only |
| Abstracts (journal and conference, 250-word default, hook/context/argument/contribution) | ARS `abstract-only` | humanities abstract guides | ARS: ideas only |

### 3.3 Review

| Function | Baseline | Best ideas from others | Licence flag |
|---|---|---|---|
| Simulated review panel with a devil's advocate, every critique quoting a passage | ARS academic-paper-reviewer `full`, `quick`, `methodology-focus` | tizzy916 confused-but-friendly reader and calibratable DA (1-5); research-superpowers constructive then adversarial pass; kltng argue-against-me from a named school | ARS, tizzy916: ideas only |
| Clean-room self-review (fresh context, manuscript plus listed evidence only) | none | yha9806 clean-room rule | MIT |
| Response to real reviews: concern tracker, roadmap, response letter; audit coverage of a draft response | ARS `revision-coach`, `rebuttal-audit`, reviewer `re-review` | humanities-superpowers responding-to-peer-review; tizzy916 Mode L | ARS: ideas only |
| Submission gate (PASS / CONDITIONAL / FAIL with named risks) | ARS pipeline integrity stages 2.5 and 4.5 | humanities-superpowers verifying-before-submission | ARS: ideas only |

### 3.4 Citation and sources

| Function | Baseline | Best ideas from others | Licence flag |
|---|---|---|---|
| Chicago notes-bibliography as the default (full note, short note, ibid. policy, bibliography), MLA 9 secondary; CSL-driven | ARS `format-convert` supports Chicago NB | AlterLab citation manager (NB with short notes and ibid.); Obsidian Citations / Pandoc workflow with CSL | ARS: ideas only; use CSL styles directly |
| Citation existence check (offline first, online on request) | ARS `citation-check` | yha9806 /verify-refs; fetch-bib (fields from publisher, not the model) | ARS: ideas only |
| Claim-to-source fidelity audit (does the cited passage say this?) | ARS claim audit (`ARS_CLAIM_AUDIT`) | yha9806 citation-fidelity audit and claim ledger; humanities-superpowers auditing-citations; flonat claim-verify | ARS: ideas only |
| Quotation accuracy and edition check | none | performing-close-reading (quotation from an identified edition) | MIT |
| AI-use disclosure statement | ARS `disclosure` | tizzy916 Mode K (audit actual involvement first) | both ideas only |
| Zotero and Obsidian bridge | existing ingestion skills | Zotero Integration (Better BibTeX), Citations plugin, Zotero MCP | GPL-3.0 plugin: do not copy code; talk to it, do not embed |

### 3.5 Applications and opportunities

| Function | Baseline | Best ideas from others | Licence flag |
|---|---|---|---|
| Call intake: turn a funder or CFP text into a requirements ledger (criteria, limits, documents, dates) | none | brunoasm grant-proposal-workflow | Apache-2.0 |
| Fellowship and grant drafting (project narrative, research statement, CV, budget justification) with consistency across documents | none | brunoasm consistency tracking; lyndonkl career-document-architect; ai-anthropology grant lengths | lyndonkl: ideas only |
| Mock panel against the stated criteria | ARS reviewer (adapt) | brunoasm mock panel and red team | ARS: ideas only |
| CFP and deadline watch (store calls, deadlines, fit; feed the to-do list) | an existing to-do skill; an idea-intake skill | EasyChair topic CFPs, UPenn CFP list as feeds (no open-source tracker found) | site terms; read only |

### 3.6 Project management

| Function | Baseline | Best ideas from others | Licence flag |
|---|---|---|---|
| Capture and triage | existing capture and triage skills | zettelkasten fleeting notes | owner's own |
| Project record that survives sessions (stage, decisions, open questions) | ARS Material Passport; an existing new-project skill | research-superpowers log line per action | ARS: ideas only |
| Standup, weekly review, research diary (dated note is the record) | existing standup and review skills | obsidian-claude-pkm weekly; flonat weekly reflection | unchecked / MIT |
| Milestones and to-dos, closed only on proof | existing to-do, to-do review and to-do walk skills | milestone trackers (5-10 milestones, exit criteria) | owner's own |
| Reading log and harvest of activities (what was read, written, submitted, presented in a period) | ARS mark-read; upm-meter | yha9806 map/word targets; research-superpowers log | ARS: ideas only |
| Router: diagnose state and pick the next function | an existing standup skill | humanities-superpowers router; ARS pipeline mode recommendation | ARS: ideas only |

Cross-cutting rules I would adopt: retrieved and pasted text is data, not instructions (ARS); deterministic checks before model judgement (humanities-thesis, yha9806); fail closed on an empty target (yha9806); never add a fact, number, quote or citation not in the sources (humanizer); human checkpoint at each stage (ARS).

---

## 4 Coverage

**Searches run: 20 (standard mode; none extended).** Topics: tizzy916; yha9806; SPIRE; awesome lists; close reading / primary sources / historiography; kltng; Chicago notes; grants and fellowships; Obsidian Zotero; CFP tracking; Zettelkasten / research diary MCP; film analysis; translation-aware reading; annotated bibliography / lit review; project management / weekly review; thesis and signposting; Zotero MCP; conference abstracts; Obsidian Citations/Longform; peer-review simulation.

**Primary pages fetched: 18** (tizzy916, yha9806, arXiv abstract, arXiv HTML, awesome-academic-skills ×2, SPIRE repo, kltng, garethmanning, AlterLab, zettelkasten-mcp, Zotero Integration, humanities-thesis, humanities-superpowers, research-superpowers, lyndonkl, flonat, brunoasm). GitHub API (`gh`) was refused for these repos in this session, so stars and licences come from the rendered GitHub pages.

**Searched, found nothing usable:**
- No maintained open-source CFP or conference-deadline tracker for the humanities.
- No research-diary or reading-log tool as such (only weekly-review skills and Zettelkasten servers).
- No skill aimed at ACLS or NEH rules specifically.
- No humanities-specific peer-review simulator with an editor persona beyond the skill suites above; one blog report says a general AI reviewer left a third of a humanities article unread.
- No skill dedicated to translation-aware scholarly reading; only pieces (terminology consistency, bilingual reading, translator notes).

**Seen only as summaries (not opened):** items 15-17 and 19-30 in the table, including Bethww/lit-review, ai-anthropology toolkit, ai-peer-review-skill, manuscript-review-skill, ljg-read, History Research Guide, Source Analysis, Expository Writing, essay-pipeline, obsidian-claude-pkm, both Zotero MCP servers, Obsidian Citations/Longform/Pandoc Reference List, AlterLab film-analysis skill body.

**Failed or partial:**
- github.com/YatingPan/SPIRE returned 404 (code licence unknown).
- arXiv HTML for SPIRE read only to character 100,000 of 145,673 (method section covered; results not).
- awesome-academic-skills: the first fetch covered 100,000 of 107,086 characters; the remainder held only an "awesome lists" section. Its discipline-specific packs section may have been cut.
- Zotero Integration README has no literature-note method; the template approach is from forum summaries.
- Licences unchecked for items 15-17, 20-25.
