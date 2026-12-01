# Survey 5: writing quality / humanizing, and the skill-plugin-MCP ecosystem (subagent report, condensed and saved 2026-11-06)

Provenance: research-scan subagent. Marks: V = read this session; S = secondary (reason given); D = sources disagree. Dates are api.github.com `pushed_at` or releases; the API began returning 403 partway, so some dates are n/a. Nothing installed or run. NOT re-checked by me; RELAYED. Star counts differ between aggregators.

## Part A: writing quality, style, humanizing
| # | Name | Licence | Updated | Functions | Lacks / risks |
| :-- | :-- | :-- | :-- | :-- | :-- |
| 1 | blader/humanizer | MIT (V) | push 2026-10-28; 65.4k stars (V) | 26 patterns from Wikipedia "Signs of AI writing"; rewrite, critique, final; edits prose in files, leaves code/frontmatter/links; voice match from a sample | no automated meaning check (prompted no-invention rule); "16/16" claim is a reader-preference test; says evading detectors is not a goal |
| 2 | conorbronsdon/avoid-ai-writing | MIT (V) | push 2026-11-05 | modes rewrite/detect/edit/`--iterate`; pattern catalogue with 3-tier word table; voice profiles; deterministic 0-100 detector (JS API, CLI); GitHub Action and pre-commit hook; MCP server (score_text, audit_text only); `detector/validate.js` checks protected structure | README: "a pass does not verify meaning"; flags are signals not proof; excludes evasion-purpose products |
| 3 | hardikpandya/stop-slop | MIT (V) | date n/a | Markdown skill; phrase/structure lists; scores 1-10 on five axes, below 35/50 revise | no meaning check; no ethics text; stars disagree (2.9k vs 15.2k) |
| 4 | jalaalrd/anti-ai-slop-writing | MIT (V) | date n/a | targets what "detection tools flag"; guards against invented stats/quotes | no meaning check; detector-avoidance framing, no disclosure text (closest to the evasion risk) |
| 5 | vs4848/humanizer | unread | unread | S: voice calibration fork | 404, unverified |
| 6 | Greerdaddy/voice-writer | MIT (V) | 1 commit | ~10-minute interview builds style guide/worldview/principles; drafts from voice memos; CRIBS self-review; files in ~/.claude/writing/ | interview-based, not corpus-based |
| 7 | notque voice-calibrator | unread | unread | S: deterministic scripts emit profile.json with measurable targets | listing only |
| 8 | az9713 voice-dna-creator | unread | unread | S: needs 3+ samples of 500+ words | aggregator only |
| 9 | "create-writing-style" (blog) | unread | unread | S: stylometry (sentence length, vocabulary, punctuation) plus Claude qualitative extraction; needs 20k+ words | distributed as zip, audit first |
| 10 | Vale | MIT (V) | v3.26.0, 2026-10-31 | prose linter with YAML rules and style guides; Markdown/AsciiDoc/HTML; offline; `vale sync` | rule-based, no meaning check; vet third-party style packages |
| 11 | LanguageTool | LGPL-2.1+ (V) | date n/a | 20+ languages; self-hostable server (Java 17), CLI, HTTP API | grammar fixes can change nuance |
| 12 | proselint | BSD-3 (V) | v0.16.0, 2025-11-14 | CLI with JSON output; clichés, jargon, redundancy, weasel words | ~1 year old; English only |
| 13 | textlint | MIT (V) | v15.8.0, 2026-08-01 | pluggable linter, `--fix`, MCP via `npx textlint --mcp`, Node 20+ | rule quality varies by npm plugin (supply chain) |
| 14 | Harper (Automattic) | S: Apache-2.0 | unread | S: offline Rust grammar checker, English | official repo URL not confirmed |
| 15 | Binoculars | S: README "academic use only" | unread | S: zero-shot machine-text detector (arXiv 2401.12070) | detector not rewriter; README cautions against unsupervised use |
| 16 | No Slop Copy | unread | unread | S: standing rule, on-demand scrub, DETECT mode | aggregator only |
| 17 | Anthropic docx skill (anthropics/skills) | README: docx/pdf/pptx/xlsx "source-available, not open source"; D: API shows null | push 2026-10-28 | S: tracked changes, comments, text extraction (third-party list) | skill folder not opened; licence file to check before reuse |
Context: Wikipedia "Signs of AI writing" read via mirrors only (S): signals not proof, detectors have false positives, fixing surface markers may make detection harder. ICMJE not retrieved (S): journals ask for disclosure of AI writing assistance; check Section II.A.4 and each target journal.
Meaning-preservation: NONE of the tools measures it mechanically; avoid-ai-writing only checks protected structure survives. Gap: a meaning-diff gate would have to be built (claim extraction, entity and number diffing, human-review diff). Ethics: humanizer and avoid-ai-writing state evasion is not their aim; harness should keep an AI-use log and emit a disclosure note regardless of how the prose reads.
Functions seen: pattern catalogue for AI tells (7); detect-only mode; voice profile from sample or interview; deterministic scoring and CI gates; protection of code/frontmatter/URLs; offline rule linting; tracked-changes editing (claimed only); meaning verification: not found anywhere.

## Part B: skill / plugin / MCP ecosystem
| # | Name | Licence | Updated | Functions | Lacks / risks |
| :-- | :-- | :-- | :-- | :-- | :-- |
| 1 | anthropics/skills | Apache-2.0 for many; doc skills source-available; D: root null | push 2026-10-28 | document skills and examples; `/plugin marketplace add anthropics/skills` | "demonstration and educational"; review scripts |
| 2 | anthropics/knowledge-work-plugins | Apache-2.0 | push 2026-11-06 | plugins for knowledge workers in Claude Cowork | individual plugins not opened |
| 3 | anthropics/claude-plugins-official | Apache-2.0 | push 2026-11-06 | Anthropic-managed plugin directory | contents not individually vetted |
| 4 | modelcontextprotocol/servers | D: NOASSERTION (mixed) | push 2026-11-05 | reference MCP servers | reference quality; licence varies |
| 5 | K-Dense-AI/scientific-agent-skills | MIT | push 2026-11-02 | 177 science skills, 100+ databases | bio/chem/medicine heavy; scripts unaudited |
| 6 | obra/superpowers | MIT | push 2026-11-03 | planning/brainstorming skills framework | software-dev oriented |
| 7 | 54yyyu/zotero-mcp | MIT | push 2026-11-01 | Zotero to Claude | needs key; read-only key safer |
| 8 | taylorwilsdon/google_workspace_mcp | MIT | push 2026-11-05 | Gmail, Calendar, Docs, Sheets, Slides, Drive, Tasks | mail send conflicts with the harness's no-send rule; needs scope limits |
| 9 | Softeria/ms-365-mcp-server | MIT | push 2026-11-04 | Microsoft Graph | same scope risk |
| 10 | microsoft/markitdown | MIT | push 2026-10-28 | office files to Markdown | MCP wrapper unchecked |
| 11 | makenotion/notion-mcp-server | MIT | push 2026-10-29 | official Notion MCP | cloud, data leaves machine |
| 12 | hesreallyhim/awesome-claude-code | D: NOASSERTION | push 2026-11-06 | curated catalogue | not vetting |
| 13 | travisvn/awesome-claude-skills | not stated | list badge Feb 2026 | curated list; warns skills can execute arbitrary code | dated |
| 14 | cisco-ai-defense/skill-scanner | D: NOASSERTION | push 2026-10-26 | security scanner for agent skills (description only) | README unread |
| 15 | Snyk mcp-scan (`uvx mcp-scan@latest --skills`) | unread | Snyk post 2026-02-05 | S: skill audit | vendor-reported accuracy |
| 16 | blazickjp/arxiv-mcp-server | Apache-2.0 | n/a | 19 tools: search, download, read, LaTeX source, citation graph, topic watches | date unknown |
| 17 | microsoft/playwright-mcp | Apache-2.0 | n/a | browser automation via accessibility snapshots | "not a security boundary"; browser_run_code_unsafe is RCE-equivalent |
| 18 | docling-project/docling-mcp | MIT | n/a | PDF to structured document, OCR, tables, RAG tools | model licences separate |
| 19 | MarkusPfundstein/mcp-obsidian | MIT | n/a | list/read/search/patch/append/delete vault files | delete_file exposed: irreversible under our rules, disable or wrap |
| 20 | claudemarketplaces.com | unread | unread | S: aggregator | not a source; counts unreliable |
Not opened: github/github-mcp-server, vercel-labs/skills (API 403). Gap: no calendar-specific or project-management-specific server beyond Google/Microsoft.

Supply-chain risks seen: ClawHavoc/ClawHub Jan-Feb 2026 (OpenSourceMalware: 386 malicious skills, 354 from one author, ClickFix-style lures delivering an infostealer; counts disagree across sources: 341, 386, 1,184; these are ClawHub/OpenClaw skills in the same SKILL.md format, not Claude Code's own registry); Snyk ToxicSkills 2026-02-05 (3,984 skills scanned, 13.4% with a critical issue, 76 confirmed malicious payloads; vendor figures); Datadog Security Labs 2026-05-11 (the `!` dynamic-context shell syntax in SKILL.md runs before the model sees the skill, so model refusal arrives too late; recommended managed setting disableSkillShellExecution); academic papers cited by snippet only (arXiv 2601.10338: 26.1% of skills have a vulnerability; 2510.26328; 2601.17548).
Agent's synthesis for a harness: discover from Anthropic-managed repos and the official MCP registry (awesome lists only for candidates); vet by reading SKILL.md and every bundled script, scanner as first pass only, reject base64 commands, raw IPs, password-protected ZIPs, urgent "required tool" prompts, check publisher age and near-duplicates; pin each skill to a full commit SHA in a local reviewed store, never auto-update, record licence and review date; sandbox with disableSkillShellExecution true, review allowed-tools Bash(*) grants and any cloned repo's .claude/skills/, least-privilege read-only credentials for mail/calendar in unattended jobs, wrap or disable destructive MCP tools.
Direction of error (agent): push date overstates maintenance; scope risk of #8 and #9 may be understated (settings not read).
