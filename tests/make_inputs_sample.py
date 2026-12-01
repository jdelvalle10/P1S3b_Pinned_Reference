# Copyright (c) 2026 Jose Luis del Valle <joseluisdelvalle@gmail.com>
# Released under the MIT License (see LICENSE).
"""Build SYNTHETIC input folders in the exact layouts of P1S1 (a run with N + 1 images), P1S2 (only
manifest_originals.csv) and P1S3 (hashes.csv and run_metadata.json), for the offline tests.

The images are random smooth pictures made with NumPy, saved as JPEG: no network and no COCO data.
"""
import csv
import hashlib
import io
import json
from importlib import metadata
from pathlib import Path

import imagehash
import numpy as np
from PIL import Image

HASHES = ("ahash", "dhash", "phash", "whash")
CALLS = {
    "ahash": "average_hash(img, hash_size=8)",
    "dhash": "dhash(img, hash_size=8)",
    "phash": "phash(img, hash_size=8, highfreq_factor=4)",
    "whash": "whash(img, hash_size=8, image_scale=128, mode=\"haar\", remove_max_haar_ll=True)",
}
MANIFEST_FIELDS = ["order", "id", "split", "file_name", "width", "height", "license_id", "coco_url",
                   "bytes_sha256", "pixels_sha1", "objects_in_range"]


def sha(b):
    return hashlib.sha256(b).hexdigest()


def hashes_of(png):
    """The four hashes of a PNG file's bytes, called directly on ImageHash (independent of the script)."""
    img = Image.open(io.BytesIO(png)).convert("RGB")
    return {"ahash": str(imagehash.average_hash(img, hash_size=8)), "dhash": str(imagehash.dhash(img, hash_size=8)),
            "phash": str(imagehash.phash(img, hash_size=8, highfreq_factor=4)),
            "whash": str(imagehash.whash(img, hash_size=8, image_scale=128, mode="haar", remove_max_haar_ll=True))}


def picture(rng, h=120, w=160):
    """A smooth random RGB picture: a few blurred blobs, so the hashes are not trivial."""
    yy, xx = np.mgrid[0:h, 0:w]
    out = np.zeros((h, w, 3))
    for _ in range(5):
        cy, cx, s = rng.uniform(0, h), rng.uniform(0, w), rng.uniform(10, 50)
        out += rng.uniform(-1, 1, 3) * np.exp(-((yy - cy) ** 2 + (xx - cx) ** 2) / (2 * s * s))[:, :, None]
    out = (out - out.min()) / (out.max() - out.min() + 1e-9)
    return (out * 255).astype(np.uint8)


def jpeg(arr):
    buf = io.BytesIO()
    Image.fromarray(arr).save(buf, format="JPEG", quality=90)
    return buf.getvalue()


def png(arr):
    buf = io.BytesIO()
    Image.fromarray(arr).save(buf, format="PNG", compress_level=6)
    return buf.getvalue()


def versions():
    out = {}
    for name in ("ImageHash", "PyWavelets", "numpy", "pillow", "scipy"):
        try:
            out[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            out[name] = None
    return out


def write_csv(path, fields, rows):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def make_inputs(root, n=6, seed=3, saved=None, selection_seed=20261029, split="trainval"):
    """Write root/selection (P1S1, n + 1 images), root/step2 and root/step3. Returns the three paths."""
    root = Path(root)
    sel, s2, s3 = root / "selection", root / "step2", root / "step3"
    for p in (sel / "images", s2, s3):
        p.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed)
    ids = [str(500000 + 7 * k) for k in range(n + 1)]                 # the last one is the pinned photograph
    manifest, origs, hash_rows = [], [], []
    for k, iid in enumerate(ids):
        data = jpeg(picture(rng))
        arr = np.asarray(Image.open(io.BytesIO(data)).convert("RGB"))
        name = f"{int(iid):012d}.jpg"
        (sel / "images" / name).write_bytes(data)
        manifest.append(dict(order=k, id=iid, split="train" if k % 3 else "val", file_name=name, width=arr.shape[1],
                             height=arr.shape[0], license_id=k % 7, coco_url=f"http://example.invalid/{name}",
                             bytes_sha256=sha(data), pixels_sha1=hashlib.sha1(arr.tobytes()).hexdigest(),
                             objects_in_range=1))
        if k < n:
            p = png(arr)
            half = "calibration" if k % 2 == 0 else "test"
            origs.append(dict(image_id=iid, order=k, half=half, file_name=name, width=arr.shape[1], height=arr.shape[0],
                              license_id=k % 7, coco_url="", jpg_sha256=sha(data), png_sha256=sha(p), n_objects=1,
                              n_eligible_objects=1))
            hash_rows.append(dict(image_id=iid, half=half, item="original", file=f"originals/{iid}.png",
                                  sha256=sha(p), **hashes_of(p)))
            hash_rows.append(dict(image_id=iid, half=half, item="jpeg_q90", file=f"copies/{iid}/jpeg_q90.png",
                                  sha256="0" * 64, **{h: "f" * 16 for h in HASHES}))   # a copy row: must be ignored
    write_csv(sel / "images_manifest.csv", MANIFEST_FIELDS, manifest)
    (sel / "selection_log.csv").write_text("id\n")
    sel_meta = {"tool": "P1S1 dataset generator", "version": "synthetic",
                "settings": {"out_dir": str(sel), "n_images": n + 1, "min_short_side": 400, "split": split,
                             "seed": selection_seed, "area_min": 0.01, "area_max": 0.2},
                "result": {"saved": n + 1 if saved is None else saved, "requested": n + 1, "examined": n + 3,
                           "cancelled": False, "rejected": {}},
                "outputs_sha256": {"images_manifest.csv": sha((sel / "images_manifest.csv").read_bytes())},
                "scripts_sha256": {}}
    (sel / "run_metadata.json").write_text(json.dumps(sel_meta, indent=2))
    write_csv(s2 / "manifest_originals.csv", list(origs[0]), origs)
    write_csv(s3 / "hashes.csv", ["image_id", "half", "item", "file", "sha256"] + list(HASHES), hash_rows)
    s3_meta = dict(settings=dict(script_version="synthetic", seed=20261029),
                   script_sha256="synthetic",
                   environment=dict(packages=versions()), unpinned_packages=[],
                   inputs=dict(manifest_originals_sha256=sha((s2 / "manifest_originals.csv").read_bytes())),
                   hash_parameters=dict(calls=CALLS),
                   sanity=dict(reference_reread_distance_zero=dict(passed=True), hash_twice_identical=dict(passed=True)),
                   outputs_sha256={"hashes.csv": sha((s3 / "hashes.csv").read_bytes())},
                   note="SYNTHETIC sample for tests; not experimental data")
    (s3 / "run_metadata.json").write_text(json.dumps(s3_meta, indent=2))
    return sel, s2, s3
