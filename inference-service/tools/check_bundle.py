"""
Check that the server gives the same answers as the Kaggle notebook.

The export cell (BLOCK 20) saves a few test photos in models/parity_samples/
together with what the NOTEBOOK said about each one (expected.json).
This script runs the SERVER pipeline on the same photos and compares.

    python tools/check_bundle.py --models models

Small differences (below about 0.01) are normal: Kaggle runs on a GPU and the
server on a CPU, and the JPEG step may use a slightly different library build.
A different class or status means something does not match (usually library
versions: compare models/versions.json with `pip list`).
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", default="models")
    ap.add_argument("--tolerance", type=float, default=0.02)
    args = ap.parse_args()

    sample_dir = os.path.join(args.models, "parity_samples")
    exp_path = os.path.join(sample_dir, "expected.json")
    if not os.path.exists(exp_path):
        sys.exit(f"{exp_path} not found. Run BLOCK 20 (export cell) on Kaggle and unzip its bundle into {args.models}.")

    from app.pipeline import SkinPipeline

    pipe = SkinPipeline(args.models)
    pipe.load()
    with open(exp_path, encoding="utf-8") as fh:
        expected = json.load(fh)
    # v7: the bundle carries the notebook's own scoring code. The server has a copy of it.
    for name in ("ood_runtime.py", "gate_runtime.py"):
        theirs = os.path.join(args.models, name)
        ours = os.path.join(os.path.dirname(__file__), "..", "app", name)
        if os.path.exists(theirs) and open(theirs, encoding="utf-8").read() != open(ours, encoding="utf-8").read():
            print(f"WARNING: {name} in the bundle differs from app/{name}. Copy the bundle's file to app/.")
    if pipe.gate.get("use_semantic_gate"):
        print("CLIP photo check:", "ON" if pipe.semantic is not None else "SKIPPED (SEMANTIC_GATE=off)")

    failures, worst = 0, 0.0
    for e in expected:
        with open(os.path.join(sample_dir, e["file"]), "rb") as fh:
            got = pipe.analyze(fh.read(), include_gradcam=False)
        same = got["status"] == e["status"]
        detail = f"status {e['status']} / {got['status']}"
        if same and e["status"] == "OK":
            diff = max(abs(e["probabilities"][c] - got["probabilities"][c]) for c in e["probabilities"])
            worst = max(worst, diff)
            same = e["predicted_class"] == got["predicted_class"] and diff <= args.tolerance
            detail = (f"notebook {e['predicted_class']} {e['confidence']:.3f} | "
                      f"server {got['predicted_class']} {got['confidence']:.3f} | max prob diff {diff:.4f}")
            if "ood_score" in e and "ood_score" in got["gate"]:      # v7 unknown-condition score
                ood_diff = abs(e["ood_score"] - got["gate"]["ood_score"])
                same = same and ood_diff <= 0.05
                detail += f" | unusual score {e['ood_score']:.3f} / {got['gate']['ood_score']:.3f}"
        elif same:
            same = e.get("issues") == got.get("issues")
            detail += f" | issues {e.get('issues')} / {got.get('issues')}"
        if "semantic" in e and "semantic" in got:                    # v7 CLIP photo check
            sem_diff = abs(e["semantic"]["SKIN"] - got["semantic"]["SKIN"])
            same = same and sem_diff <= 0.10
            detail += f" | CLIP skin {e['semantic']['SKIN']:.3f} / {got['semantic']['SKIN']:.3f}"
        failures += not same
        print(("PASS " if same else "FAIL ") + f"{e['file'][:40]:40s} {detail}")

    print(f"\n{len(expected) - failures}/{len(expected)} match | largest probability difference {worst:.4f}")
    if failures:
        sys.exit(1)


if __name__ == "__main__":
    main()
