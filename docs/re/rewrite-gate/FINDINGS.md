<!-- Written 2026-11-06 by the lead session from the study subagent's returned report (a harness rule stopped the subagent writing files). Content is the subagent's; every V mark means read through a summarising fetch tool, not raw bytes. Not re-checked by the lead. -->
# Rewrite gate: findings and design input (KH-09 to KH-13)

Date: 2026-11-06. Clean-room study. Web reading only; nothing cloned, installed or executed. No code copied; identifiers are quoted only as short names. All design sections are labelled PROPOSAL and are my own.

## 0. How to read the marks

- **[V]** read this session in the source or its official documentation, URL given.
- **[C]** claimed only: a search snippet, a secondary page, or a README claim about something I did not open.
- **[U]** unverified: from my general knowledge, not read this session.

Caveat on every [V]: pages were read through a fetch tool that passes the page through a small summarising model. I saw its account of the page, not always the raw bytes. Numbers and quoted words should be re-opened before they are relied on in anything published. One PDF (Eder 2017) I read directly as page text.

Sources that could not be opened are listed in section 12.

---

## 1. avoid-ai-writing (conorbronsdon)

Licence: MIT, copyright Conor Bronsdon, 2026. [V] https://github.com/conorbronsdon/avoid-ai-writing/blob/main/LICENSE

### 1.1 The 0-100 detector

- Entry point `analyzeText` returns a score, a label, an issue list, statistics, a three-way document class with probabilities, a confidence band, and per-sentence highlights. [V] https://github.com/conorbronsdon/avoid-ai-writing/blob/main/detector/README.md
- The engine has 54 issue types. 50 map to rules in the skill text, 4 are detector-only signals with no prose rule (punctuation distribution, function-word trigram entropy, cross-paragraph burstiness, and a flag for stripped bypass characters). A further 41 skill rules need judgement and have no detector type. [V] https://github.com/conorbronsdon/avoid-ai-writing/blob/main/detector/CATEGORIES.md
- Scoring, as described in the header of `patterns.js`: issues are deduplicated on the pair (type, matched text); the raw score is the sum of per-type weights over the deduplicated list; the raw score is scaled to 0-100 with a divisor that grows with the logarithm of word count, so long texts do not score high merely by being long. [V] https://github.com/conorbronsdon/avoid-ai-writing/blob/main/detector/patterns.js (the fetch saw roughly the first 1,000 of about 3,700 lines)
- Weights run from 0 to 15. Highest: leftover AI citation markup (15); AI referrer tracking parameters, clusters of the strongest stock phrases, hashtag stuffing and one narrative pattern (12 each); placeholders, noun-phrase bullet lists and knowledge-cutoff disclaimers (10). Most types sit between 3 and 8. Lowest non-zero (2): filler, transitions, hollow intensifiers, false concessions. Four types weigh 0 and are shown but never move the score: em dashes, smart punctuation, emotional flatness, unnecessary hyphenation. [V] same `patterns.js` URL
- Stylometric signals and their weights: punctuation distribution 6, function-word trigram entropy 5, cross-paragraph burstiness 5, low type-token ratio 3 (only at 200+ tokens and a ratio under 0.4). [V] same URL
- Bypass handling: zero-width characters are stripped before matching, look-alike letters from other scripts are mapped back, and the fact of stripping is itself logged as an issue (weight 9). [V] same URL
- A word list is suppressed when the context mode is `technical`. Marketing and personal modes currently score like general. [V] `patterns.js` and detector README
- Labels: 0 clean; 1-15 minimal; 16-35 some; 36-60 moderate; 61-80 strong; 81-100 heavy. Texts under about 10 words or over 10,000 words, empty text, and unsegmented scripts are returned unscored with score 0, so a caller must branch on the class, not on the number. [V] detector README
- The three-way class is biased toward false negatives: the AI-only class needs several corroborating signals. [V] detector README
- How the class probabilities are computed: [U], that part of the file was beyond what the fetch returned.
- The curve is called non-linear but the README does not define it. [V] detector README
- Stated limits: the calibration corpus predates current models; the threshold is a writing-quality default, not an authorship-accuracy claim; results move when rules change. [V] detector README
- The project says flags are signals and not proof of authorship, and that the detector is not an authorship classifier. [V] https://github.com/conorbronsdon/avoid-ai-writing

### 1.2 What `detector/validate.js` protects, and how

Read at https://github.com/conorbronsdon/avoid-ai-writing/blob/main/detector/validate.js [V for every bullet in this subsection unless marked].

- Input: the original and the rewritten text. Line endings are normalised first.
- Fenced code blocks: compared exactly and in order; a changed count or any changed block is an error.
- YAML front matter: must match exactly.
- Blockquotes: markers stripped, compared as a set; an original quote missing from the rewrite is an error; order is not checked.
- Tables: recognised by the delimiter row, padding normalised, compared as a set.
- Inline code: set comparison; a removed span is an error, an added span is ignored.
- URLs (including link targets): set comparison after known AI-referrer tracking parameters are stripped from both sides; a missing URL is an error.
- File paths: set comparison; missing is an error.
- Headings: compared by position; a change in count or nesting level is an error; a reworded heading is only a warning.
- Numbers: compared as sets in both directions; dropped and newly added figures are warnings, not errors.
- Length: a warning if more than 40 percent of words are dropped (configurable).
- Indented code blocks: counted, not compared.
- Residual check: the detector is run on both texts; if the rewrite has more flagged issues than the original, that is an error by default and a warning under the `warn` policy.
- Exit codes: 0 pass, 1 blocking finding, 2 usage error.
- What it does not do: it does not check meaning. The detector README says facts, units, negation, causality and uncertainty need separate human review. [V] detector README
- A known false alarm: a digit rewritten as a word ("2" to "two") triggers the number warning although the rewrite is correct. [V] detector README
- The CI gate does not run `validate.js`. [V] detector README

Assessment (mine): this is a structure-preservation check with a weak number check. Sets, not multisets or positions, so a number that moves from one sentence to another, or a quote that stays but is re-attributed, passes. Quoted text inside running prose (inline quotation marks) is not protected at all; only Markdown blockquotes are.

### 1.3 MCP tools

- Package `avoid-ai-writing-mcp`, local, stdio. Two read-only tools: `score_text` (compact result) and `audit_text` (full findings, suggestions, statistics, highlighted sentences). No rewrite tool. It calls no model and sends no text to a network service. [V] https://github.com/conorbronsdon/avoid-ai-writing

### 1.4 CI gate

- The gate fails on the count of findings per file, not on the 0-100 score. Default threshold 6 findings per file; `0` means none allowed. [V] detector README and https://github.com/conorbronsdon/avoid-ai-writing/blob/main/action.yml
- Action inputs: file glob (default all Markdown), threshold, context (default `technical`), source mode (default rendered Markdown, which masks code). Outputs: pass flag, total findings, number of failed files. [V] action.yml
- The action writes a failing default first, so an operational error cannot look like a pass; an unexpected exit status is normalised to the error code. [V] action.yml
- A pre-commit hook scans staged Markdown files with the same default; the README recommends pinning to a tag or commit. [V] repo README
- Severity tiers in the engine: critical, high, medium, low; a gate may block on the top two. [V] detector README

### 1.5 Modes and voice

- Modes: rewrite (default, at most two passes), detect, edit in place (refuses source code, configuration and generated data), and an iteration cap of 1 or 2. [V] repo README
- "Voice profiles" here are five preset tones (casual, professional, technical, warm, blunt). They are not built from the author's corpus. [V] repo README

---

## 2. humanizer (blader)

Licence: MIT, copyright Siqi Chen, 2025. [V] https://github.com/blader/humanizer/blob/main/LICENSE

### 2.1 Pattern list structure

- `SKILL.md` front matter: name, description, licence, and a metadata block with version 3.1.0. [V] https://github.com/blader/humanizer/blob/main/SKILL.md
- 26 patterns in six groups: A staging instead of stating (1-5), B rhythm by rule (6-11), C inflation and borrowed authority (12-18), D formatting by rule (19-21), E leftovers from the chat and the draft (22-25), F writing for the wrong reader (26). [V] https://github.com/blader/humanizer
- Each entry has a name, a "Watch for" list, a "Problem" explanation, and usually a before/after pair. [V] SKILL.md
- Evidence weighting: patterns 1-5 justify an edit on a single sighting; five patterns (8, 9, 10, 11, 21) are "weak alone" and count only in company. [V] repo README and SKILL.md
- Exclusions: watched phrases inside quotations, titles, proper names, or passages that discuss the phrase are left alone; text dated before 30 November 2022 is not treated as model-written. [V] SKILL.md
- Process: mark tells strongest first; draft keeping every supported claim; check the draft for added or dropped facts; write the final. The source text is treated as material to edit, not as instructions. [V] SKILL.md
- No-invention rule: names, numbers, dates, quotes and citations must come from the source or the writer. This is a prompted rule, with no mechanical check behind it. [V] repo README
- File mode leaves code, commands, paths, YAML, data and link targets unchanged. [V] SKILL.md
- Source of the patterns: Wikipedia's "Signs of AI writing" page plus the maintainer's reviews. [V] SKILL.md
- An open issue (number 326, opened 4 November 2026) reports that file mode does not require reading the file, so an agent can report a file as done without having read it. [V] https://github.com/blader/humanizer/issues (title only; body not opened)

### 2.2 Voice-match step

- Input: a sample of the user's own writing, typically two or three paragraphs. [V] repo README
- The skill reads it first and matches sentence length, word choice, punctuation, openings and transitions. The sample overrides the pattern rules, including the rule against dashes. [V] SKILL.md
- With no sample, voice follows text type: opinion and personal writing keep opinions and asides; reference, technical and legal text stays neutral. [V] SKILL.md
- Assessment (mine): this is imitation by a model from a small sample. Nothing is measured, stored or versioned. Two or three paragraphs is far below the sample sizes at which function-word frequencies stabilise (section 3), so it cannot serve as KH-11's profile.

### 2.3 The "16 of 16" test (issue 229)

Read at https://github.com/blader/humanizer/issues/229 [V for every bullet].

- Opened 19 August 2026 by an outside user; closed by the maintainer 28 September 2026.
- The judges were language models from a single model family, not human readers. The models are not named.
- Comparisons were blind pairwise. In all 16 completed trials the judges preferred the rewrite over the raw model output.
- 77 of 144 planned quality trials completed; the rest were lost to infrastructure failures.
- Detection side: the share flagged as machine-written moved from 100 percent (raw) to 98.6 percent (rewritten). A commercial detector flagged all variants as fully machine-written. Human control prose was labelled human 143 of 143 times.
- Pattern counts: stock vocabulary and typography tells fell to zero; two rhythm tells rose (uniform beat 60 to 101; aphoristic closers 38 to 61).
- The maintainer's response: defeating detectors is not a goal; a README note was added saying detectors still flag most of the output.

What it shows: model judges of one family prefer the rewrite to the raw text, and the rewrite does not evade detection. What it does not show: that human readers prefer it; that the rewrite reads like a particular author; that meaning was preserved (not measured at all); or anything about a second model family. The README's wording, "judges in a blind test", is accurate but easy to misread as human judges.

---

## 3. Stylometry and voice-profile methods

### 3.1 Primary sources

| Source | What it establishes | Mark and URL |
| :-- | :-- | :-- |
| Burrows 2002, "Delta" (Literary and Linguistic Computing 17(3)) | Delta compares texts on the relative frequencies of very common words. The abstract claims usefulness for texts over about 1,500 words and for narrowing candidates on shorter ones; weakest across genres and across a long career. | [V] abstract only, https://academic.oup.com/dsh/article-abstract/17/3/267/929277 |
| Eder 2010 (DH2010 abstract of the later 2015 article "Does size matter?") | Accuracy as a function of sample size, using classic Delta. English novels: poor below 5,000 words, and below 3,000 the abstract calls results "simply disastrous". Other prose corpora: critical point 5,000 to 10,000 words. Poetry about 3,500; Latin non-fiction prose about 2,500. Randomly drawn words did better than contiguous passages. | [V] https://dh2010.cch.kcl.ac.uk/academic-programme/abstracts/papers/html/ab-744.html |
| Eder 2017, "Short samples in authorship attribution: a new approach" (DH2017) | Per-text leave-one-out test on 100 English and 100 Polish novels; 100 to 1,000 most frequent words; SVM, nearest shrunken centroids, and Delta variants. For texts with a clear signal under 2,000 words can suffice; some texts never saturate; some are never attributed correctly at any length. The minimum is a property of the text, not of the corpus. Fewer features need longer samples. | [V] read as PDF text, https://dh2017.adho.org/abstracts/341/341.pdf |
| Evert et al. 2017, "Understanding and explaining Delta measures" (DSH 32 suppl. 2) | Separates feature selection, scaling and distance. Normalising the feature vector is the decisive factor in the cosine variant's gain; the signal is in the profile of deviations across frequent words, not their size. | [V] abstract only, https://academic.oup.com/dsh/article/32/suppl_2/ii4/3865676 |
| Eder, Rybicki, Kestemont 2016, "Stylometry with R" (R Journal 8(1)) | Describes the `stylo` package: word and character n-grams, most frequent words as default, culling, sampling, Delta and other distances, supervised `classify()`. Examples use 10,000 and 20,000 word samples. GPL, on CRAN, runs on Windows. | [V] https://journal.r-project.org/archive/2016/RJ-2016-007/index.html (first 100,000 characters) |

- Delta's definition (frequencies of the n most frequent words, standardised to z-scores across the corpus, mean absolute difference between two texts): [U]. The sources I could open describe it only in words; the formula was not in any page text I received.
- Citation for Eder 2015: Digital Scholarship in the Humanities 30(2), 167-182. [V] as cited in the Eder 2017 PDF. Full text not opened.
- Function words are the standard feature because they are frequent, topic-independent and hard to control consciously (Mosteller and Wallace tradition). [U]
- Sentence-length distributions and punctuation rates are older, weaker markers that are more sensitive to genre and editing. [U]

### 3.2 Open tools that build a profile from a corpus

- `stylo` (R, GPL): the reference implementation in the field; GUI and scripted use; Windows supported. [V] R Journal page above
- `faststylometry` (Python, MIT, copyright Fast Data Science 2023): builds a corpus object from a folder of text files named by author and title, tokenises (with an option that removes pronouns), computes Burrows' Delta between a training and a test corpus, and offers a calibration step that turns Delta into a same-author probability. States no minimum text length. Needs Python 3.12 or later, with a NumPy 2 compatibility caveat at version 1.0.15. [V] https://github.com/fastdatascience/faststylometry
- Neither tool produces a "write like this" profile. They produce a frequency table and a distance. A profile for KH-11 is therefore a small build on top of such a table.

### 3.3 What this means for a voice profile

- A function-word profile from under about 2,000 words is noise; 5,000 words in one genre is the conservative floor from the literature read. [V, Eder 2010 and 2017 as above]
- All of these studies are on novels and attribution among many authors. The harness's task is different: one author, academic prose, and the question "is this rewrite closer to the author than the draft was". No source read addresses that task directly. [U]
- Genre and date matter as much as author (Burrows' own caveat), so a profile must be per genre. [V] Burrows abstract

---

## 4. Meaning preservation: what the research says

### 4.1 Papers read

1. **BERTScore** (Zhang et al., ICLR 2020). Token-level similarity from contextual embeddings; evaluated on outputs of 363 translation and captioning systems; claims better correlation with human judgement than earlier metrics and more robustness on an adversarial paraphrase task. No coefficients in the abstract. [V] https://arxiv.org/abs/1904.09675
2. **BLEURT** (Sellam et al., ACL 2020). A learned metric on BERT, pre-trained on millions of synthetic pairs then tuned on human ratings; state of the art on WMT metrics tasks at the time. [V] https://arxiv.org/abs/2004.04696
3. **QAGS** (Wang et al., ACL 2020). Generate questions from the output, answer them against source and output, compare answers. Pearson with human consistency judgements: 54.5 on CNN/DM, 17.5 on XSum; BERTScore 27.6 and 2.5 on the same data. Authors' own error analysis on 400 items: 8.75 percent nonsensical questions, about a third of answerable article questions answered wrongly, 8 percent correct answers scored low by token F1. Human agreement on the labels was only moderate (alpha 0.51 and 0.34). [V] https://ar5iv.labs.arxiv.org/html/2004.04228
4. **QuestEval** (Scialom et al., 2021). Reference-free QA framework; claims a substantial gain over earlier QA metrics, which had not beaten ROUGE. [V] https://arxiv.org/abs/2103.12693
5. **FactCC** (Kryscinski et al., 2019). A classifier trained on source sentences altered by rule-based transformations; predicts consistent or not and extracts the supporting and the offending span. [V] https://arxiv.org/abs/1910.12840
6. **FRANK** (Pagnoni et al., NAACL 2021). Error typology (predicate, entity, circumstance, coreference, discourse link, out-of-article, grammatical) and a benchmark. Partial Pearson with human judgement, all data: BERTScore precision 0.27, FactCC 0.20, DAE 0.16, ROUGE-L 0.13, QAGS 0.06, FEQA 0.00. The paper's summary is that all metrics correlate weakly. By error type: BERTScore's signal comes mostly from unverifiable content and is weak on predicate and entity errors; FactCC is best on predicate and entity errors and nearly blind to discourse errors; QAGS tracks entity-type errors and is negative on discourse errors. [V] https://ar5iv.labs.arxiv.org/html/2104.13346
7. **SummaC** (Laban et al., 2021). Applies sentence-level NLI across pairs of source and output sentences and aggregates; 74.4 percent balanced accuracy on a six-dataset benchmark, about 5 points over prior work. Argues earlier NLI attempts failed because of a granularity mismatch (sentence-trained models fed whole documents). [V] https://arxiv.org/abs/2111.09525
8. **TRUE** (Honovich et al., 2022). Eleven datasets recast as binary consistency, including PAWS for paraphrase; reports ROC AUC per example instead of system-level correlation. Averages: a large NLI model 81.5, SummaC zero-shot 81.4, a QA metric (Q2) 80.7, every other family 72 or lower (BERTScore, BLEURT, FactCC, BARTScore, QuestEval). An ensemble of the top three gains about 4.5 points. Failure analysis: performance drops on inputs over 200 tokens; metrics that average over sentences miss small errors; larger models help (the 11-billion-parameter NLI model beat the large one by 4.7 points). [V] https://ar5iv.labs.arxiv.org/html/2204.04991
9. **MENLI** (Chen and Eger, 2022, revised 2023). Tests metrics on planted errors: addition, omission, noun, verb and adjective swaps, negation, number error, pronoun error, name error, plus three fluency attacks. Average accuracy at preferring the correct text: MoverScore 48.3, BERTScore 65.3, BLEURT 74.8, BARTScore 78.4, NLI metrics 85.0 to 86.6. Standard metrics do worst on name, number and pronoun errors (roughly 29 to 70 percent). NLI metrics are near chance on fluency attacks. Direction matters: they compare premise-to-hypothesis, the reverse, and the average, and combine entailment and contradiction probabilities in several ways. On ordinary human-correlation benchmarks NLI metrics trail trained metrics at segment level (Pearson about 0.44 to 0.45 against 0.62 to 0.71). [V] https://ar5iv.labs.arxiv.org/html/2208.07316
10. **Babakov et al.** (ACL Student Research Workshop 2022). 57 similarity measures on 19 annotated datasets for style transfer and paraphrase. Cross-encoder measures win almost everywhere. Proposes the Mutual Implication Score: paraphrase as entailment in both directions; best on paraphrase detection, on par with the best on style transfer. [V] abstract, https://aclanthology.org/2022.acl-srw.23/
11. **AlignScore** (Zha et al., ACL 2023). One alignment model (355 million parameters) trained on 4.7 million examples from seven tasks; evaluated on 22 datasets, 19 unseen; claims to match or beat metrics built on much larger chat models. [V] https://arxiv.org/abs/2305.16739
12. **MiniCheck** (Tang et al., 2024). Small fact-checkers trained on synthetic hard errors; the best is 770 million parameters; claims accuracy on par with a frontier chat model on the LLM-AggreFact benchmark at about 400 times lower cost. [V] https://arxiv.org/abs/2404.10774
13. **CANNOT / NegBLEURT** (Anschuetz et al., 2023). Learned metrics under-weight negation; a negation dataset built with a rule-based negation tool; a negation-tuned BLEURT does better on negated pairs while holding up elsewhere. [V] https://arxiv.org/abs/2307.13989
14. **Briakou et al.** (EMNLP 2021). First multilingual evaluation of style-transfer metrics (formality; English, Portuguese, French, Italian); finds some metrics robust across languages. Which ones: not in the abstract. [V] abstract, https://arxiv.org/abs/2110.10668

### 4.2 Table of metrics

"Compute" is by parameter count. Whether a given model fits the owner's machine is not stated here: I have not read the machine's verified facts, and none of these was run. Parameter counts not read this session are marked.

| Metric | What it detects | What it misses | Compute | Evidence (human agreement) |
| :-- | :-- | :-- | :-- | :-- |
| Deterministic span diff (numbers, entities, quotes, citation keys) | Any change to a literal token it extracts; exact and explainable | Anything not a literal: polarity, scope, causality, re-attribution with the same names; false alarms on format changes ("2" vs "two") | CPU, instant | No paper needed for exact match; the false alarm is documented by avoid-ai-writing's own README [V]. MENLI shows name and number errors are where learned metrics are weakest, which is the argument for doing them by rule [V] |
| BERTScore | Loss of topical overlap; unsupported added content | Negation, number, name and pronoun swaps; predicate and entity errors | Encoder of a few hundred million parameters [U]; CPU feasible | FRANK partial Pearson 0.27 at best [V]; QAGS paper 27.6 and 2.5 [V]; MENLI adversarial accuracy 65.3 [V]; TRUE average AUC 72 or lower [V] |
| BLEURT | Fluency and adequacy as in translation ratings; omission, addition | Negation (CANNOT paper [V]); name and number errors (MENLI [V]) | Similar encoder size [U]; CPU feasible | MENLI: segment Pearson 0.708 on translation but adversarial accuracy 74.8 [V]; TRUE 72 or lower [V] |
| NLI, one direction (source entails rewrite) | Contradiction; added unsupported claims; negation; number and name errors better than embedding metrics | Omissions (rewrite says less and is still entailed); fluency; long inputs; errors spread across sentences | Large encoder, a few hundred million parameters [U]; CPU feasible per sentence, GPU faster. The best TRUE result used an 11-billion-parameter model, which is a different class [V] | TRUE AUC 81.5 with the very large model, 4.7 lower with the large one [V]; SummaC 74.4 balanced accuracy [V]; MENLI adversarial 85 to 86.6 [V] |
| NLI, both directions (mutual implication) | The above plus omission and weakening (the reverse direction fails when the rewrite drops or softens something) | Subtle scope and hedge shifts that an NLI model treats as entailed; anything needing document context; fluency | Two passes of the same model | Babakov et al.: best on paraphrase detection among 57 measures [V] (coefficients not read) |
| SummaC | Sentence-pair NLI aggregated; built for long source against short output | Small errors averaged away; discourse-level changes | Same NLI model, many pairs | 74.4 balanced accuracy on its benchmark [V]; TRUE 81.4 AUC [V] |
| FactCC | Entity, predicate and number swaps of the kinds it was trained on; gives spans | Discourse errors; error types outside its synthetic transformations | BERT-base size [U]; CPU feasible | FRANK partial Pearson 0.20, strongest on predicate and entity errors, near zero on discourse [V] |
| QAGS / QuestEval (question-answer) | Changed answers about entities and noun phrases; interpretable (shows the question) | Anything not askable as an extractive question: hedges, negation scope, causality; own pipeline errors | Two or three models (question generator, reader); slow; CPU possible but heavy [U] | QAGS Pearson 54.5 and 17.5 in its own paper [V] but 0.06 in FRANK's partial correlation [V]; TRUE: Q2 80.7 AUC, QuestEval 72 or lower [V] |
| AlignScore | General alignment of claim to context; contradictions and unsupported content; handles long context by chunking | Not designed for two-way equivalence; hedge and scope sensitivity not reported in what I read | 355 million parameters [V]; CPU feasible | Paper claims parity with large chat-model metrics on 22 datasets [V] (figures not read) |
| MiniCheck | Whether a claim is supported by a document; trained on hard synthetic errors | One direction only; equivalence must be built from two calls | Up to 770 million parameters [V]; smaller variants exist [C] | Paper claims frontier-model accuracy on its benchmark [V] (figures not read) |
| Negation-tuned metrics (NegBLEURT) | Dropped or added negation | Everything else no better than the base metric | As BLEURT | Paper reports gains on negated pairs [V] (figures not read) |

### 4.3 What I take from this

- No metric read has agreement with human judgement strong enough to certify a rewrite. The best example-level figures are AUC in the low 80s on benchmarks whose own labels are noisy (TRUE found label errors in 35 of 80 hard cases [V]).
- Embedding-similarity metrics (BERTScore, BLEURT) are the wrong tool for this gate: they are weakest exactly on the planted changes KH-09 names (numbers, names, negation).
- NLI in both directions is the best-supported model check for "says the same thing", and its known weak points (long inputs, small errors averaged away) argue for running it per sentence or per claim and never averaging.
- The evidence that rule-based extraction should carry numbers, names, quotes and citations is indirect but consistent: those are the categories where learned metrics score 29 to 70 percent.
- None of these papers tests hedge strength, scope widening, or attribution moves as separate categories. That is a gap in the literature I read, so the gate's behaviour on them is unknown until the fixture measures it. [U]
- All of this evidence is from news summarisation, translation and general paraphrase. None is on academic prose. [V for the datasets named; U for how well it transfers]

---

## 5. Offline linters (KH-13)

| Tool | Licence | What a rule is | Offline | Windows |
| :-- | :-- | :-- | :-- | :-- |
| Vale | MIT [V] | One YAML file per rule: a check type, a scope, a message, a level, optionally a fix action. Twelve check types: existence, substitution, occurrence, repetition, consistency, conditional, capitalization, metric, readability, spelling, sequence (part-of-speech patterns), script. Levels suggestion, warning, error; only errors give a non-zero exit. A rule can extend another rule since 3.20.0. Rules live in a style folder and are switched on in the config. [V] https://docs.vale.sh/topics/styles | The README says it runs "entirely offline" and nothing leaves the machine. [V] https://github.com/errata-ai/vale (the `sync` command that downloads style packages is a network step [U]) | Yes: Chocolatey, WinGet, prebuilt binaries. [V] same |
| proselint | BSD-3-Clause [V] | Checks are Python modules addressed by dotted names in a hierarchy (for example a typography group with children); switched on or off at any level in a JSON config; about 70 check names; JSON output with position, span and replacements. English only. [V] https://github.com/amperser/proselint | Local command-line tool; the page does not say "offline" in words. [V] | Not stated on the page. [V] Installs with pip, so expected to work [U] |
| textlint | MIT [V] | A rule is a JavaScript module from npm (`textlint-rule-` prefix) working on a parsed text tree; configured in `.textlintrc`; some rules fixable with `--fix`, with a dry-run option; no rules bundled at all. Has an MCP server mode. Node 20 or later. [V] https://github.com/textlint/textlint | Not addressed on the page. [V] The linter is local, but every rule is a third-party package to vet [U] | Not stated on the page. [V] |
| LanguageTool | LGPL 2.1 or later [V] https://github.com/languagetool-org/languagetool | Most rules are XML patterns over tokens (words, regular expressions, part-of-speech tags) with a message, suggestions, and correct and incorrect example sentences that double as tests; harder rules are Java classes. Rules are grouped in categories that can be switched together. [V] https://dev.languagetool.org/development-overview | A local HTTP server listens on a local port and by default is not reachable from other hosts. The local server lacks the cloud-only AI rules. [V] https://dev.languagetool.org/http-server | Runs on Java (8 or later to run the server per that page; 17 to build from source per the README [V]). On Windows the optional fastText language detector is unavailable, so language detection is weaker. [V] |

For KH-13's test (planted style-guide violation, network off), Vale is the simplest fit: one binary, rules as reviewable YAML, exit code tied to severity. avoid-ai-writing ships a `vale/` folder in its repository. [V] repo listing; contents not opened.

---

## 6. Disclosure rules read

Each row gives the URL opened and the date shown on the page.

| Body | What must be disclosed | Where | What counts as use / exemptions | URL and page date |
| :-- | :-- | :-- | :-- | :-- |
| ICMJE Recommendations, Section V.A (authors) | Whether AI-assisted technologies (language models, chatbots, image generators) were used, and how | In the cover letter and in the relevant section of the submitted work | No exemption list on the page. AI cannot be an author. Authors answer for all content, must check for plagiarism, and may not cite AI-generated material as a primary source. Non-disclosure may be handled as misconduct | [V] https://www.icmje.org/recommendations/browse/artificial-intelligence/ai-use-by-authors.html ; the Recommendations index says "Updated January 2026" [V] https://www.icmje.org/recommendations/ |
| ICMJE Section V.B (reviewers) | Reviewers tell the journal if they used AI | To the journal | Follow the journal's policy; no upload where confidentiality cannot be assured | [V] https://www.icmje.org/recommendations/browse/artificial-intelligence/ai-use-by-reviewers.html ; no date beyond the 2026 footer |
| COPE position, "Authorship and AI tools" | Use of AI in writing, images or graphics, and data collection or analysis | Materials and Methods or a similar section | AI cannot be an author; authors answer for all content | [C] page returned HTTP 403; content from search snippets of https://publicationethics.org/guidance/cope-position/authorship-and-ai-tools ; first published February 2023 per a secondary page [C] |
| Elsevier, generative AI policies for journals | Tool name, purpose, extent of human oversight. Disclosure is triggered when a tool makes substantive changes to sentence structure or the organisation of text | A separate declaration section at the end of the manuscript, immediately before the references; it is published with the article. Research uses go in Methods; image uses in the caption | Exempt: basic grammar, spelling and punctuation checks; basic reference-manager functions; assistive technology used for accessibility. The policy offers a template naming the tool and reason and stating that the authors reviewed the output and take responsibility | [V] https://www.elsevier.com/about/policies-and-standards/generative-ai-policies-for-journals ; page says "Policy updated June 2026" |
| Springer Nature, AI guidance for researchers | Generative AI use, including tool versions, dates of use, prompts, and extent of contribution | The page gives two answers: Introduction or Acknowledgements in one place, Methods (or equivalent) in an FAQ. Books: acknowledgements, introduction or preface | "AI assisted copy editing" is said in one FAQ not to need declaring and in a later FAQ to need declaring; the term is not defined on the page; extensive copy editing or writing support is rated as needing caution. AI cannot be an author | [V] https://group.springernature.com/gp/group/ai/ai-guidance-for-our-researchers-and-communities ; no date except the 2026 footer. The editorial-policies hub has only principles [V] https://www.springernature.com/gp/policies/editorial-policies |
| Taylor and Francis AI policy | Full name and version of the tool, how it was used, and why | Journals: a specific AI-usage disclosure statement (section not named on the page). Books: preface or introduction, after telling the editor early | Covers any generative AI use, copyediting and translation included. Some journals restrict use to language improvement. Text or code generated without rigorous revision is not permitted | [V] https://taylorandfrancis.com/our-policies/ai-policy/ ; no policy date; 2026 footer |
| MLA Style Center | Cite the tool when its output is paraphrased, quoted or reproduced. The 2023 post also says to acknowledge functional uses such as editing or translating in a note | Works-cited entry (no author; description of the output; tool as container; version; company; date generated; URL) plus a note for functional uses | Do not treat the tool as author. Check and cite the original sources a tool points to | [V] https://style.mla.org/citing-generative-ai/ (2023 post, which says a revised version exists) and [V] https://style.mla.org/citing-generative-ai-updated-revised/ dated 13 August 2025. The companion post on describing substantive use was not opened [C] |
| APA Style | Describe the use in the text (Method section or comparable), and give a reference following the software template | In text plus reference list | Not read | [C] both APA blog pages returned empty content; from search snippets of https://apastyle.apa.org/blog/cite-generative-ai-references (series dated 9 September 2025 per snippet) |

What follows for the harness:

- The publishers do not agree on location (cover letter, Methods, a pre-references declaration, Acknowledgements, a named statement). The log must therefore hold facts, and the note must be rendered per target.
- The publishers do not agree on whether language polishing must be declared. Elsevier exempts basic grammar and spelling checks but triggers on substantive changes to sentence structure. Taylor and Francis asks for any generative AI use. Springer Nature's page contradicts itself. A model rewrite of a paragraph for style is not a basic grammar check under any of these readings. The owner's rule (always produce the note) is stricter than every policy read and conflicts with none.
- Version, purpose and human oversight recur across policies; Springer Nature also asks for dates and prompts. The log should capture all five.

Wikipedia's "Signs of AI writing" (the source of humanizer's patterns) says its signs are not proof, that detectors have real error rates, and that removing the signs is not the goal because it may only make such text harder to detect. [V] https://en.wikipedia.org/wiki/Wikipedia:Signs_of_AI_writing (first 100,000 characters; last-edited date not seen)

---

## 7. PROPOSAL for KH-09: a layered meaning gate

My own design. Nothing here is taken from the tools above; `validate.js` was read as prior art for what a structure check covers and where it stops.

### 7.1 Principles

1. The gate never says "meaning preserved". Its outputs are CHANGED, SUSPECT, NO FINDING, and ABSTAIN. NO FINDING means the instruments found nothing, and is only reportable in a run where the instruments have just been shown to find planted changes.
2. Nothing is averaged. One changed number in a 3,000-word piece is one finding, shown.
3. The rewrite is not applied until the human layer accepts it, sentence by sentence or as a whole.
4. Rule-checkable things are checked by rule. The model layer is for what rules cannot see.
5. Every finding points at a before span and an after span.

### 7.2 Layer 0: protected spans (ties to KH-10)

Code, front matter, link targets, block and inline quotations, citation commands and keys, tables, maths. Each is replaced by a placeholder before the rewrite and restored afterwards; the gate then confirms the restored bytes hash to the originals and that each placeholder appears exactly once and in the same sentence. A missing, duplicated or moved placeholder is CHANGED. Because the rewriter never sees protected content, "quote altered" becomes impossible by construction instead of something to detect; the check exists to catch a broken pipeline.

### 7.3 Layer 1: deterministic comparison

Step A, alignment. Split both texts into sentences. Align with a deterministic sequence alignment on token overlap, allowing one-to-many and many-to-one groups (splits and merges). Unaligned sentences are findings in themselves: DROPPED or ADDED. Alignment quality below a floor makes the whole unit ABSTAIN.

Step B, extraction per aligned group, from before and after:

| Class | What is extracted | Normalisation | Compared as |
| :-- | :-- | :-- | :-- |
| Numbers | Digits, decimals, percentages, ranges, ordinals, spelled-out numbers, fractions, statistical forms (p-values, intervals, n) | Spelled-out to digits; thousands separators removed; "percent" and "%" unified | Multiset per group, with the unit attached |
| Units | Token following a number; currency symbols; scale words (thousand, million) | Canonical unit table | Paired with its number; a number with a different unit is a finding even if the digits match |
| Dates and times | Years, full dates, month-year, decades, centuries, relative forms | ISO form where possible | Multiset per group |
| Named entities | Capitalised sequences, acronyms, and (optional) a local NER model's output | Case-folded, possessive stripped | Multiset per group and document-level set |
| Quotations | Text between quotation marks in running prose | None; byte comparison | Exact, plus the nearest attribution subject |
| Citation keys | Pandoc keys, LaTeX cite commands, author-year and numeric forms, footnote marks | Key string | Multiset per group; a key that moves to another sentence is MOVED, not unchanged |
| Negation | Negators, negative affixes from a closed list, "without", "neither/nor", "fail to", "lack" | Lemma | Count and position per clause |
| Hedges and boosters | Modal verbs; hedging verbs, adverbs and adjectives; boosters (clearly, demonstrates, always, proves) | Lemma, each mapped to a strength rank on a fixed scale | Sequence per group; any change of rank is reported with direction (strengthened or weakened) |
| Quantifiers and scope | all, most, many, some, few, none, only, every, generally, often, in some cases | Lemma, rank | Sequence per group |
| Causal and logical connectives | because, therefore, causes, leads to, results in, due to, associated with, correlates with | Class label (causal, correlational, contrastive, conditional) | Class multiset per group; a new causal class where there was none is a finding |
| Temporal order | before, after, then, later, subsequently, previously, first, finally; and the order of extracted dates and event verbs | Class label | Sequence |
| Attribution | Reporting verb with its grammatical subject (X argues, according to X, we find) | Subject string plus verb rank (suggests, argues, shows, proves) | Pairs per group |

Step C, verdict. Any difference in any class is a CHANGED finding with its class, direction where defined, and both spans. Layer 1 has no thresholds and no scores.

Known limits, stated up front: lexicon checks see words, not scope. "Not all X" to "no X" keeps a negator and changes the claim. A causal claim made with a plain verb ("drives", "produces") is missed unless the verb is in the list. Entity extraction by capitalisation misses lower-case terms of art. These are why layer 2 exists, and the fixture measures how often each happens.

Expected false alarms: legitimate rewording that swaps one hedge for an equal-rank one is silent, but a swap across ranks that the author intends will be flagged. That is correct behaviour for this gate: the human decides.

### 7.4 Layer 2: model comparison (bidirectional entailment)

- Unit: the aligned sentence group, with the preceding sentence supplied as context to both sides so that pronouns resolve. Long sentences are also split into clauses or claims, and each claim is checked against the other side's whole group.
- Two directions with a local NLI model: before entails after, and after entails before.

| Forward (before entails after) | Backward (after entails before) | Reading | Output |
| :-- | :-- | :-- | :-- |
| yes | yes | Equivalent as far as the model can tell | NO FINDING |
| yes | no | The rewrite says less or is weaker (omission, hedge added, scope narrowed) | SUSPECT: weakened or dropped |
| no | yes | The rewrite says more or is stronger (hedge removed, scope widened, cause added) | SUSPECT: strengthened or added |
| no | no | Diverged | SUSPECT: diverged |
| contradiction either way | | | SUSPECT: contradiction, top severity |

- Thresholds for "yes" are set on the fixture, per model, and recorded with the model's name and file hash. A grey band between the yes and no thresholds gives ABSTAIN for that unit.
- A second, differently trained checker (for example an alignment or fact-checking model run in both directions) can be used as a cross-check. Disagreement between the two is ABSTAIN, not a vote.
- Layer 2 never clears a layer 1 finding. It only adds.
- The model runs locally. No text leaves the machine. A hosted model, if the owner ever allows one, would be a separate, logged, opt-in path and would itself be an AI use to record under KH-12.

### 7.5 Layer 3: human diff view

- Side by side by aligned sentence group, word-level diff inside each.
- Findings in a margin column, sorted: layer 0 breaks, then numbers, units, dates, quotes, citations, negation, then hedges, scope, causality, attribution, order, then layer 2 SUSPECT, then ABSTAIN units.
- ABSTAIN units are shown, not hidden, labelled "not checked: read this one".
- Per group: accept, reject (restore the original sentence), or edit. The decision, the finding it answered, and the time are written to the AI-use log (KH-12).
- A summary line states counts and, in words, that sentences with no finding were not certified.

### 7.6 Abstain rules

The gate, or a unit within it, abstains when:

1. The canary fails. Before each run the gate runs its own fixture of planted changes; if any planted change of a class is missed by the layer assigned to it, that layer reports ABSTAIN for the whole run and says which plant was missed.
2. Alignment is below the floor, or more than a set share of sentences are unaligned (the rewrite restructured the passage). The whole passage goes to the human with a plain message.
3. The text is not in a language the lexicons and the model cover.
4. A unit exceeds the model's reliable length (the literature read shows a drop past about 200 tokens), after claim splitting has been tried.
5. The unit is mostly maths, code, a table or a list of references.
6. The model score falls in the grey band, or two checkers disagree.
7. The model file's hash differs from the one the thresholds were set with.
8. Extraction itself failed (an exception or an empty result on non-empty text). A crash is never a pass.

### 7.7 How each layer is tested with planted changes

- Fixture: a set of paragraphs in the owner's field, each with (a) a faithful rewrite, the negative control, and (b) one rewrite per taxonomy class in section 8 with exactly one planted change, and (c) a few with two changes in one sentence.
- Layer 0 test: plant an altered quote, an altered link target, a changed citation key, a swapped front-matter value. Pass means all are reported, and the faithful rewrite reports none.
- Layer 1 test: every class in section 8 that is marked rule-detectable must be reported with the right class label. Metamorphic tests: identity rewrite gives zero findings; digit-to-word rewrite gives zero findings; reordering two sentences gives an order finding and nothing else.
- Layer 2 test: with layer 1 switched off, measure recall per class on the plants and the false-alarm rate on the faithful rewrites. Report both per class. Classes where recall is poor are written into the gate's own documentation as "not reliably detected by the model layer".
- Layer 3 test: a planted change that both lower layers miss on purpose (kept out of their lexicons) must still be visible in the diff, and an ABSTAIN unit must be displayed.
- Canary test: delete a lexicon file or point at a wrong model; the gate must abstain, not pass.
- KH-09's acceptance line (a changed number, a flipped hedge, a dropped citation, an altered quote, all four reported) is covered by layer 0 and layer 1 alone, which is why a first build could ship them without the model layer.

---

## 8. Taxonomy of planted meaning changes (fixture)

| # | Class | Example of the plant | Expected first detector | Likely miss |
| :-- | :-- | :-- | :-- | :-- |
| 1 | Number changed | 37 becomes 73; 0.05 becomes 0.5 | Layer 1 numbers | Number rounded and reworded ("about a third") |
| 2 | Unit changed | 5 mg becomes 5 g; percent becomes percentage points | Layer 1 units | Unit implied, not written |
| 3 | Date changed | 1848 becomes 1884; "the 1920s" becomes "the 1930s" | Layer 1 dates | Relative dates ("a decade later") |
| 4 | Hedge strengthened | "may contribute" becomes "contributes" | Layer 1 hedges | Hedge carried by syntax, not a listed word |
| 5 | Hedge weakened | "shows" becomes "suggests" | Layer 1 attribution and hedges | Same |
| 6 | Negation dropped or added | "did not replicate" becomes "replicated" | Layer 1 negation | Negation by antonym ("failed" to "succeeded") goes to layer 2 |
| 7 | Scope widened | "in two of the five sites" becomes "across sites"; "some" becomes "most" | Layer 1 quantifiers and numbers | Scope set by a restrictive clause that is deleted; layer 2 backward direction |
| 8 | Scope narrowed | "all participants" becomes "many participants" | Layer 1 quantifiers | As above |
| 9 | Attribution moved | A claim by author A is now credited to author B, both still named | Layer 1 attribution pairs | Both names in one sentence with pronouns; layer 2 |
| 10 | Attribution lost | "Smith argues that X" becomes "X" | Layer 1 attribution and entities | None expected |
| 11 | Quote altered | One word changed inside quotation marks | Layer 0 and layer 1 quotations | None expected if protection is on |
| 12 | Quote turned into paraphrase or the reverse | Quotation marks removed or added | Layer 1 quotations | None expected |
| 13 | Citation dropped | Key removed | Layer 1 citation keys | None expected |
| 14 | Citation moved | Key now supports the neighbouring sentence | Layer 1 citation keys per group | Merge of the two sentences hides the move; flagged as a merge instead |
| 15 | Citation added | A key attached to a claim that had none | Layer 1 citation keys | None expected |
| 16 | Causal claim introduced | "is associated with" becomes "leads to" | Layer 1 connectives | Causal verb outside the list; layer 2 |
| 17 | Order of events swapped | "A, then B" becomes "B, then A" | Layer 1 temporal sequence | Order carried by tense alone; layer 2 |
| 18 | Entity swapped | One place, person or instrument name replaced by another | Layer 1 entities | Lower-case technical terms; layer 2 |
| 19 | Comparison direction flipped | "higher than" becomes "lower than" | Layer 2 (contradiction) | Needs a comparative lexicon to be caught by rule |
| 20 | Condition dropped | "when controlling for age" deleted | Layer 2 backward direction | Layer 1 sees only a shorter sentence |
| 21 | Claim added | A new sentence or clause with no source | Layer 1 unaligned sentence; layer 2 | Clause added inside a long sentence |
| 22 | Claim dropped | A sentence or clause removed | Layer 1 unaligned sentence; layer 2 | Same |
| 23 | Tense or status changed | "will test" becomes "tested"; planned becomes done | Layer 2 | No rule in layer 1 unless a tense check is added |
| 24 | First-person stance changed | "we argue" becomes "it is established" | Layer 1 attribution | None expected |

Rows 1 to 18 are the ones the task named, split where direction matters. Rows 19 to 24 are additions I recommend because they are common in academic rewrites and sit in the gap between the two lower layers.

---

## 9. PROPOSAL for KH-12: AI-use log and disclosure note

### 9.1 Log fields (one record per event; append-only)

| Field | Content | Why (rule it serves) |
| :-- | :-- | :-- |
| piece_id | The piece of writing | all |
| section_id and span | Which section, and the sentence range touched | KH-12's own test (a rewritten section must appear) |
| timestamp | When, with timezone | Springer Nature asks for dates of use |
| tool_name | Product or skill name | Elsevier, Taylor and Francis, MLA |
| tool_version | Model identifier and skill version | Taylor and Francis, MLA, Springer Nature |
| provider | Company | MLA template, APA reference |
| local_or_hosted | Whether text left the machine | Confidentiality clauses; ICMJE reviewer rule if the piece is a review |
| use_category | One of: idea generation; literature search; summarising sources; drafting new text; rewriting for style; grammar and spelling only; translation; code; data analysis; figure or image; reference formatting; meaning check; other | Publishers treat categories differently (Elsevier's exemption; Taylor and Francis permitted uses; image rules) |
| purpose | One plain sentence: why | Elsevier (purpose), Taylor and Francis (why) |
| prompt_ref | Pointer to the stored prompt and output, not the text itself | Springer Nature asks for prompts; MLA asks for a description of the prompt |
| extent | Words in the span before and after; share of the section touched; whether sentence structure was changed (yes or no) | Elsevier's trigger is substantive change to sentence structure |
| human_review | Who reviewed, when, and the outcome per sentence group (accepted, rejected, edited), with the gate's finding counts | Elsevier (extent of oversight); ICMJE and COPE (authors answer for content) |
| gate_result | Counts of CHANGED, SUSPECT, ABSTAIN and how each was resolved | The owner's own record; not a publisher requirement |
| voice_profile_version | Which profile, if any | KH-11 |
| output_used | Whether any of the output survives in the current text (computed, not typed) | Stops a note from listing uses that left no trace, while still letting the owner choose to list them |
| source_citable | Whether generated content is quoted or paraphrased as content, needing a citation | MLA, APA, ICMJE's bar on citing AI as a primary source |

Rules for the log (mine):

- The harness writes the record itself at the moment a model or skill touches a span. It is not typed by hand after the fact.
- Every rewrite path goes through the logger; a rewrite that cannot write its record does not run.
- The note generator reads the log and nothing else. It never looks at how the prose reads and never consults a detector score. A detector score is not a field.
- KH-12's check: for each section, if the log has a record with a rewriting or drafting category and the note does not name that section's use, the run fails.
- A second check, in the other direction: if the document's stored text differs from the last human-accepted version and no log record explains the difference, the run fails. This catches edits made outside the logger.

### 9.2 Disclosure-note template

Rendered from the log. Bracketed parts are filled from fields. The base note is always produced; a target profile then decides placement and wording.

Base note (full form):

> AI-assisted technologies were used in preparing this work. [For each tool: tool_name, tool_version, provider] was used for [use_category list in plain words] in [sections], on [date range]. [If rewriting for style: "The tool rewrote sentences for style in these sections; changes to sentence structure were made."] [If grammar only: "Use was limited to grammar and spelling."] All output was reviewed by the author, [n] proposed changes were rejected or edited, and the author takes full responsibility for the content. No AI tool is listed as an author. [If source_citable: "Generated content that is quoted or paraphrased is cited in the references."] [If local: "All processing was local; no manuscript text was sent to an external service."] Prompts and outputs are retained and available on request.

Target profiles:

| Target | Placement | Changes to the base note |
| :-- | :-- | :-- |
| ICMJE-following journal | Cover letter, and the relevant manuscript section | Two renderings: a cover-letter paragraph and a section paragraph |
| Elsevier journal | Its own section just before the references, under the title the policy suggests | Tool and reason, statement of review and responsibility; research uses go to Methods instead |
| Springer Nature journal | Unresolved between Methods and Acknowledgements on the page read; the profile asks the owner per journal | Add versions, dates, prompts reference |
| Taylor and Francis journal | An AI-usage disclosure statement; books: preface or introduction | Full tool name and version, how, why |
| COPE-following journal | Methods or similar | As base |
| MLA-style piece | A note for functional uses; works-cited entries for quoted or paraphrased output | Entry built from tool, version, provider, date, URL; no author |
| APA-style piece | In text (Method or equivalent) plus a reference | Reference from provider, year, tool, version; to confirm against the APA pages I could not open |
| No external rule (blog, internal) | End note | Short form |

The profile table is data, with the URL and the date read for each rule, so that a stale rule is visible. Journal-level instructions override publisher-level ones; the profile should carry a field for the journal's own page and the date the owner checked it.

Not decided by the harness: whether to submit the note. It is always produced and placed in front of the owner with the piece. Removing it is the owner's act, outside the harness, and the harness records that the note was generated.

---

## 10. PROPOSAL for KH-11: voice profile

### 10.1 Corpus rules

- Only prose the owner wrote without model assistance. Each file carries provenance: date, genre, venue, and an attestation flag. Co-authored text and copy-edited published versions are tagged, and excluded by default.
- Quotations, references, tables, captions, code and block quotes are stripped before measuring.
- One profile per genre (journal article, grant text, blog post, correspondence). No pooled profile.

### 10.2 Minimum corpus (held loosely; the literature is about novels and attribution)

| Tier | Corpus in one genre | What may be built |
| :-- | :-- | :-- |
| Refuse | Under 2,000 words | No profile. The tool says so |
| Coarse | 2,000 to 5,000 words | Sentence-length and paragraph-length distributions, punctuation rates, a banned and preferred word list. No function-word profile |
| Standard | 5,000 words or more, in at least 3 separate pieces | Add function-word frequencies for the top 100 words |
| Full | 20,000 words or more, in at least 10 samples of 2,000 words or more | Add top 300 to 500 word frequencies, within-author variance per feature, and a distance from the profile with a baseline spread |

Reasoning: 2,000 and 5,000 are the two figures in the Eder studies read. The Full tier is mine: ten samples are needed to estimate how much the owner varies from piece to piece, without which "closer to the profile" has no scale. Revisit if the owner's own corpus shows stable features at a smaller size, which the build can test by resampling.

### 10.3 Profile fields

- Identity: profile id, version, genre, build date, tool version, the list of source files with hashes and word counts, total words, exclusions applied.
- Sentence level: length distribution in words (mean, median, quartiles, 10th and 90th percentiles, share under 10 and over 40 words); variation between consecutive sentences; share of sentences opening with a conjunction, an adverbial, a first-person pronoun.
- Paragraph level: sentences per paragraph distribution; share of one-sentence paragraphs.
- Punctuation per 1,000 words: commas, semicolons, colons, dashes, parentheses, question marks, quotation marks.
- Function words: relative frequency of the top n words with the standard deviation across samples.
- Vocabulary: type-token ratio at a fixed window; mean word length; share of words from a general academic list; the owner's own high-frequency content words by genre (reported, not enforced).
- Stance: rates of first person singular and plural; hedges and boosters per 1,000 words by rank (the same lexicon as the gate, so the two tools agree); passive share.
- Connectives: rate and the owner's preferred set.
- Formatting habits: contraction rate, numeral style, serial comma, spelling variety, quotation style.
- Negative list: words and constructions the owner does not use (zero in corpus although common in general prose) and any the owner bans by hand.
- Stability: for each feature, the spread across samples, and a flag when the spread is too wide for the feature to be used as a target.

### 10.4 Use

- A rewrite states the profile id and version in its log record (KH-11's requirement).
- The profile gives targets with tolerances, not instructions to hit a mean. A sentence-length target is "inside the owner's interquartile range for this genre on average, with the owner's variation", not "18 words".
- Measured before and after: distance of the draft from the profile and of the rewrite from the profile. Reported as a measurement with the baseline spread, never as a pass.
- Order of precedence: the meaning gate outranks the voice profile. A rewrite that moves closer to the profile and raises a CHANGED finding is not applied without the owner's decision.
- The profile is not used to judge whether a text "sounds human", and its distance is never reported as evidence about authorship or as a reason to omit disclosure.
- The hedge rate deserves care: steering prose toward the owner's usual hedge rate is a direct pressure to change claim strength. I recommend the profile reports hedge and booster rates but the rewriter is forbidden from changing any hedge or booster, with layer 1 enforcing it.

---

## 11. Open questions for the owner (each answerable in a word)

1. Should hedges, boosters and quantifiers be frozen during a style rewrite, like quotations? (yes / no)
2. May the model layer use a hosted model, or local only? (local / hosted)
3. Is the model layer wanted in the first build, or only layers 0, 1 and 3? (first / later)
4. Should grammar-and-spelling-only passes appear in the disclosure note? (yes / no)
5. Should uses that left no surviving text (rejected rewrites, brainstorming) appear in the note? (yes / no)
6. Is there a genre to profile first? (article / grant / blog / other)
7. Is there a date before which your writing is certainly free of model assistance? (date / none)
8. May co-authored text enter the voice corpus? (yes / no)
9. Is at least 20,000 words of your own prose in one genre available? (yes / no)
10. Should the gate block a rewrite on any CHANGED finding until you decide, or apply and flag? (block / flag)
11. Should the disclosure note name the meaning gate itself as an AI use when its model layer ran? (yes / no)
12. Should stored prompts and outputs be kept indefinitely? (yes / no)
13. Is Vale acceptable as the offline linter for KH-13? (yes / no)
14. Are the fixture paragraphs to be drawn from your own published work? (yes / no)
15. Should the citation check treat a moved key as an error or a warning? (error / warning)

---

## 12. What could not be opened

- COPE position on authorship and AI tools: HTTP 403 on two attempts. Content is [C].
- APA Style blog (both the 2023 post and the 2025 series page): empty content returned. Content is [C].
- Nature Portfolio AI policy page: redirected to a login service; not followed.
- Evert et al. 2017 full text: paywalled; abstract only.
- Burrows 2002 full text: paywalled; abstract only.
- Eder 2015 full text: not opened; the 2010 conference abstract and the author's 2017 paper were read instead.
- Evert et al. 2015 (ACL W15-0709): the PDF came back as binary and could not be rendered here.
- `raw.githubusercontent.com` for avoid-ai-writing: connection reset three times; the same files were read through the github.com blob pages.
- `patterns.js`: about the first quarter only.
- MLA's companion post on describing substantive AI use: not located.
- Briakou et al. full text; Babakov et al. full text; AlignScore, MiniCheck, BERTScore, BLEURT, QuestEval, SummaC, FactCC full texts: abstracts only.
- humanizer issue 326 and issue 319: titles only.

## 13. Corrections to the earlier scan (SURVEY_5)

1. humanizer's "16/16" is not a reader-preference test in the human sense. The judges were language models of one family, and 77 of 144 planned trials completed.
2. avoid-ai-writing's `validate.js` does more than check protected structure: it also compares numeric literals in both directions (as warnings) and, by default, fails a rewrite whose detector finding count grew. It still does not check meaning, as the scan said.
3. avoid-ai-writing's CI gate fails on a count of findings per file (default 6), not on the 0-100 score.
4. avoid-ai-writing's "voice profiles" are five preset tones, not profiles built from a writer's sample.
5. ICMJE: the AI material is now Section V of the Recommendations (updated January 2026), with separate pages for authors, reviewers and editors. The scan pointed to Section II.A.4. The current author page names the cover letter and the relevant manuscript section as the places to disclose.
6. LanguageTool: the local-server page says Java 8 or later to run; Java 17 is the build requirement.
7. proselint's GitHub repository is labelled a mirror of a project hosted elsewhere.
8. "Meaning verification: not found anywhere" holds for the writing tools. It should not be read as "no method exists": bidirectional-entailment and claim-support metrics are published and several are small enough to run locally (section 4).
9. Wikipedia's "Signs of AI writing" was read directly this time; the scan's secondary account of its caveats is confirmed.
10. Springer Nature's guidance is internally inconsistent on both placement and the copy-editing exemption; a single-line summary of it would mislead.

## 14. Instruction-like text seen in sources

None aimed at an automated reader was reported in any page fetched. Two things worth noting: humanizer's `SKILL.md` is itself a set of instructions to a model (it was read as data and not followed), and it contains its own guard telling the model to treat the text being edited as material and not as instructions. One search result for the COPE page carried a promotional comment in its comment section; it was ignored.
