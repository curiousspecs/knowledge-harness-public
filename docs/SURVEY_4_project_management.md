# Survey 4: project management and obligation tracking (subagent report, condensed and saved 2026-11-06)

Provenance: research-scan subagent. V = read from a primary page; C = claimed (search snippet, README summary, or inferred). Licences and "pushed" dates from the GitHub REST API JSON (pushed = last push, a weak liveness proxy). Nothing installed or run. NOT re-checked by me; everything is RELAYED.

Headline (agent): obligation-type items are almost entirely missing from open source. No tool found with budget lines (except OpenProject), travel/conference logistics, grant ceilings or funder deadlines, risk registers, or an "activity must produce outputs afterwards" (harvest) object. The agent says the likeliest overstatement is this null result: it rests on a handful of searches.

| # | Project | Licence | Last push | Functions (V/C) | Plain diffable files? | Lacks |
| :-- | :-- | :-- | :-- | :-- | :-- | :-- |
| 1 | Backlog.md (MrLesk) | MIT | 2026-11-04 | V: one .md per task; milestones and dependencies; acceptance criteria and Definition of Done; terminal kanban; web UI; search across tasks/docs/decisions; JSON output; MCP server; decisions as files | yes | no recurring items, budget, calendar or deadlines as shown |
| 2 | CCPM (automazeio) | MIT | 2026-11-04 | V: PRD to epic to task files to GitHub issues; parallel agents in worktrees; status/standup/next/blocked reports (15 bash scripts); issue comments as audit trail | yes | needs gh and a GitHub repo; software-shaped; no dates/budget/recurrence |
| 3 | Claude Task Master | MIT + Commons Clause (no selling / hosted service) | 2026-04-28 | V: PRD to tasks; subtasks; complexity analysis; dependencies/tags; research command; MCP 7/15/36 tools | likely (.taskmaster/), unverified | no schedule/budget/recurrence; needs a model API key |
| 4 | Plane | AGPL-3.0 | 2026-11-06 | V: cycles with burn-down, modules, Docker/K8s self-host; C: official MCP server (MIT, ~30 tools) | no (database) | milestones unconfirmed; no budget |
| 5 | OpenProject | GPL-3.0 | 2026-11-06 | V (index only): Gantt, budgets, time and costs, baselines, meetings with agendas, calendar display, relations | no (database) | heavy; milestones/calendar sync not shown; only one here with budget and cost modules |
| 6 | Vikunja | AGPL-3.0+ (desktop GPL-3.0+; Pro add-ons) | v2.8.0, 2026-11-05 | V: recurring tasks, reminders, CalDAV, Gantt, relations, imports (Todoist/Trello/MS To-Do), OpenAPI | no (database) | no budget; no MCP seen; audit log paid |
| 7 | Taskwarrior | MIT | v3.5.0, 2026-08-16 | V (docs index): recurrence, user-defined attributes, hooks, sync, JSON import/export | not verified | weak on projects, milestones, budget |
| 8 | Kanboard | MIT | v1.2.57, 2026-10-31 | V: kanban; maintenance mode; C: JSON-RPC API, SQLite/MySQL/PG | no | maintenance mode |
| 9 | Taiga | MPL-2.0 | 2026-11-03 | not read | no | not assessed |
| 10 | Focalboard | licence unidentified by GitHub | 2026-05-18 | not read | no | not assessed |
| 11 | Obsidian Tasks | MIT | 2026-11-06 | C (aggregator snippets): due dates, recurrence, done dates, query blocks, dependencies via id/dependsOn; companion plugins | yes | primary docs unread; no budget |
| 12 | Obsidian Dataview | MIT | 2025-11-17 | background knowledge, not verified | yes | possibly low activity |
| 13 | ADR collection (J. P. Henderson) | unread (NOASSERTION) | 2026-10-29 | V: 11 templates; catalogue of tools (adr-tools, ADR Guard, Decision Guardian, kgai append-only decision log for coding agents, "Keep the Why" skill) | yes | catalogue, not an engine |
| 14 | log4brains | Apache-2.0 | 2024-12-17 | V: ADRs as markdown in git; CLI; static site with timeline and search | yes | stale ~2 years |
| 15 | adr-tools (npryce) | unread | 2024-04-25 | C: CLI for ADR files | yes | stale |
| 16 | MADR | unread | 2026-11-02 | C: markdown ADR template | yes | template only |
| 17 | GitHub Projects | hosted | n/a | V: custom fields (date, number, select, text, iteration; up to 50), table/board/roadmap, workflows, GraphQL API and Actions | no (hosted) | needs GitHub; no budget/recurrence |
| 18 | Mermaid gantt | MIT | 2026-11-06 | C: Gantt from text | yes | diagram only |
| 19 | Cookiecutter Data Science v2 | MIT | 2026-11-05 | C: `ccds` scaffolding | yes | scaffolding only |
| 20 | DVC | Apache-2.0 | 2026-11-06 | V (shallow): pipeline stages in dvc.yaml; C: lock file, caching | yes | compute tracking, not obligations |
| 21 | Quarto projects | unread | 2026-11-05 | V: shared _quarto.yml, freeze to avoid re-execution, project types, pre/post-render scripts | yes | document builder |
| 22 | TIER Protocol 4.0 | page text no licence; footer badge CC BY-NC 4.0 | undated | V: prescribed folder tree, read-me, master script, four reproducibility standards | convention | convention only; NC licence on text |
| 23 | OSF (CenterForOpenScience) | Apache-2.0 | 2026-11-06 | C: "Facilitating Open Science", functions unread | no | not assessed |

## Functions seen (ranked)
1 task hierarchy with status; 2 dependencies/blocking; 3 plain-text storage an agent can diff (Backlog.md, CCPM, Task Master likely, ADR tools, Obsidian, Quarto, DVC, TIER); 4 programmatic access (MCP: Backlog.md, Task Master, Plane C; API: Vikunja, GitHub Projects, Kanboard inferred, OpenProject unread); 5 decision records (ADR family, Backlog.md); 6 status/standup/blocked reports (CCPM V); 7 recurring items (Vikunja, Taskwarrior, Obsidian Tasks C; absent from file-based agent tools); 8 timeline/Gantt (Vikunja, OpenProject, GitHub roadmap, Mermaid C); 9 milestones (verified only in Backlog.md); 10 templates/scaffolding; 11 audit trail (CCPM via issue comments and git; Vikunja paid only); 12 calendar sync (Vikunja CalDAV only); 13 budget/cost (OpenProject only, content unread); 14 reproducible pipeline (DVC, Quarto freeze).
No instances found of: travel/conference logistics, grant ceilings or funder deadlines, risk registers, harvest/follow-up-output obligations.

## Not established (agent)
Plane milestones; Taiga and Focalboard features; OpenProject milestones/calendar sync (read an index only); Taskwarrior storage and dependency behaviour; licences GitHub reported as NOASSERTION (Focalboard, adr-tools, MADR, Quarto, ADR collection) were not opened; Obsidian claims are from aggregators; Plane MCP, Cookiecutter DS and grant-tracker survey from snippets; Turing Way guide not followed (301 redirect); not searched: Project TIER code, OSF templates, ADR Guard, kgai, Org-mode, Zotero-linked trackers, GitHub Projects API limits. Suggested test of the null result: a GitHub topic search for grant-management or an Awesome-list scan.
Decision framing (agent): build the missing obligation layer on a file-based base (Backlog.md / CCPM) versus adopt a database tool (OpenProject). Not decidable from this scan alone.
