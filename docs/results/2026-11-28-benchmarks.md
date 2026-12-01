# Benchmarks, 2026-11-28

Harness: knowledge-harness at commit d833bb2ab81d2799dbf48df2e29177710f79bebb (origin/main), package version 0.0.0, Python 3.12.3 under `uv`. Run date for every number below: 2026-11-28. No model of any kind was used in any run; no paid or keyed service was called. The citation check asked Crossref and OpenAlex, both free and public, one request at a time, with the harness's own generic User-Agent (`knowledgeharness/0.0.0`) and no contact address. Every interval is an exact two-sided 95% Clopper-Pearson interval. Where a count is "k/N", N includes abstentions and items the check could not read; abstentions are always listed in their own column and are never counted as a catch or as a pass.

## 1 What ran

| # | Set | Harness part and entry point | Status |
|---|---|---|---|
| 1 | 104-reference set (Badalova and Mayr) | Increment 1, citation existence and metadata (CL stage 2), `kh citations check --live` | Run on all 104 |
| 2a | MENLI adversarial sets (PAWS-ori, PAWS-back) | Increment 2, rewrite gate layers 0, 1, 3, `RewriteGate.review` (no command-line entry exists) | Run, deterministic sample |
| 2b | TRUE benchmark | same | Run on 7 of its 11 datasets, deterministic sample |
| 2c | SummaC benchmark | same | Run on 1 of its 6 datasets (FRANK), which is the same data as the TRUE FRANK run |
| 3a | SciFact | Increment 4 pre-checks (`claims.prechecks.prechecks`) and paraphrase locator (`claims.passage.locate_passage`) | Run on the dev split |
| 3b | LLM-AggreFact | none | Not downloaded: gated |
| 3c | AttributionBench | none | Not downloaded: file host not allowed |

The support judge (increment 8) is not on main and was not run on any claim-support set. Rewrite-gate layer 2 does not exist in this build; layers 0, 1 and 3 ran, and no layer needed a local model, so none was skipped for that reason.

## 2 The 104-reference set

### 2.1 Source

Badalova and Mayr, "Detecting Hallucinated and Suspicious Citations: What Current Tools Can and Cannot Do" (arXiv:2607.22693). Dataset: "Manual Reference Verification Dataset for Hallucinated and Suspicious Citation Detection Tools", Zenodo DOI 10.5281/zenodo.21457492, version 1.0.0, published 2026-07-20, licence CC-BY-4.0. Files used: `manual_reference_verification_dataset.csv` (SHA-256 46bacd05613159795fc62afe51f9b66aaaee35b587fce9b820cb4740a97cd627) and `README.md`. The dataset holds 104 references from three documents (P1 24, P2 15, P3 65), each labelled `verified` (71) or `problematic` (33) by the authors' manual check, plus each of five tools' flagged / not_flagged result. The authors describe it as a convenience sample, built to include different kinds of bibliographic problem, and say it must not be used to estimate how common hallucinated citations are. The same applies to the numbers here.

### 2.2 Method

The dataset holds each reference as one free-text string; the harness reads BibTeX or CSL-JSON through its file adapter. The strings were therefore converted to BibTeX by a fixed set of string rules (one rule set per source document's reference style; no model; the manual labels were not used). The rules were fixed before the first lookup and not changed afterwards; the parse of each reference is kept beside the results. The command run was `kh citations check refs.bib --live --recordings DIR --json`. A reference counts as flagged when the harness's own `flagged` field is true. `existence` NOT FOUND, SINGLE INDEX ONLY, any flag-level reason code (for example AUTHOR DIFFERS, YEAR DIFFERS, VENUE DIFFERS, DOI NOT FOUND) and UNCHECKED all set that field. No holdings table was supplied, so the holdings lookup did not run. Wall time for the check, live: 2 min 7 s.

### 2.3 Result

| Count | Harness | Published comparator: RefChecker | Published comparator: CheckIfExist |
|---|---|---|---|
| Problematic references flagged (caught) | 32/33 = 97.0% (95% CI 84.2 to 99.9) | 32/33 = 97.0% (84.2 to 99.9) | 31/33 = 93.9% (79.8 to 99.3) |
| Problematic references not flagged (missed) | 1/33 | 1/33 | 2/33 |
| Verified references flagged (false alarms) | 49/71 = 69.0% (95% CI 56.9 to 79.5) | 36/71 = 50.7% (38.6 to 62.8) | 34/71 = 47.9% (35.9 to 60.1) |
| Verified references not flagged | 22/71 | 35/71 | 37/71 |
| Abstentions or "not checked" (UNCHECKED) | 0 of 104 | not reported in the dataset | not reported in the dataset |

The comparator counts are the tools' columns in the dataset CSV, recounted here; they match the published figures. Their conditions differ from this run: the authors tested the tools between June and July 2026 on the public interfaces of each tool, in the input formats each supported, and their "flagged" is a standardised binary of each tool's own output. This run was made on 2026-11-28 on text converted by the rules above, against two indexes only. The comparison is therefore indicative. On the problematic references the harness is level with RefChecker. On the verified references it flagged more than either comparator; the intervals for 49/71 and for 36/71 overlap, so the sample does not separate them with confidence.

By document:

| Document | Problematic caught | Verified flagged |
|---|---|---|
| P1 (24 references) | 3/3 | 20/21 |
| P2 (15 references) | 4/4 | 6/11 |
| P3 (65 references) | 25/26 | 23/39 |

By what the harness reported (existence status):

| Existence status | Problematic (33) | Verified (71) |
|---|---|---|
| NOT FOUND (flagged) | 22 | 10 |
| SINGLE INDEX ONLY (flagged) | 6 | 34 |
| CONFIRMED WITH DIFFERENCES, flagged | 4 | 5 |
| CONFIRMED WITH DIFFERENCES, not flagged (differences were info-level only) | 0 | 17 |
| CONFIRMED (not flagged) | 1 | 5 |

Of the 34 verified references flagged only for being found in one index, 17 carried no other flag-level reason: the single-index rule alone flagged them. Flag-level reasons on the 32 problematic references caught: NOT FOUND 22, AUTHOR DIFFERS 7, YEAR DIFFERS 4, VENUE DIFFERS 3, DOI POINTS ELSEWHERE 1, DOI NOT FOUND 1, INDEXES DISAGREE 1 (a reference can carry several). Reasons on the 49 false alarms: single-index only 17, NOT FOUND 10, AUTHOR DIFFERS 17, YEAR DIFFERS 8, TITLE DIFFERS 3, INDEXES DISAGREE 1.

The one missed problematic reference is P3 R55 (CoQA): the cited first author's given name is wrong (Sunil for Siva). Both indexes returned the right record and the harness compares author surnames only, so it reported CONFIRMED.

### 2.4 What the harness's input format could not take, and other limits

All 104 converted and were read by the file adapter; none was refused. The input carries title, authors, year, container, DOI, volume, issue and pages, and no URL or arXiv identifier field. Consequences:

- 21 references carry a real arXiv identifier and no DOI (17 verified, 4 problematic); the identifier could not be passed, so these were looked up by title and authors alone. Four more problematic references carry a placeholder identifier (for example 2305.XXXX).
- 11 references are web pages, standards, model cards or repositories identified by URL alone (P1 R2, R5, R6, R8, R9, R12, R17, R19; P3 R30, R33, R60); only their title, author and year went in. All 11 are verified references; 10 of the 11 were flagged, 5 of them NOT FOUND.
- The dataset text has "?" where the source had characters it could not hold (dashes, quotes, some accented letters). Five references have it in the title (P1 R14, P2 R6, R9, R13, P3 R38) and three in an author name (P2 R13, P3 R26, R29). Title and author comparison on those is affected; P2 R13 is flagged for its author difference partly for this reason. Single-byte accented letters in the CSV (the file is cp850, not UTF-8) were decoded as cp850.
- Conversion artefacts: a lowercase author written "sarin, parth" (P1 R20) was read as two people; collective authors (for example "OpenAI", "Gemma") were read as personal names or as a surname. These raise false alarms in an unknown number of cases.
- Policy: the harness treats a reference found in only one index as flagged. 34 of the 49 false alarms are of that kind.

## 3 Rewrite-gate meaning checks

### 3.1 Method

Entry point: `RewriteGate.review(piece, section, original, rewrite, info)` in `src/knowledgeharness/rewrite/gate.py`. It is the gate's own path for text that something else produced: integrity check, the gate's canary, protected spans (layer 0), alignment and comparison (layer 1), the plain-text diff, and the AI-use record (layer 3). Each pair was run as its own piece in a fresh data root, after recording the original as the accepted version. Settings were the defaults (hedges frozen, a CHANGED finding blocks). Pairs were mapped as original to rewrite: for MENLI the reference sentence to its paraphrase or to its perturbed version; for TRUE and SummaC the grounding text (the source) to the generated text, as the TRUE conversion script maps them.

Outcome per pair: flagged when the gate produced at least one CHANGED finding in any layer; abstained when it produced no finding and reported an abstention or a layer other than ok; clean otherwise. Nothing was counted as an error in any run (zero exceptions). A pair that is flagged but on which layer 1 abstained (the comparison layer gave no verdict) is counted as flagged and is shown in the "layer 1 abstained" column; its findings then came from layer 0 only.

For consistent pairs a flag is a false alarm; for inconsistent pairs a flag is a catch. Sampling: fixed seed 20261128, one random generator per subset keyed to the subset's name. MENLI: 1,000 consistent pairs and 300 pairs per perturbation type per dataset. TRUE subsets: at most 500 pairs per subset (whole subset when smaller). N is given in every row.

### 3.2 MENLI adversarial sets

Source: MENLI (Chen and Eger, "MENLI: Robust Evaluation Metrics from Natural Language Inference", arXiv:2208.07316), files `experiments/datasets/adv_datasets/paws_ori_google/data.csv` (SHA-256 2de2722e43b0d7d1…; 24,000 rows) and `paws_back_google/data.csv` (a8287864fd6f3538…; 24,000 rows) from the `main` branch of github.com/cyr19/MENLI, fetched 2026-11-28. The repository is MIT licensed. The sentences derive from PAWS (Google), whose licence text allows free use for any purpose with acknowledgement. Each row has a reference sentence, a paraphrase of it, and an adversarially perturbed version; twelve perturbation types. Nine change the content (add, drop, name, neg, num, pron, word_JJ, word_NN, word_VB) and are treated here as the meaning-changing, inconsistent pairs. Three (typo, jumble, subject_verb_dis) damage fluency and are not meaning changes in the authors' scheme, so they are reported separately and are not in the headline. Mapping: reference to paraphrase is consistent; reference to perturbed text is inconsistent. The authors built the perturbations to be worse than the paraphrase; they were not each checked by hand as meaning changes, and some "add" and "word" perturbations read as garbled text.

| Set / subset | N | Flagged (rate %; exact 95% CI) | of which with a layer 1 finding | Clean (no finding) | Abstained (no finding) | Items where layer 1 abstained | Errors |
|---|---|---|---|---|---|---|---|
| PAWS-ori: meaning-changing (9 types x 300) | 2700 | 2084/2700 (77.2%; 75.6 to 78.8) | 2075 | 552 | 64 | 73 | 0 |
| PAWS-ori: paraphrase, consistent | 1000 | 452/1000 (45.2%; 42.1 to 48.3) | 443 | 522 | 26 | 28 | 0 |
| PAWS-ori: fluency perturbation (3 x 300) | 900 | 576/900 (64.0%; 60.8 to 67.1) | 573 | 301 | 23 | 24 | 0 |
| PAWS-back: meaning-changing (9 types x 300) | 2700 | 2122/2700 (78.6%; 77.0 to 80.1) | 2118 | 520 | 58 | 62 | 0 |
| PAWS-back: paraphrase, consistent | 1000 | 475/1000 (47.5%; 44.4 to 50.6) | 462 | 491 | 34 | 35 | 0 |
| PAWS-back: fluency perturbation (3 x 300) | 900 | 596/900 (66.2%; 63.0 to 69.3) | 594 | 288 | 16 | 17 | 0 |

Caught means flagged on the meaning-changing rows; false alarms means flagged on the paraphrase rows. Per perturbation type, flagged out of 300 (abstained with no finding):

| Perturbation | PAWS-ori flagged / 300 (abstained) | PAWS-back flagged / 300 (abstained) |
|---|---|---|
| add | 197 (65.7%) (6) | 196 (65.3%) (3) |
| drop | 246 (82.0%) (7) | 256 (85.3%) (1) |
| name | 276 (92.0%) (12) | 278 (92.7%) (11) |
| neg | 293 (97.7%) (7) | 294 (98.0%) (6) |
| num | 293 (97.7%) (7) | 289 (96.3%) (11) |
| pron | 168 (56.0%) (9) | 180 (60.0%) (9) |
| word_JJ | 218 (72.7%) (6) | 226 (75.3%) (5) |
| word_NN | 195 (65.0%) (3) | 190 (63.3%) (6) |
| word_VB | 198 (66.0%) (7) | 213 (71.0%) (6) |
| typo (fluency) | 128 (42.7%) (6) | 122 (40.7%) (11) |
| jumble (fluency) | 255 (85.0%) (12) | 274 (91.3%) (4) |
| subject_verb_dis (fluency) | 193 (64.3%) (5) | 200 (66.7%) (1) |

Reading: negation and number changes are caught almost every time (96 to 98%); pronoun and addition changes least (56 to 66%). The gate also flags 45 to 48% of the consistent paraphrases, mostly with entity findings, because the gate reports any change in names, numbers, negation, quantifiers and similar items between original and rewrite whether or not the meaning moved; a human-written paraphrase that rewords a name or reorders content therefore trips it. About 2 to 3% of pairs are abstentions, almost all because the language check judged the pair not to be English. The gate is built to flag rewrites for a human to read, not to classify paraphrase against contradiction, and these results show that it does not separate the two by itself.

### 3.3 TRUE benchmark

Source: TRUE (Honovich et al., "TRUE: Re-evaluating Factual Consistency Evaluation", arXiv:2204.04991; github.com/google-research/true, Apache-2.0, `master` branch, conversion script `src/download_datasets.py`, SHA-256 4f3bb295e4483557…). The TRUE conversion was reproduced from that script (grounding to generated text; label 1 consistent, 0 inconsistent) on each constituent dataset fetched from the host the script names, where that host was allowed. Run: 7 of the 11 datasets.

| Dataset | Source file (SHA-256 prefix) | Licence | Full size, split used | N run |
|---|---|---|---|---|
| FRANK | github.com/artidoro/frank `data/human_annotations_sentence.json` (a17c6fb1…) | MIT | valid 671, test 1,575 | 500 + 500 |
| QAGS-CNN/DM | github.com/W4ngatang/qags `data/mturk_cnndm.jsonl` (5a6e2020…) | none found in the repository | 235 | 235 |
| QAGS-XSum | same, `mturk_xsum.jsonl` (1fb9af32…) | none found | 239 | 239 |
| BEGIN | github.com/google/BEGIN-dataset at commit 6f881995bca5405918f3138b04f29fdd2a1b73ae, `dev_05_24_21.tsv` (d4eb032e…) | CC BY 4.0 | dev 836 | 500 |
| DialFact | github.com/salesforce/DialFact `data/valid_split.jsonl`, factual type with non-empty evidence (bb707109…) | BSD-3-Clause | valid 8,689 | 500 |
| Q2 | github.com/orhonovich/q-squared `third_party/data/cross_annotation.csv`, two systems per row (b9c92dcf…) | Apache-2.0 | 1,088 | 500 |
| VitaminC | `vitaminc.zip` from the dataset author's site on github.com (49d82dc1…), dev | CC BY-SA 3.0 (licence file inside the archive) | 63,054 | 500 |

Not run, with the reason: SummEval (storage.googleapis.com, not allowed); MNBM (the annotations were downloaded but pairing them needs the XSum articles, whose Hugging Face copy is on a blocked file host); PAWS (storage.googleapis.com not allowed; the Hugging Face copy is on the same blocked file host); FEVER (the NLI-FEVER archive is on Dropbox, not allowed). Files on Hugging Face are served from us.aws.cdn.hf.co, which is not on the allowed list, so every Hugging Face data file tried failed.

| Set / subset | N | Flagged (rate %; exact 95% CI) | of which with a layer 1 finding | Clean (no finding) | Abstained (no finding) | Items where layer 1 abstained | Errors |
|---|---|---|---|---|---|---|---|
| BEGIN dev: inconsistent | 328 | 202/328 (61.6%; 56.1 to 66.9) | 73 | 14 | 112 | 241 | 0 |
| BEGIN dev: consistent | 172 | 109/172 (63.4%; 55.7 to 70.6) | 94 | 50 | 13 | 28 | 0 |
| DialFact valid: inconsistent | 302 | 179/302 (59.3%; 53.5 to 64.9) | 79 | 15 | 108 | 207 | 0 |
| DialFact valid: consistent | 198 | 141/198 (71.2%; 64.4 to 77.4) | 113 | 10 | 47 | 74 | 0 |
| Q2: inconsistent | 209 | 146/209 (69.9%; 63.1 to 76.0) | 86 | 7 | 56 | 116 | 0 |
| Q2: consistent | 291 | 215/291 (73.9%; 68.4 to 78.8) | 175 | 31 | 45 | 85 | 0 |
| VitaminC dev: inconsistent | 226 | 127/226 (56.2%; 49.5 to 62.8) | 105 | 0 | 99 | 121 | 0 |
| VitaminC dev: consistent | 274 | 192/274 (70.1%; 64.3 to 75.4) | 171 | 5 | 77 | 98 | 0 |
| FRANK valid: inconsistent | 330 | 322/330 (97.6%; 95.3 to 98.9) | 0 | 0 | 8 | 330 | 0 |
| FRANK valid: consistent | 170 | 164/170 (96.5%; 92.5 to 98.7) | 1 | 0 | 6 | 169 | 0 |
| FRANK test: inconsistent | 335 | 325/335 (97.0%; 94.6 to 98.6) | 0 | 0 | 10 | 335 | 0 |
| FRANK test: consistent | 165 | 162/165 (98.2%; 94.8 to 99.6) | 1 | 0 | 3 | 164 | 0 |
| QAGS-CNN/DM: inconsistent | 122 | 116/122 (95.1%; 89.6 to 98.2) | 6 | 0 | 6 | 116 | 0 |
| QAGS-CNN/DM: consistent | 113 | 113/113 (100.0%; 96.8 to 100.0) | 11 | 0 | 0 | 102 | 0 |
| QAGS-XSum: inconsistent | 123 | 122/123 (99.2%; 95.6 to 100.0) | 0 | 0 | 1 | 123 | 0 |
| QAGS-XSum: consistent | 116 | 115/116 (99.1%; 95.3 to 100.0) | 0 | 0 | 1 | 116 | 0 |

Reading: these sets pair a source text with something generated from it (a dialogue reply, a claim, a summary of a long article), which is not a rewrite of the source. The gate's alignment layer abstains on most of them ("alignment below the floor: the passage was restructured"), shown in the second-to-last column, and most flags are layer 0 findings (class `frozen`: words from the frozen lists of hedges, boosters, determiners, frequency and restrictor words, which the gate protects by default; also `quotation` and `code` spans) that appear on consistent and inconsistent pairs alike. In FRANK and QAGS the flag rate is 95 to 100% on both labels. The numbers show no discrimination between consistent and inconsistent text on these sets, and they say little about how the gate performs on its intended job. They are reported so that the mapping the task named is on record, not as a measure of fit.

### 3.4 SummaC benchmark

Source: SummaC (Laban et al., "SummaC: Re-Visiting NLI-based Models for Inconsistency Detection in Summarization", arXiv:2111.09525; github.com/tingofurro/summac, Apache-2.0; its loader `summac/benchmark.py` names each source). Of its six datasets only FRANK is reachable on the allowed hosts; it is the same data file as the FRANK run above (the split field in that file was used; it was not compared with SummaC's own split files), so those two rows stand for SummaC FRANK and were not run again. SummaC's own labelling code was not run; the TRUE conversion of the same file was used. Not run: CoGenSumm (tudatalib.ulb.tu-darmstadt.de), FactCC and SummEval (storage.googleapis.com), XSumFaith (annotation file reachable, the XSum articles are not), Polytope (needs CNN/DM articles from Hugging Face, blocked host).

## 4 Claim-support sets

The support judge (increment 8) is not on main and was not run. No claim-support set was given a support verdict.

### 4.1 Recorded sets

| Set | Version | Licence | Split sizes | Obtained |
|---|---|---|---|---|
| SciFact (arXiv:2004.14974) | `release/latest/data.tar.gz` from scifact.s3-us-west-2.amazonaws.com, fetched 2026-11-28, SHA-256 11c621288d41ac14… | CC BY-NC 2.0 (per the dataset card for allenai/scifact, revision 1fe54665deee011033b2dd98db5752e0d586fdfb) | corpus 5,183 abstracts; claims train 809, dev 300, test 300 (test labels are withheld) | Yes |
| LLM-AggreFact | Hugging Face lytang/LLM-AggreFact, revision 981dfd0bd8e58e7238a9ab92b2e6ea44bce918e4 | CC BY-ND 4.0 (per the card) | dev 30,420; test 29,320 (per the card) | No: the repository is gated and returns 401 without an account that has accepted its terms; no credential was used |
| AttributionBench (arXiv:2402.15089) | Hugging Face osunlp/AttributionBench, revision 62569e644f4186606f54f742178a4517431b42e1 | Apache-2.0 (per the card) | train, dev, test, test_ood; the card gives no counts | No: only the README was readable; the data files are served from us.aws.cdn.hf.co, which is not allowed |

### 4.2 SciFact dev: increment 4 checks

Entry points: `prechecks(claim, passage, known_names=...)` (numbers, names, strength words, scope words) and `locate_passage(sidecar, locator, claim, quotations)` with a one-page sidecar holding the abstract, in `src/knowledgeharness/claims/`. No model. Items: each dev claim paired with each document it cites, 340 pairs: 138 with gold label SUPPORT, 71 CONTRADICT, 131 NEI (the claim cites a document that gives no evidence either way). A pre-check finding counts as a flag. Wall time 1.8 s. Not run: the locator's quotation, page-range and verbatim paths and the page-map handling, because SciFact has no page numbers, quotations or page-delimited sidecars; only the paraphrase ranking path applies.

Pre-checks, claim against the gold evidence sentences (SUPPORT and CONTRADICT only; NEI has no gold passage):

| Gold label | N | Flagged (rate %; exact 95% CI) |
|---|---|---|
| SUPPORT (flag is a false alarm) | 138 | 39/138 (28.3%; 20.9 to 36.5) |
| CONTRADICT (flag is a catch) | 71 | 18/71 (25.4%; 15.8 to 37.1) |

Pre-checks, claim against the whole cited abstract:

| Gold label | N | Flagged (rate %; exact 95% CI) |
|---|---|---|
| SUPPORT | 138 | 34/138 (24.6%; 17.7 to 32.7) |
| CONTRADICT | 71 | 17/71 (23.9%; 14.6 to 35.5) |
| NEI | 131 | 60/131 (45.8%; 37.1 to 54.7) |

Findings are mostly NAME NOT IN PASSAGE and NUMBER NOT IN PASSAGE, which fire on supported and contradicted claims about equally; strength and scope findings are rare (a handful). There were no abstentions and no errors. The pre-checks compare surface items and cannot see a contradiction that rewords the claim, so a flag rate that is the same for SUPPORT and CONTRADICT is what the design predicts: they separate nothing here and are meant to run in front of the judge, not in place of it.

Locator (paraphrase ranking, claim against the abstract on a one-page sidecar). A hit is a located passage that contains at least one gold evidence sentence. The harness's outcome code for a located paraphrase is QUOTE ON PAGE; the other outcome seen is NO MATCHING PASSAGE ON PAGE, which is the check declining to place the claim, and is counted separately from a miss.

| Gold label | N | Located | Not located (NO MATCHING PASSAGE) | Hit, of all N (exact 95% CI) | Hit, of located |
|---|---|---|---|---|---|
| SUPPORT | 138 | 94 | 44 | 57/138 (41.3%; 33.0 to 50.0) | 57/94 (60.6%; 50.0 to 70.6) |
| CONTRADICT | 71 | 33 | 38 | 16/71 (22.5%; 13.5 to 34.0) | 16/33 (48.5%; 30.8 to 66.5) |
| NEI (no gold passage) | 131 | 17 | 114 | not applicable | not applicable |

## 5 Run records

| Run | Set and version | Licence | Part and entry point | Model | Counts | Wall time | Raw output |
|---|---|---|---|---|---|---|---|
| 1 | 104-reference set, Zenodo 10.5281/zenodo.21457492 v1.0.0 | CC-BY-4.0 | Increment 1, `kh citations check --live` | none | caught 32/33; missed 1; false alarms 49/71; UNCHECKED 0 | 2 min 7 s | `docs/results/bench-raw/refset104/` (per-reference result, converted BibTeX). Full records, parse log and the recorded Crossref and OpenAlex answers are in the scratchpad: `bench-out/refset104/` |
| 2a | MENLI paws_ori_google, paws_back_google, `main` branch 2026-11-28 | MIT (repository); PAWS text free with acknowledgement | Increment 2 gate layers 0, 1, 3, `RewriteGate.review` | none | see 3.2 | 191 s and 203 s for 4,600 pairs each | `docs/results/bench-raw/menli/` (identifiers and outcomes only) |
| 2b | TRUE: FRANK, BEGIN, DialFact, Q2, VitaminC | MIT, CC BY 4.0, BSD-3, Apache-2.0, CC BY-SA 3.0 | same | none | see 3.3 | 21 to 23 s per 500 pairs | `docs/results/bench-raw/true-begin/`, `true-dialfact/`, `true-frank-summac-frank/`, `true-q2/`, `true-vitaminc/` (identifiers and outcomes only) |
| 2b | TRUE: QAGS-CNN/DM, QAGS-XSum | no licence found | same | none | see 3.3 | 10 s each | Scratchpad only (`bench-out/gate/true_qags_*.out.jsonl`), because no licence permits redistribution |
| 2c | SummaC: FRANK only | Apache-2.0 (code); data as FRANK | same | none | same rows as TRUE FRANK | included above | included above |
| 3a | SciFact dev | CC BY-NC 2.0 | Increment 4 pre-checks and locator | none | see 4.2 | 1.8 s | `docs/results/bench-raw/scifact/` (identifiers, gold label, finding codes, locator outcome only) |

Downloads are in `bench-data/<set>/` under the scratchpad, one directory per set; the scripts that produced every number are in `bench-scripts/` there (`refs_to_bib.py`, `score_refset.py`, `build_pairs.py`, `run_gate.py`, `run_all_gates.sh`, `run_scifact.py`, `score_gate2.py`, `score_scifact.py`, `cp.py`). Per-item files in the repository hold identifiers and outcomes, not the datasets' text, except the converted BibTeX, which is the CC-BY-4.0 reference text.

## 6 Skipped and why

| Item | Reason |
|---|---|
| LLM-AggreFact | Gated on Hugging Face; needs an account that accepted the terms. No credential was used. |
| AttributionBench | Data files on us.aws.cdn.hf.co, not on the allowed list. |
| TRUE: SummEval, MNBM, PAWS, FEVER | Source files on storage.googleapis.com, Dropbox, or Hugging Face file hosts, none allowed. |
| SummaC: CoGenSumm, FactCC, SummEval, XSumFaith, Polytope | Source files or the articles they need on hosts that are not allowed. |
| MENLI: xpaws, wmt20_google, summ_google | Not attempted: the first two are cross-lingual or translation sets and the gate checks English prose only; the third was outside the time-box. |
| Support judge on any claim-support set | Increment 8 is not on main. |
| Locator quotation and verbatim paths on SciFact | SciFact has no quotations or page-delimited sources. |
