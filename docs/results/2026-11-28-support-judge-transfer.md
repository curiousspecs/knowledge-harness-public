# Support judge: transfer to two public claim-support sets, 2026-11-28

This is a transfer test. The judge was run exactly as configured in `2026-11-28-support-judge-calibration.md`: same model, same windows (1 and 2 adjacent sentences, at most 700 characters), same 256-token read, same fixed threshold **0.9707** (set once on WiCE's development half). Nothing was re-tuned on either set below. A pair is flagged DOES NOT when the best window's entailment score is below 0.9707, SUPPORTS otherwise; CANNOT TELL appears only where the judge is not called (no passage) or its output is unusable. Every verdict is still `shadow`; D13's set from the owner's field is still required before any verdict may leave shadow. The run was driven through the harness's own `Gateway` and `SupportJudge.raw` and the calibration module's flagging rule; the only added code is a loader and a driver outside `src/` (listed at the end).

## Configuration

| | |
| :-- | :-- |
| Code | worktree at `2bc0eb9e4deca8a2d1e482bb66f0b07d1df7f7ca` (inc/8-support-judge), unmodified |
| Model | `cross-encoder/nli-deberta-v3-base`, revision `6c749ce3425cd33b46d187e45b92bbf96ee12ec7`, Apache-2.0 |
| ONNX file | `onnx/model.onnx`, sha256 `369ebf04fce8206c83b8fd62e9dc860144f10351a7f885ed3076beb17b7c6dda` (downloaded again by the harness's `fetch_model`; matches the calibration record) |
| Configuration hash | `1e5c926a5625504ab9b4a539eb3c5e42af0c456e468c3737e9665efd863c634e` (matches the calibration record) |
| Threshold | 0.9707, fixed on WiCE, not changed |
| Machine | 4 CPUs, onnxruntime on the CPU, no hosted model, no key, no paid service |

Sensitivity is the share of not-SUPPORTS pairs flagged DOES NOT; false alarms are the share of SUPPORTS pairs flagged DOES NOT. An abstention is reported on its own and is neither a catch nor a false alarm; an abstained not-SUPPORTS pair stays in sensitivity's denominator. Intervals are exact (Clopper-Pearson) 95%, computed by the harness's `scoring.Rate`.

## Set 1: SciFact, dev split

| | |
| :-- | :-- |
| Source | SciFact (Wadden et al. 2020), `claims_dev.jsonl` and `corpus.jsonl` from the `data.tar.gz` release tarball already in the bench-data folder (tarball sha256 `11c621288d41ac144d29b13b0f8503b3820b7d6e8b1f6ff24dff335c196d76be`; claims_dev sha256 `86f0435d08fdb65d1aa41d1472684f57e6e71930626497bdf4d7a9ec1a632217`; corpus sha256 `b8d6c89624cb2ed74dee8938effc4f5d8bd2086887880af8110d64be4ceade62`). I did not download it and did not re-check its origin or version beyond these hashes. |
| Licence | CC BY-NC 2.0 (as given for the set; non-commercial) |
| Pairs | every (claim, cited abstract) pair of the 300 dev claims: **340 pairs** (138 SUPPORT, 71 CONTRADICT, 131 NOINFO). No sampling. |
| Passage | the cited abstract in full (sentences joined by newlines; title not included) |
| Mapping | SUPPORT is SUPPORTS; CONTRADICT is DOES NOT (WRONG DIRECTION); a cited abstract with no evidence is DOES NOT (NOT IN PASSAGE) |
| Wall time | 416.7 s for 340 judge calls (1.2 s per pair) |

| Measure | Counts | Rate | 95% interval |
| :-- | :-- | :-- | :-- |
| Sensitivity, all not-SUPPORTS | 194/202 | 0.96 | 0.92 to 0.98 |
| on CONTRADICT (WRONG DIRECTION) | 65/71 | 0.92 | 0.83 to 0.97 |
| on NOINFO (NOT IN PASSAGE) | 129/131 | 0.98 | 0.95 to 1.00 |
| False alarms (SUPPORT flagged DOES NOT) | 72/138 | 0.52 | 0.44 to 0.61 |
| Abstentions | 0/340 | 0.00 | 0.00 to 0.01 |

Reading: nearly every unsupported pair is flagged, including contradicted ones, but about half of the supported ones are flagged too. That is the same operating point as on WiCE (held-out sensitivity 0.83, false alarms 0.47), moved up in sensitivity. Sensitivity minus false-alarm rate is 0.44 here against 0.36 on WiCE's held-out half. SciFact's supported claims often rest on several abstract sentences or on inference from them, which a 1-or-2-sentence window cannot see together, so the high false-alarm rate is expected; this run does not separate that cause from the model's score being near 0 or 1.

## Set 2: AttributionBench, test and out-of-distribution test

| | |
| :-- | :-- |
| Source | `osunlp/AttributionBench` on huggingface.co, repository revision `62569e644f4186606f54f742178a4517431b42e1`; not gated, public |
| Licence | Apache-2.0 (as the dataset card states it; the card says the data are assembled from earlier datasets (ExpertQA, Stanford-GenSearch, AttributedQA, LFQA, HAGRID, BEGIN, AttrScore-GenSearch) and asks users to cite them; their own terms were not checked) |
| Files | `test_all_subset_balanced.jsonl` (1610 rows, sha256 `c2ff75dd4ea5cf12d86166ead66a96b42d5001a36daf02ff71303ef3317715a8`) and `test_ood_all_subset_balanced.jsonl` (1686 rows, sha256 `90d8f5363cec90197f80b3e896dad17e091a108a5bf282c3d515d48c9a01a934`); card sha256 `b90e7e73959c0b91966cb75cb330d03f16600e51f9c5a10c525787aa4ab31c6c` |
| Pairs | **400**, drawn from the 3296 rows of both test files pooled, stratified by file, source dataset and label in proportion to stratum size (largest-remainder rounding), inside each stratum ordered by sha256 of `kh-inc8-transfer-1/<row id>`. **Seed string: `kh-inc8-transfer-1`.** Result: 200 attributable, 200 not attributable; 194 from `test`, 206 from `test_ood`. Sorted-id hash of the sample `63efc8ef22c9aee10477a16634530ba03081f9879ce1cfeeb1624c942132c579`. |
| Claim and passage | the `claim` field as the claim; the `references` list joined by newlines as the passage (the question and the full response are not used; `webpage_references` is empty in these files) |
| Mapping | attributable is SUPPORTS; not attributable is DOES NOT (reason recorded as NOT ATTRIBUTABLE; the set gives no finer reason) |
| No passage | 9 of the 400 have an empty `references` list (all HAGRID). The harness's rule applies: no located passage, the judge is not called, the verdict is CANNOT TELL. These are the only abstentions. |
| Wall time | 523.9 s for 391 judge calls (1.3 s per pair) |

| Measure | Counts | Rate | 95% interval |
| :-- | :-- | :-- | :-- |
| Sensitivity (not attributable flagged DOES NOT) | 163/200 | 0.81 | 0.75 to 0.87 |
| False alarms (attributable flagged DOES NOT) | 91/200 | 0.46 | 0.38 to 0.53 |
| Abstentions, all | 9/400 | 0.02 | 0.01 to 0.04 |
| Abstentions among not attributable | 7/200 | 0.04 | 0.01 to 0.07 |
| Abstentions among attributable | 2/200 | 0.01 | 0.00 to 0.04 |

Per source dataset (counts are small; intervals are wide):

| Source (file) | Not attributable caught | Rate | 95% interval | Attributable flagged | Rate | 95% interval | Abstained |
| :-- | :-- | :-- | :-- | :-- | :-- | :-- | :-- |
| ExpertQA (test) | 33/37 | 0.89 | 0.75 to 0.97 | 28/37 | 0.76 | 0.59 to 0.88 | 0 |
| Stanford-GenSearch (test) | 34/36 | 0.94 | 0.81 to 0.99 | 18/36 | 0.50 | 0.33 to 0.67 | 0 |
| AttributedQA (test) | 12/14 | 0.86 | 0.57 to 0.98 | 4/14 | 0.29 | 0.08 to 0.58 | 0 |
| LFQA (test) | 10/10 | 1.00 | 0.69 to 1.00 | 7/10 | 0.70 | 0.35 to 0.93 | 0 |
| HAGRID (test_ood) | 45/66 | 0.68 | 0.56 to 0.79 | 24/66 | 0.36 | 0.25 to 0.49 | 9 |
| BEGIN (test_ood) | 20/27 | 0.74 | 0.54 to 0.89 | 4/27 | 0.15 | 0.04 to 0.34 | 0 |
| AttrScore-GenSearch (test_ood) | 9/10 | 0.90 | 0.55 to 1.00 | 6/10 | 0.60 | 0.26 to 0.88 | 0 |

Reading: the rates are close to WiCE's held-out rates (sensitivity 0.83, false alarms 0.47), so the fixed threshold transfers in the sense that the operating point stays about where it was. It does not transfer in the sense of becoming usable: nearly half of attributable pairs are flagged. Rates differ by source: the judge flags most attributable ExpertQA pairs (28/37) and few BEGIN ones (4/27), with HAGRID's sensitivity lowest (0.68, partly because of the empty-passage pairs; see the note below).

Note on HAGRID: its sensitivity denominator includes the 7 not-attributable pairs with no passage, which count as abstentions and so as misses in sensitivity (test plan section 5). On the 59 not-attributable HAGRID pairs that had a passage, 45 were caught.

## What these results do and do not show

- Both sets give the same picture as WiCE: high sensitivity, a false-alarm rate near one half, no useful abstentions. D3's proposed floor (false alarms at most 0.20) is not met on either set; D3 is unanswered, so `passes` stays `no` and nothing is applied.
- Neither set has the owner's planted overstatements. SciFact's CONTRADICT class (wrong direction) is the nearest and was caught 65/71; AttributionBench has no reason labels.
- SciFact uses the whole 340-pair dev set; AttributionBench is one fixed-seed sample of 400 from 3296, so a different seed would move its counts within the stated intervals. One run each; no repeat for variance.
- Labels were not audited. AttributionBench's attributable label is for the response's claim against the listed references, and its references are sometimes long or partial; the judge reads them only 1 or 2 sentences at a time and cuts each window at 256 tokens.
- Wall time was 1.2 to 1.3 s per pair here, against 6.9 s in the calibration run, which shared the CPU with another job.

## Files

- Per-item output (id, group, gold label, gold reason, verdict, score, abstention cause, seconds; no claim or passage text): `docs/results/bench-raw/judge-scifact/items.csv` (sha256 `8deb4a8c0103df4be07f7c23f87a00bf66a88997ea1b928f7117a3c9554aa92d`) and `docs/results/bench-raw/judge-attributionbench/items.csv` (sha256 `73932e7b63b17aa672e66c3f1c4afef3f601c0bd2ce20e48ab0d18e00b810bc5`).
- Driver and loaders (outside `src/`): `scratchpad/bench-scripts/inc8_transfer.py` (sha256 `bdc92d3696295541d50394a947f9a8e5b7f9081d1efef678cc85b9c4f6032aab`), scorer `scratchpad/bench-scripts/inc8_score.py` (sha256 `01c7bf783983be851ae03cd0c4a1fc8a93addeae9b5b45cad1b595e0854fd0e4`), run order `scratchpad/bench-scripts/run_inc8.sh`.
- Reproduce: `uv sync --group judge`; fetch the model with `claims.public_sets.fetch_model`; fetch the AttributionBench files at the revision above; run `inc8_transfer.py scifact|attrib MODEL_DIR DATA_DIR OUT_CSV DATAROOT`, then `inc8_score.py OUT_CSV`.
