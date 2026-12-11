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

The 21 steps of the experiment protocol (version 4.9, 11 December 2026; design approved 29 October 2026). Each script reads only the output of the scripts before it.

![Steps of the experiment](docs/step_diagram.png)

**This repository (P1S3b):** protocol step 9b. **Other scripts** (P1S1 · P1S1_COCO_Dataset_Retriever, step 3; P1S2 · P1S2_Copy_Generator, steps 4–7; P1S3 · P1S3_Hash_Distances, steps 8–10; P1S4 · P1S4_Analysis_P1_Error_curves, steps 11a, 11b and 12–15; P1S4b · P1S4b_Benign_Transformation_Analysis, steps 11c and 11d; P1S5 · P1S5_Analysis_P2_Hash_Comparison, steps 17, 17b, 19 and 20). Step 4 (grouping for splice donors) is not drawn; it takes no part in any result. Steps 16 (not used) and 18 (dropped in protocol v4.2) are not drawn. Each box names the step by what it does; the script codes are in this list. **Teal:** built and run. **Dashed grey:** not started yet.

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
