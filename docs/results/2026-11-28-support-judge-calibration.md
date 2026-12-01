# Support judge: calibration run on a public set, 2026-11-28

This is not the owner's field and not the D13 set. It measures the machinery and gives a first, wide-interval reading of one small local model. Every verdict stays `shadow`; no claim's status depends on it. D13's set (at least 40 pairs from the owner's field, a quarter labelled twice) is still required before any verdict may leave shadow.

## Configuration

| | |
| :-- | :-- |
| Judge | `cross-encoder/nli-deberta-v3-base`, 184 million parameters, natural-language-inference cross-encoder |
| Revision | `6c749ce3425cd33b46d187e45b92bbf96ee12ec7` |
| Licence | Apache-2.0 (as the model card states it) |
| File | `onnx/model.onnx`, sha256 `369ebf04fce8206c83b8fd62e9dc860144f10351a7f885ed3076beb17b7c6dda` |
| Run | in-process on the CPU through the gateway (onnxruntime, tokenizers); no hosted model called |
| Reading | the passage cut into windows of 1 and 2 adjacent sentences (at most 700 characters); each scored as premise against the claim; the best entailment score and its window text are returned |
| Verdict | SUPPORTS if the best score is at or above the threshold, else DOES NOT; CANNOT TELL only when the output is unusable |
| Configuration hash | `1e5c926a5625504ab9b4a539eb3c5e42af0c456e468c3737e9665efd863c634e` |
| Calibration id | `cal-01M8G4EJRY1KV7XE0RD3APDGMD` |

## Set

WiCE (Kamoi et al. 2023), `tasksource/wice`, file `test.jsonl`, revision `49055086c199701ee46260f687f4fa4f836fb751`, file sha256 `3202b7bff5979dfbca745f48edd8da5ad166da0886fd15042cc1ab9d2010ee19`. Licence CC BY-SA 4.0 as that repository's card states it; the evidence is text from third parties' web pages, used only to measure and not stored in this repository. The set's pair-level licence was not checked beyond the card.

Label mapping (mine; an approximation): `supported` is SUPPORTS; `partially_supported` is DOES NOT with reason OVERSTATES; `not_supported` is DOES NOT with reason NOT IN PASSAGE. WiCE's "partially supported" means part of the claim is absent from the evidence. That resembles overstatement but is not the owner's planted case (a changed hedge or scope), so the "overstatements" line below is a proxy.

Drawn: 500 pairs of the 958 in the file, each label in its natural proportion, the draw fixed by a seed. Set hash `26bf2c2f67ceafdb5a7884c5abdba98a6086f20740d1f75a6c87bdc38f31aba8`. Composition: 276 SUPPORTS, 224 not-SUPPORTS, of which 86 OVERSTATES.

## Procedure

Split into a development half (250) and a held-out half (250), stratified by label and reason and decided by a hash of the pair id. The threshold was fixed once on the development half (the cut maximising sensitivity minus false-alarm rate): **0.9707**. All rates below are from the held-out half. Abstentions are their own rate, never a catch or a false alarm.

## Held-out results (exact binomial 95% intervals)

| Measure | Counts | Rate | 95% interval |
| :-- | :-- | :-- | :-- |
| Sensitivity (not-SUPPORTS flagged DOES NOT) | 93/112 | 0.83 | 0.75 to 0.89 |
| Sensitivity on OVERSTATES (proxy) | 38/43 | 0.88 | 0.75 to 0.96 |
| Sensitivity on NOT IN PASSAGE | 55/69 | 0.80 | 0.68 to 0.88 |
| False-alarm rate (SUPPORTS flagged DOES NOT) | 65/138 | 0.47 | 0.39 to 0.56 |
| Abstentions | 0/250 | 0.00 | 0.00 to 0.01 |

Reading: the judge catches most unsupported pairs but flags nearly half of the supported ones. Against D3's proposed floor (sensitivity on overstatements at least 0.80 with the interval's lower end at least 0.65, false alarms at most 0.20) the false-alarm rate fails by a wide margin. D3 is unanswered, so no floor is applied and `passes` is `no`. The model's scores sit near 0 or 1, so the threshold has little room: the cut that maximised sensitivity minus false alarms traded many false alarms for sensitivity.

The gateway's quality record for task `support_judge` on this model reads 166/250 (pairs correctly flagged or passed, held-out) against a bar of 0.5. That bar is mine, set only so the judge may run in shadow; it is not an adequacy finding.

## Cost

500 judge calls (250 development, 250 held-out) took 3450 s, about 6.9 s per pair, on this machine (4 CPUs, onnxruntime on the CPU), with a second job sharing the CPU for part of the run. Model load is about 3 s.

## Not established

- Whether any of this transfers to humanities prose, book-length sources or the owner's overstatements.
- Label noise in the set; the set's own labels were not audited.
- Run-to-run variance: one draw, one split.
- Anything about a larger or fine-tuned model; no other model was tried.

Reproduce: `uv sync --group judge`, then `kh claims calibrate --model-dir DIR --data-dir DIR --fetch --n 500`.
