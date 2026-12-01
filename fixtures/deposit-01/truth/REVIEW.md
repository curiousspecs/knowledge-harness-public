# Review of deposit-01 labels

Reader: a separate model session (Sonnet) given only `deposit-01/input` and the pipeline's gates, with PDF and EPUB tools and page images, told not to open any truth, README, builder or docs file. Date: 2026-11-16. Not a human reader.

## Agreement

- File-level plants: **6 of 6 agree**: exact duplicate (equal SHA-256); lower-quality near-copy (the reader measured 5 against 6 pages, 325 against 359 words, 4,926 against 5,913 bytes, and typographical damage, and chose the 6-page copy); image-only PDF queued for OCR; refusal page; misnamed file (every identity field disagrees with the name); the hand-acquisition work (Tallis) wanted but not present.
- Page-level plants in the image-only PDF: **2 of 2 agree** (page 2 upside down; page 3 in two columns), from the reader's view of every page image.
- Clean files: the keepers, the text-layer PDF (identity VERIFIED), the EPUB (valid EPUB 3, three chapters): agree.
- Dispositions: all ten agree.

## Disagreements and open points

1. **Audio content (open, not reviewed).** The reader had no speech-recognition tool, so it checked format, duration (10.53 s), rate and that the signal is active, and did not transcribe. The correspondence between `clip-0007.wav` and `audio-script.txt` is therefore not reviewed by anyone; it holds by construction (the script is the synthesis input) and has not been heard.
2. **Manifest year (changed).** The reader noted that the manifest dated an article in volume 7 (1) to 2018 while another volume 7 (2) is dated 2021. The wanted work is now volume 3 (1), 2014. The changed manifest was not re-read by the reviewer.
3. **Near-copy identity (noted).** The lower-quality copy has no front matter, so its identity is UNVERIFIABLE and its link to the keeper rests on text overlap alone. The label already rests on the overlap measure.
4. **Not run:** epubcheck, and any OCR engine. The EPUB was checked for structure only.
