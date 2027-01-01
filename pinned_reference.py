# Copyright (c) 2026 Jose Luis del Valle <joseluisdelvalle@gmail.com>
# Released under the MIT License (see LICENSE).
"""Step 3b of the Distance-vs-Accuracy experiment: the pinned reference photograph.

Protocol v4, sections 6 and 7 ("Axis ceiling"). One real photograph, chosen by the experiment's seed and not
by hand, serves as a fixed reference: its distance to each of the originals is recorded, per hash, as one
descriptive line on the distance axis. It is not part of the data set: it has no copies, no cell and no half,
and it enters no error rate.

The photograph is the image that the step-1 selection rules keep right after the last original. It comes
from a separate run of P1S1 with one image more than the full run (-n 2001 for 2,000 originals) in a new
folder. Because P1S1 examines the images in one seeded order, the first N images of that run must be exactly
the N originals of the full run; this script checks it and stops otherwise. The full run is never re-run:
adding an original would change the step-2 partition.

Reads:
    --selection  the P1S1 run with N + 1 images: run_metadata.json, images_manifest.csv, images/<file>.jpg
    --step2      the full run's P1S2 folder; ONLY manifest_originals.csv is read (the JPEG SHA-256 of each
                 original). Its SHA-256 must equal the one P1S3 recorded.
    --step3      the full run's P1S3 folder: run_metadata.json and hashes.csv (SHA-256 checked against the
                 record). The originals' hashes are taken from it; nothing is re-hashed except the pinned photo.

Writes to OUT (a new folder; the run refuses to write into a folder that already holds results):
    reference.jpg           the pinned photograph's JPEG bytes, untouched
    reference.png           decoded once to 8-bit RGB, stored losslessly (PNG, compression level 6), like
                            every original in step 2; the hashes are computed from this file
    pinned_reference.csv    one row: the photograph's COCO record, SHA-256 of both files, its four hashes
    pinned_distances.csv    one row per (original, hash): half, distance in bits to the pinned photograph
    run_metadata.json       settings, versions, SHA-256 of the inputs, of this script and of each output,
                            checks passed, counts

    python3 pinned_reference.py --selection ~/DVA_pinned_selection --step2 ~/DVA_copies \\
        --step3 ~/DVA_hashes --out ~/DVA_pinned
"""
import argparse
import csv
import hashlib
import io
import json
import os
import platform
import sys
import time
from importlib import metadata
from pathlib import Path

import imagehash
import numpy as np
from PIL import Image

SCRIPT_VERSION = "1.0.0"

# ---------------------------------------------------------------- the step-3 hash calls (protocol section 6)
HASH_SIZE = 8
PHASH_HIGHFREQ_FACTOR = 4
WHASH_IMAGE_SCALE = 128
WHASH_MODE = "haar"
WHASH_REMOVE_MAX_HAAR_LL = True
HASHES = ("ahash", "dhash", "phash", "whash")
N_BITS = HASH_SIZE * HASH_SIZE
HASH_CALLS = {
    "ahash": f"average_hash(img, hash_size={HASH_SIZE})",
    "dhash": f"dhash(img, hash_size={HASH_SIZE})",
    "phash": f"phash(img, hash_size={HASH_SIZE}, highfreq_factor={PHASH_HIGHFREQ_FACTOR})",
    "whash": f"whash(img, hash_size={HASH_SIZE}, image_scale={WHASH_IMAGE_SCALE}, mode=\"{WHASH_MODE}\", "
             f"remove_max_haar_ll={WHASH_REMOVE_MAX_HAAR_LL})",
}

# Protocol section 5: the selection rules the P1S1 run must have used
SELECTION_RULES = {"split": "trainval", "min_short_side": 400, "area_min": 0.01, "area_max": 0.20}
PNG_COMPRESS_LEVEL = 6

# Versions pinned by the protocol (section 8); they must also equal those P1S3 recorded for its run.
# SciPy (required by ImageHash's pHash) is detected at run time and recorded, never hard-pinned: the
# section-6 hash calls are identical in every environment, and P1S3 itself leaves SciPy unpinned.
PINNED = {"ImageHash": "4.3.2", "PyWavelets": "1.8.0", "numpy": "2.5.3", "pillow": "12.3.0"}
RECORDED = tuple(PINNED) + ("scipy",)

REF_FIELDS = ["image_id", "split", "file_name", "width", "height", "license_id", "coco_url", "selection_order",
              "jpg_sha256", "pixels_sha1", "png_sha256"] + list(HASHES)
DIST_FIELDS = ["image_id", "half", "hash", "distance_bits"]
OUTPUTS = ("reference.jpg", "reference.png", "pinned_reference.csv", "pinned_distances.csv")


class IntegrityError(RuntimeError):
    """An input file or record does not match what the step that wrote it recorded."""


# ---------------------------------------------------------------- helpers
def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha256_file(path, chunk=1 << 20):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(chunk), b""):
            h.update(block)
    return h.hexdigest()


def hash_image(img):
    """The four section-6 hashes of one decoded 8-bit RGB image, as 16-digit hex strings (as in P1S3)."""
    return {
        "ahash": str(imagehash.average_hash(img, hash_size=HASH_SIZE)),
        "dhash": str(imagehash.dhash(img, hash_size=HASH_SIZE)),
        "phash": str(imagehash.phash(img, hash_size=HASH_SIZE, highfreq_factor=PHASH_HIGHFREQ_FACTOR)),
        "whash": str(imagehash.whash(img, hash_size=HASH_SIZE, image_scale=WHASH_IMAGE_SCALE, mode=WHASH_MODE,
                                     remove_max_haar_ll=WHASH_REMOVE_MAX_HAAR_LL)),
    }


def distance_bits(hex_a, hex_b):
    """Hamming distance in bits (0-64) between two hashes stored as hex."""
    return (int(hex_a, 16) ^ int(hex_b, 16)).bit_count()


def png_bytes(arr):
    """The step-2 rule for a lossless reference: PNG, compression level 6."""
    buf = io.BytesIO()
    Image.fromarray(arr).save(buf, format="PNG", compress_level=PNG_COMPRESS_LEVEL)
    return buf.getvalue()


def package_versions():
    out = {}
    for name in RECORDED:
        try:
            out[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            out[name] = None
    return out


def check_versions(found, pinned=PINNED):
    return [(k, v, found.get(k)) for k, v in pinned.items() if found.get(k) != v]


def environment():
    return dict(python=sys.version, implementation=platform.python_implementation(),
                platform=platform.platform(), machine=platform.machine(), packages=package_versions())


def read_csv(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path, fields, rows):
    tmp = path.with_suffix(path.suffix + ".part")
    with open(tmp, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    os.replace(tmp, path)


def write_bytes(path, data):
    tmp = path.with_suffix(path.suffix + ".part")
    tmp.write_bytes(data)
    os.replace(tmp, path)


# ---------------------------------------------------------------- reading and checking the inputs
def load_step3(step3_dir):
    """P1S3's record and its hashes of the originals. Returns (meta, {image_id: (half, {hash: hex})}, sha)."""
    for name in ("run_metadata.json", "hashes.csv"):
        if not (step3_dir / name).is_file():
            raise IntegrityError(f"{step3_dir / name} is missing: --step3 must be the output folder of P1S3.")
    meta = json.loads((step3_dir / "run_metadata.json").read_text())
    sha = sha256_file(step3_dir / "hashes.csv")
    if (meta.get("outputs_sha256") or {}).get("hashes.csv") != sha:
        raise IntegrityError("hashes.csv: SHA-256 differs from the one P1S3 recorded in run_metadata.json.")
    sanity = meta.get("sanity") or {}
    for key in ("reference_reread_distance_zero", "hash_twice_identical"):
        if not (sanity.get(key) or {}).get("passed"):
            raise IntegrityError(f"P1S3's sanity check '{key}' is not recorded as passed.")
    calls = ((meta.get("hash_parameters") or {}).get("calls")) or {}
    if calls != HASH_CALLS:
        raise IntegrityError("P1S3 recorded hash calls other than this script's: the hashes would not be comparable.")
    if "seed" not in (meta.get("settings") or {}):
        raise IntegrityError("P1S3's run_metadata.json records no master seed.")
    originals = {}
    for r in read_csv(step3_dir / "hashes.csv"):
        if r["item"] != "original":
            continue
        if r["image_id"] in originals:
            raise IntegrityError(f"hashes.csv lists original {r['image_id']} twice.")
        originals[r["image_id"]] = (r["half"], {h: r[h] for h in HASHES})
    if not originals:
        raise IntegrityError("hashes.csv lists no originals.")
    return meta, originals, sha


def load_step2_originals(step2_dir, step3_meta):
    """{image_id: jpg_sha256} of the full run's originals, from a manifest P1S3 vouched for."""
    path = step2_dir / "manifest_originals.csv"
    if not path.is_file():
        raise IntegrityError(f"{path} is missing: --step2 must be the full run's P1S2 folder.")
    sha = sha256_file(path)
    if ((step3_meta.get("inputs") or {}).get("manifest_originals_sha256")) != sha:
        raise IntegrityError("manifest_originals.csv: SHA-256 differs from the one P1S3 recorded as its input.")
    out = {}
    for r in read_csv(path):
        if r["image_id"] in out:
            raise IntegrityError(f"manifest_originals.csv lists original {r['image_id']} twice.")
        out[r["image_id"]] = dict(jpg_sha256=r["jpg_sha256"], png_sha256=r["png_sha256"], half=r["half"])
    return out, sha


def load_selection(sel_dir, n_originals, seed):
    """The P1S1 run with N + 1 images. Returns (meta, manifest rows sorted by order, sha of the manifest)."""
    for name in ("run_metadata.json", "images_manifest.csv"):
        if not (sel_dir / name).is_file():
            raise IntegrityError(f"{sel_dir / name} is missing: --selection must be the output folder of a P1S1 run.")
    meta = json.loads((sel_dir / "run_metadata.json").read_text())
    sha = sha256_file(sel_dir / "images_manifest.csv")
    if (meta.get("outputs_sha256") or {}).get("images_manifest.csv") != sha:
        raise IntegrityError("images_manifest.csv: SHA-256 differs from the one P1S1 recorded in run_metadata.json.")
    s, res = meta.get("settings") or {}, meta.get("result") or {}
    if res.get("cancelled") or res.get("saved") != n_originals + 1:
        raise IntegrityError(f"the selection run must have saved exactly {n_originals + 1} images "
                             f"(one more than the {n_originals} originals); it saved {res.get('saved')}"
                             + (" and was cancelled" if res.get("cancelled") else "") + ".")
    if int(s.get("seed", -1)) != int(seed):
        raise IntegrityError(f"the selection run used seed {s.get('seed')}, the full run {seed}.")
    for key, value in SELECTION_RULES.items():
        if s.get(key) != value:
            raise IntegrityError(f"the selection run used {key} = {s.get(key)!r}; the protocol says {value!r}.")
    rows = sorted(read_csv(sel_dir / "images_manifest.csv"), key=lambda r: int(r["order"]))
    if [int(r["order"]) for r in rows] != list(range(n_originals + 1)):
        raise IntegrityError("images_manifest.csv: the order column is not 0, 1, ..., N.")
    return meta, rows, sha


def check_prefix(rows, step2_originals):
    """The first N images of the selection run must be exactly the full run's N originals, byte for byte."""
    first = {r["id"]: r["bytes_sha256"] for r in rows[:-1]}
    if set(first) != set(step2_originals):
        missing = sorted(set(step2_originals) - set(first))[:1] or sorted(set(first) - set(step2_originals))[:1]
        raise IntegrityError(f"the first {len(rows) - 1} images of the selection run are not the full run's "
                             f"originals (e.g. image {missing[0]}). Was an image download failing in one of the runs?")
    for iid, digest in first.items():
        if digest != step2_originals[iid]["jpg_sha256"]:
            raise IntegrityError(f"image {iid}: its JPEG differs from the full run's (SHA-256).")
    pinned = rows[-1]
    if pinned["id"] in step2_originals:
        raise IntegrityError(f"image {pinned['id']} is already an original.")
    return pinned


# ---------------------------------------------------------------- main
def main(argv=None):
    ap = argparse.ArgumentParser(description="Step 3b: the pinned reference photograph and its distance to every "
                                             "original (protocol v4, sections 6-7).")
    ap.add_argument("--selection", required=True, help="P1S1 output folder of the run with N + 1 images")
    ap.add_argument("--step2", required=True, help="the full run's P1S2 output folder (only manifest_originals.csv "
                                                   "is read)")
    ap.add_argument("--step3", required=True, help="the full run's P1S3 output folder (hashes.csv, run_metadata.json)")
    ap.add_argument("--out", dest="out_dir", required=True, help="new output folder")
    ap.add_argument("--allow-unpinned", action="store_true",
                    help="run even if package versions differ from the pins or from those P1S3 recorded "
                         "(tests only; recorded in run_metadata.json)")
    a = ap.parse_args(argv)
    t0 = time.time()
    sel_dir, step2_dir, step3_dir, out = (Path(p).expanduser().resolve()
                                          for p in (a.selection, a.step2, a.step3, a.out_dir))

    env = environment()
    diffs = check_versions(env["packages"])
    if diffs and not a.allow_unpinned:
        raise SystemExit("Error: package versions differ from the protocol pins: "
                         + "; ".join(f"{k} {f} (pinned {v})" for k, v, f in diffs)
                         + ". Use the reference environment, or --allow-unpinned for a test run.")
    print("Versions: " + ", ".join(f"{k} {v}" for k, v in env["packages"].items())
          + f"; Python {platform.python_version()} on {platform.machine()}")
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"Error: {out} is not empty. Use a new output folder.")
    for src in (sel_dir, step2_dir, step3_dir):
        if out == src or src in out.parents:
            raise SystemExit("Error: OUT must not be inside an input folder.")

    try:
        step3, originals, step3_hashes_sha = load_step3(step3_dir)
        recorded = ((step3.get("environment") or {}).get("packages")) or {}
        step3_diffs = [(k, recorded.get(k), env["packages"].get(k)) for k in PINNED
                       if recorded.get(k) != env["packages"].get(k)]
        if step3_diffs and not a.allow_unpinned:
            raise IntegrityError("package versions differ from those P1S3 recorded: "
                                 + "; ".join(f"{k} {f} (P1S3 used {v})" for k, v, f in step3_diffs) + ".")
        step2_originals, manifest_sha = load_step2_originals(step2_dir, step3)
        if set(step2_originals) != set(originals):
            raise IntegrityError("hashes.csv and manifest_originals.csv do not list the same originals.")
        for iid, (half, _) in originals.items():
            if half != step2_originals[iid]["half"]:
                raise IntegrityError(f"original {iid}: its half differs between P1S2 and P1S3.")
        seed = step3["settings"]["seed"]
        sel_meta, rows, sel_manifest_sha = load_selection(sel_dir, len(originals), seed)
        pinned = check_prefix(rows, step2_originals)

        jpg_path = sel_dir / "images" / pinned["file_name"]
        if not jpg_path.is_file():
            raise IntegrityError(f"{jpg_path} is missing.")
        jpg = jpg_path.read_bytes()
        if sha256_bytes(jpg) != pinned["bytes_sha256"]:
            raise IntegrityError(f"{pinned['file_name']}: SHA-256 differs from the selection run's manifest.")
        pil = Image.open(io.BytesIO(jpg))
        if pil.getexif().get(274, 1) != 1:
            raise IntegrityError(f"{pinned['file_name']}: EXIF orientation is not 1.")
        arr = np.asarray(pil.convert("RGB"))
        if hashlib.sha1(arr.tobytes()).hexdigest() != pinned["pixels_sha1"]:
            raise IntegrityError(f"{pinned['file_name']}: decoded pixels differ from the selection run's manifest.")
        png = png_bytes(arr)
        png_sha = sha256_bytes(png)
        if png_sha in {o["png_sha256"] for o in step2_originals.values()}:
            raise IntegrityError("the pinned photograph's PNG is identical to an original's.")
    except IntegrityError as e:
        raise SystemExit(f"Error: {e} Nothing was written.")

    # Hash the stored PNG exactly as P1S3 hashes an original: decode the file bytes once to 8-bit RGB
    img = Image.open(io.BytesIO(png)).convert("RGB")
    ref, again = hash_image(img), hash_image(img)
    if ref != again:
        raise SystemExit("Error: hashing the pinned photograph twice gave different hashes. Nothing was written.")
    if not np.array_equal(np.asarray(img), arr):
        raise SystemExit("Error: the PNG does not decode to the pixels it was written from. Nothing was written.")

    ids = sorted(originals, key=lambda s: (len(s), s))
    dist_rows = [dict(image_id=i, half=originals[i][0], hash=h, distance_bits=distance_bits(originals[i][1][h], ref[h]))
                 for i in ids for h in HASHES]
    ref_row = dict(image_id=pinned["id"], split=pinned["split"], file_name=pinned["file_name"], width=pinned["width"],
                   height=pinned["height"], license_id=pinned["license_id"], coco_url=pinned["coco_url"],
                   selection_order=pinned["order"], jpg_sha256=pinned["bytes_sha256"],
                   pixels_sha1=pinned["pixels_sha1"], png_sha256=png_sha, **ref)

    out.mkdir(parents=True, exist_ok=True)
    write_bytes(out / "reference.jpg", jpg)
    write_bytes(out / "reference.png", png)
    write_csv(out / "pinned_reference.csv", REF_FIELDS, [ref_row])
    write_csv(out / "pinned_distances.csv", DIST_FIELDS, dist_rows)
    if sha256_file(out / "reference.png") != png_sha:
        raise SystemExit("Error: reference.png on disk differs from the bytes written.")

    means = {h: float(np.mean([r["distance_bits"] for r in dist_rows if r["hash"] == h])) for h in HASHES}
    meta = dict(
        settings=dict(script_version=SCRIPT_VERSION, selection_dir=str(sel_dir), step2_dir=str(step2_dir),
                      step3_dir=str(step3_dir), out_dir=str(out), seed=seed, allow_unpinned=a.allow_unpinned),
        created=time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        script_sha256=sha256_file(Path(__file__)),
        environment=env, unpinned_packages=[dict(package=k, pinned=v, found=f) for k, v, f in diffs],
        versions_differing_from_step3=[dict(package=k, step3=v, found=f) for k, v, f in step3_diffs],
        inputs=dict(
            selection=dict(run_metadata_sha256=sha256_file(sel_dir / "run_metadata.json"),
                           images_manifest_sha256=sel_manifest_sha, images_saved=len(rows),
                           p1s1_version=sel_meta.get("version"), p1s1_scripts_sha256=sel_meta.get("scripts_sha256"),
                           settings=sel_meta.get("settings")),
            step2_manifest_originals_sha256=manifest_sha,
            step3=dict(run_metadata_sha256=sha256_file(step3_dir / "run_metadata.json"),
                       hashes_sha256=step3_hashes_sha, script_version=(step3.get("settings") or {}).get("script_version"),
                       script_sha256=step3.get("script_sha256"))),
        rule=dict(choice="the image P1S1 keeps right after the last original, in the same seeded order "
                         "(selection order N for N originals)",
                  role="descriptive reference line on the distance axis; no copies, no cell, no half, "
                       "no part in any error rate",
                  decoding="JPEG decoded once with Pillow to 8-bit RGB, stored as PNG (compression level 6), "
                           "hashed from the PNG bytes as P1S3 hashes an original",
                  hash_calls=HASH_CALLS, distance="Hamming distance in bits, 0-64, to each original's hash "
                                                  "as recorded by P1S3"),
        checks=dict(selection_prefix_matches_full_run=True, originals=len(ids),
                    pinned_jpeg_sha256_matches=True, pinned_pixels_sha1_matches=True, exif_orientation_1=True,
                    png_decodes_to_same_pixels=True, hash_twice_identical=True,
                    pinned_not_an_original=True),
        pinned=dict(image_id=pinned["id"], file_name=pinned["file_name"], split=pinned["split"],
                    license_id=pinned["license_id"], hashes=ref, mean_distance_bits=means),
        counts=dict(distance_rows=len(dist_rows)),
        outputs_sha256={n: sha256_file(out / n) for n in OUTPUTS},
        seconds=round(time.time() - t0, 1))
    tmp = out / "run_metadata.json.part"
    tmp.write_text(json.dumps(meta, indent=2))
    os.replace(tmp, out / "run_metadata.json")
    print(f"Pinned photograph: COCO image {pinned['id']} ({pinned['file_name']}, {pinned['split']}2017), "
          f"selection order {pinned['order']}.")
    print("Mean distance to the originals: " + ", ".join(f"{h} {means[h]:.2f}" for h in HASHES) + " bits.")
    print(f"Done: {len(dist_rows)} distances; {meta['seconds']} s.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
