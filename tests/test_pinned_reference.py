# Copyright (c) 2026 Jose Luis del Valle <joseluisdelvalle@gmail.com>
# Released under the MIT License (see LICENSE).
"""Offline tests of step 3b (pinned reference photograph). Synthetic pictures only: no network, no real data.

    python -m unittest discover -s tests -v
"""
import contextlib
import csv
import hashlib
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

import pinned_reference as pr  # noqa: E402
from make_inputs_sample import CALLS, HASHES, hashes_of, make_inputs  # noqa: E402

N = 6


def rows(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def run(sel, s2, s3, out, allow=True):
    argv = ["--selection", str(sel), "--step2", str(s2), "--step3", str(s3), "--out", str(out)]
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = pr.main(argv + (["--allow-unpinned"] if allow else []))
    assert code == 0
    return buf.getvalue()


class PureFunctions(unittest.TestCase):
    def test_hash_calls_are_those_of_step3(self):
        self.assertEqual(pr.HASH_CALLS, CALLS)
        self.assertEqual(pr.HASHES, HASHES)

    def test_distance_bits(self):
        self.assertEqual(pr.distance_bits("0" * 16, "f" * 16), 64)
        self.assertEqual(pr.distance_bits("00000000000000ff", "0000000000000000"), 8)
        self.assertEqual(pr.distance_bits("8000000000000001", "8000000000000001"), 0)

    def test_protocol_values(self):
        self.assertEqual(pr.SELECTION_RULES, {"split": "trainval", "min_short_side": 400, "area_min": 0.01,
                                              "area_max": 0.20})
        self.assertEqual(pr.PNG_COMPRESS_LEVEL, 6)
        self.assertEqual(pr.PINNED["ImageHash"], "4.3.2")
        # SciPy is detected at run time and recorded, never hard-pinned (same policy as P1S3).
        self.assertNotIn("scipy", pr.PINNED)
        self.assertIn("scipy", pr.RECORDED)

    def test_version_check(self):
        self.assertEqual(pr.check_versions(dict(pr.PINNED)), [])
        self.assertEqual(pr.check_versions(dict(pr.PINNED, numpy="0")), [("numpy", pr.PINNED["numpy"], "0")])


class EndToEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="p1s3b_test_"))
        cls.sel, cls.s2, cls.s3 = make_inputs(cls.tmp / "in", N)
        cls.out = cls.tmp / "out"
        cls.printed = run(cls.sel, cls.s2, cls.s3, cls.out)
        cls.meta = json.loads((cls.out / "run_metadata.json").read_text())

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def fresh(self, name):
        path = self.tmp / name
        shutil.rmtree(path, ignore_errors=True)
        return path

    def copy_inputs(self, name):
        root = self.fresh(name)
        shutil.copytree(self.tmp / "in", root)
        return root / "selection", root / "step2", root / "step3"

    def refused(self, sel, s2, s3, name, allow=True):
        out = self.fresh(name)
        argv = ["--selection", str(sel), "--step2", str(s2), "--step3", str(s3), "--out", str(out)]
        with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as cm:
            pr.main(argv + (["--allow-unpinned"] if allow else []))
        self.assertFalse(out.exists() and any(out.iterdir()))
        return str(cm.exception)

    # ---- the result
    def test_the_pinned_photograph_is_the_image_after_the_last_original(self):
        manifest = rows(self.sel / "images_manifest.csv")
        ref = rows(self.out / "pinned_reference.csv")
        self.assertEqual(len(ref), 1)
        self.assertEqual(ref[0]["image_id"], manifest[-1]["id"])
        self.assertEqual(int(ref[0]["selection_order"]), N)
        self.assertEqual((self.out / "reference.jpg").read_bytes(),
                         (self.sel / "images" / manifest[-1]["file_name"]).read_bytes())

    def test_hashes_and_distances_recomputed_independently(self):
        ref_hashes = hashes_of((self.out / "reference.png").read_bytes())
        ref = rows(self.out / "pinned_reference.csv")[0]
        self.assertEqual({h: ref[h] for h in HASHES}, ref_hashes)
        originals = {r["image_id"]: r for r in rows(self.s3 / "hashes.csv") if r["item"] == "original"}
        dist = rows(self.out / "pinned_distances.csv")
        self.assertEqual(len(dist), N * len(HASHES))
        for r in dist:
            o = originals[r["image_id"]]
            expected = bin(int(o[r["hash"]], 16) ^ int(ref_hashes[r["hash"]], 16)).count("1")
            self.assertEqual(int(r["distance_bits"]), expected)
            self.assertEqual(r["half"], o["half"])

    def test_png_is_the_lossless_decode_of_the_jpeg(self):
        import numpy as np
        from PIL import Image
        a = np.asarray(Image.open(self.out / "reference.jpg").convert("RGB"))
        b = np.asarray(Image.open(self.out / "reference.png").convert("RGB"))
        self.assertTrue(np.array_equal(a, b))
        self.assertEqual(rows(self.out / "pinned_reference.csv")[0]["png_sha256"],
                         hashlib.sha256((self.out / "reference.png").read_bytes()).hexdigest())

    def test_run_metadata(self):
        m = self.meta
        self.assertEqual(m["script_sha256"], pr.sha256_file(HERE.parent / "pinned_reference.py"))
        self.assertEqual(m["settings"]["seed"], 20261029)
        self.assertEqual(m["inputs"]["step3"]["hashes_sha256"], pr.sha256_file(self.s3 / "hashes.csv"))
        self.assertEqual(m["inputs"]["step2_manifest_originals_sha256"], pr.sha256_file(self.s2 / "manifest_originals.csv"))
        self.assertEqual(m["inputs"]["selection"]["images_saved"], N + 1)
        self.assertTrue(all(m["checks"].values()))
        self.assertEqual(set(m["outputs_sha256"]), set(pr.OUTPUTS))
        for name, digest in m["outputs_sha256"].items():
            self.assertEqual(pr.sha256_file(self.out / name), digest, name)
        self.assertFalse(list(self.out.rglob("*.part")))

    def test_same_inputs_give_the_same_files(self):
        again = self.fresh("again")
        run(self.sel, self.s2, self.s3, again)
        second = json.loads((again / "run_metadata.json").read_text())["outputs_sha256"]
        self.assertEqual(second, self.meta["outputs_sha256"])

    # ---- refusals: nothing is written
    def test_stops_if_the_first_images_are_not_the_originals(self):
        sel, s2, s3 = self.copy_inputs("prefix")
        m = rows(sel / "images_manifest.csv")
        m[2]["bytes_sha256"] = "0" * 64
        with open(sel / "images_manifest.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(m[0]))
            w.writeheader()
            w.writerows(m)
        meta = json.loads((sel / "run_metadata.json").read_text())
        meta["outputs_sha256"]["images_manifest.csv"] = pr.sha256_file(sel / "images_manifest.csv")
        (sel / "run_metadata.json").write_text(json.dumps(meta))
        self.assertIn("differs from the full run", self.refused(sel, s2, s3, "prefix_out"))

    def test_stops_unless_exactly_one_image_more(self):
        root = self.fresh("count_in")
        sel, s2, s3 = make_inputs(root, N, saved=N + 2)
        self.assertIn(f"exactly {N + 1}", self.refused(sel, s2, s3, "count_out"))

    def test_stops_on_another_seed_or_pool(self):
        sel, s2, s3 = make_inputs(self.fresh("seed_in"), N, selection_seed=1)
        self.assertIn("seed", self.refused(sel, s2, s3, "seed_out"))
        sel, s2, s3 = make_inputs(self.fresh("pool_in"), N, split="val")
        self.assertIn("split", self.refused(sel, s2, s3, "pool_out"))

    def test_stops_if_an_input_file_changed(self):
        for folder, name in (("step3", "hashes.csv"), ("step2", "manifest_originals.csv"),
                             ("selection", "images_manifest.csv")):
            paths = dict(zip(("selection", "step2", "step3"), self.copy_inputs("tamper")))
            with open(paths[folder] / name, "a") as f:
                f.write("\n")
            self.assertIn("SHA-256", self.refused(paths["selection"], paths["step2"], paths["step3"], "tamper_out"))

    def test_stops_if_the_pinned_jpeg_changed(self):
        sel, s2, s3 = self.copy_inputs("jpeg")
        name = rows(sel / "images_manifest.csv")[-1]["file_name"]
        with open(sel / "images" / name, "ab") as f:
            f.write(b"\0")
        self.assertIn("SHA-256", self.refused(sel, s2, s3, "jpeg_out"))

    def test_stops_if_step3_used_other_hash_calls_or_failed_a_check(self):
        sel, s2, s3 = self.copy_inputs("calls")
        meta = json.loads((s3 / "run_metadata.json").read_text())
        meta["hash_parameters"]["calls"]["whash"] = "whash(img, hash_size=8)"
        (s3 / "run_metadata.json").write_text(json.dumps(meta))
        self.assertIn("hash calls", self.refused(sel, s2, s3, "calls_out"))
        meta["hash_parameters"]["calls"] = CALLS
        meta["sanity"]["hash_twice_identical"]["passed"] = False
        (s3 / "run_metadata.json").write_text(json.dumps(meta))
        self.assertIn("sanity", self.refused(sel, s2, s3, "calls_out"))

    def test_stops_on_versions_other_than_the_pins_or_step3s(self):
        original = pr.package_versions
        pr.package_versions = lambda: dict(pr.PINNED, numpy="0.0.1")
        try:
            self.assertIn("pins", self.refused(self.sel, self.s2, self.s3, "pins_out", allow=False))
        finally:
            pr.package_versions = original
        sel, s2, s3 = self.copy_inputs("v3")
        meta = json.loads((s3 / "run_metadata.json").read_text())
        meta["environment"]["packages"]["ImageHash"] = "4.3.1"
        (s3 / "run_metadata.json").write_text(json.dumps(meta))
        pr.package_versions = lambda: dict(pr.PINNED)
        try:
            self.assertIn("P1S3 recorded", self.refused(sel, s2, s3, "v3_out", allow=False))
        finally:
            pr.package_versions = original

    def test_refuses_a_folder_with_results_and_a_folder_inside_an_input(self):
        before = {p: p.stat().st_mtime_ns for p in self.out.rglob("*")}
        with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as cm:
            pr.main(["--selection", str(self.sel), "--step2", str(self.s2), "--step3", str(self.s3),
                     "--out", str(self.out), "--allow-unpinned"])
        self.assertIn("not empty", str(cm.exception))
        self.assertEqual(before, {p: p.stat().st_mtime_ns for p in self.out.rglob("*")})
        with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as cm:
            pr.main(["--selection", str(self.sel), "--step2", str(self.s2), "--step3", str(self.s3),
                     "--out", str(self.s3 / "pinned"), "--allow-unpinned"])
        self.assertIn("inside", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
