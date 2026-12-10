# P1S3b Pinned Reference (step 3b)

One real photograph, chosen by the experiment's seed and not by hand, serves as a fixed reference on the
distance axis of the Distance-vs-Accuracy experiment (protocol v4, sections 6 and 7). This script records
its distance to each of the 2,000 originals, per hash. The result is **descriptive only**. The photograph
has no copies, no cell and no half, and it enters no error rate.

**Which photograph.** The one that the step-1 selection rules keep right after the last original. It comes
from a separate run of `P1S1_COCO_Dataset_Retriever` with one image more than the full run (`-n 2001`), in
a new folder.

**How the choice is checked.** P1S1 examines the images in one seeded order. So the first 2,000 images of
that run must be exactly the full run's 2,000 originals, byte for byte. The script checks this and stops
otherwise; a failing download in either run would show up here.

**The full run stays as it is.** It is never re-run, because adding an original would change the step-2
partition.

## Where this script sits in the experiment

The 21 steps of the experiment protocol (version 4.5, 10 December 2026; design approved 29 October 2026). Each script reads only the output of the scripts before it.

```mermaid
flowchart TB
  subgraph A["A. Fix the protocol before any data exists"]
    direction LR
    S1["1. Criteria table from the literature<br/><i>document</i>"]
    S2["2. Pre-register the protocol<br/><i>document</i>"]
    S1 --> S2
  end
  subgraph B["B. Build the dataset"]
    direction LR
    S3["3. Select 2,000 originals<br/>from COCO train + val<br/><b>P1S1</b>"]
    S4["4. Partition 1,000 / 1,000<br/><i>keeps splice donors and<br/>reference pairs within a group</i><br/><b>P1S2</b>"]
    S5["5. Catalogues<br/>24 benign + 15 altering cells<br/><b>P1S2</b>"]
    S6["6. Generate and store<br/>every copy<br/><b>P1S2</b>"]
    S7["7. Visual QA<br/>contact sheets<br/><b>P1S2</b><br/><i>sheets made by P1S2;<br/>inspection by the researcher</i>"]
    S3 --> S4 --> S5 --> S6 --> S7
  end
  subgraph C["C. Hash and measure"]
    direction LR
    S8["8. Hash: aHash, dHash,<br/>pHash, wHash<br/><b>P1S3</b>"]
    S9["9. Distances to the original<br/>and unrelated pairs<br/><b>P1S3</b>"]
    S10["10. Sanity checks<br/>and counts per cell<br/><b>P1S3</b>"]
    S9b["9b. Pinned photograph:<br/>distance to every original<br/><b>P1S3b</b>"]
    S8 --> S9 --> S10 --> S9b
  end
  subgraph D["D. Analysis P1: axis ceiling, all 2,000 originals"]
    direction LR
    S11["11a. Axis ceiling: unrelated pairs,<br/>pinned photograph, 32 bits<br/><b>P1S4</b>"]
  end
  subgraph E["E. Analysis P2: error curves and hash comparison, all 2,000 originals"]
    direction LR
    S11b["11b. Describe the<br/>copy distances<br/><b>P1S4</b>"]
    S11c["11c. Benign transformations<br/>per original: hashes, distance<br/>to original and to reference<br/><b>P1S4b</b>"]
    S11d["11d. Content-altering<br/>transformations per original:<br/>same, plus mask share<br/><b>P1S4b</b>"]
    S12["12. Separation P0<br/>Wilcoxon, AUC<br/><b>P1S4</b>"]
    S13["13. Error curves<br/>FPR, FNR, BER<br/>and reference points<br/><b>P1S4</b>"]
    S14["14. Uncertainty<br/>bootstrap, beta-binomial<br/><b>P1S4</b>"]
    S15["15. Cell check<br/><b>P1S4</b>"]
    S16["16. Held-out validation<br/><i>not used for now</i>"]
    S17["17. Error rates against t,<br/>four hashes together;<br/>FNR against FPR;<br/>τ_high with and<br/>without rotations<br/><b>P1S5</b>"]
    S17b["17b. FNR against the<br/>false-alarm budget α<br/><b>P1S5</b>"]
    S19["19. Break down by edit,<br/>area and cell<br/><b>P1S5</b><br/><i>Q4 not yet</i>"]
    S20["20. Compare hashes<br/>(paired)<br/><b>P1S5</b>"]
    S11b --> S11c --> S11d --> S12 --> S13 --> S14 --> S15 --> S16 --> S17 --> S17b --> S19 --> S20
  end
  subgraph F["F. Report"]
    direction LR
    S21["21. Report per hash"]
  end
  A --> B --> C --> D --> E --> F
  classDef this fill:#0b5cad,stroke:#0b5cad,color:#ffffff,stroke-width:3px
  classDef other fill:#cfe3f7,stroke:#0b5cad,color:#0b2a4a
  classDef manual fill:#eeeeee,stroke:#888888,color:#333333
  classDef pending fill:#ffffff,stroke:#999999,color:#555555,stroke-dasharray:4 3
  class S9b this
  class S3,S4,S5,S6,S7,S8,S9,S10,S11,S11b,S11c,S11d,S12,S13,S14,S15,S17,S17b,S19,S20 other
  class S1,S2 manual
  class S16,S21 pending
```

**Dark blue:** this repository (P1S3b), protocol step 9b. **Light blue:** the other finished scripts (P1S1 · P1S1_COCO_Dataset_Retriever, step 3; P1S2 · P1S2_Copy_Generator, steps 4–7; P1S3 · P1S3_Hash_Distances, steps 8–10; P1S4 · P1S4_Analysis_P1_Error_curves, steps 11a, 11b and 12–15; P1S4b · P1S4b_Benign_Transformation_Analysis, steps 11c and 11d; P1S5 · P1S5_Analysis_P2_Hash_Comparison, steps 17, 17b, 19 and 20). Step 18 was dropped in protocol v4.2. **Grey:** protocol documents, not scripts. **Dashed:** scripts not written yet, or steps not used for now.

## What it does

1. **Checks the full run's records.**
   - Step 3's `hashes.csv` must match the SHA-256 recorded in step 3's `run_metadata.json`. Its sanity
     checks must be recorded as passed, and its hash calls must be exactly this script's.
   - Step 2's `manifest_originals.csv` must match the SHA-256 that step 3 recorded as its input.
   - The installed package versions must equal the protocol pins and the versions step 3 recorded.
2. **Checks the selection run.**
   - Its `images_manifest.csv` must match its record.
   - It must have saved exactly N + 1 images (N = the originals), with the protocol's seed, pool
     (`trainval`), minimum short side (400 px) and object window (1–20%).
   - Its first N images must be the full run's originals, with the same JPEG SHA-256.
3. **Stores the photograph** the way step 2 stores an original:
   - its JPEG bytes untouched, checked against the selection manifest (SHA-256, decoded pixels, EXIF
     orientation 1);
   - decoded once to 8-bit RGB and saved as PNG (compression level 6).
4. **Hashes the PNG** with the four step-3 calls, twice (the two must agree). It then measures the Hamming
   distance to each original's hash as recorded by step 3. The originals are not re-hashed.

If any check fails, the run stops and writes nothing.

## Output

| File | Contents |
| --- | --- |
| `reference.jpg` | The pinned photograph's JPEG bytes, untouched |
| `reference.png` | The lossless 8-bit RGB reference the hashes were computed from |
| `pinned_reference.csv` | One row: COCO id, pool, size, licence id, URL, selection order, SHA-256 of both files, SHA-1 of the pixels, the four hashes |
| `pinned_distances.csv` | One row per (original, hash): the original's step-2 label, distance in bits |
| `run_metadata.json` | Settings, versions, SHA-256 of every input record and of this script, the checks passed, the mean distance per hash, SHA-256 of every output |

## Usage

On the reference machine, in the run folder of the full chain:

    # 1. One image more than the full run, in a new folder (downloads ~1 image beyond the 2,000 already known)
    python3 code/P1S1_COCO_Dataset_Retriever/generate_dataset.py -n 2001 --split trainval -o pinned_selection -y
    # 2. This script
    python3 pinned_reference.py --selection pinned_selection --step2 step2_out --step3 step3_out --out pinned_out

The tests use synthetic pictures only (no network):

    python3 -m unittest discover -s tests -v

OUT must be a new or empty folder outside the three inputs. `--allow-unpinned` runs with package versions
other than the pins, or other than step 3's. It is for tests only and is recorded.

## Reproducibility

- **Pinned versions:** ImageHash 4.3.2, PyWavelets 1.8.0, numpy 2.5.3, Pillow 12.3.0, SciPy 1.18.1
  (CPython 3.12). The script also requires the versions step 3 recorded, so the photograph's hashes come
  from the same software as the originals'.
- **Same inputs, same output:** the same inputs give byte-identical outputs. Only the date and the duration
  in `run_metadata.json` change.

## Licence

MIT, © 2026 Jose Luis del Valle.
