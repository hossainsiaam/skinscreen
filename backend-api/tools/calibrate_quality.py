"""
Calibrate the image quality thresholds on YOUR dataset (good for 400C section 3.3).

The default thresholds in app/config.py are reasonable guesses. Real skin
close-ups are smooth, so a blur limit that is too strict will reject good
photos. This script measures every image in your dataset and suggests
thresholds that let almost all of your training photos through.

    python tools/calibrate_quality.py --data /path/to/Skin_Dataset_amader

It prints percentiles and suggested .env lines, and writes quality_metrics.csv.
"""

import argparse
import csv
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from app.quality import measure  # noqa: E402

VALID = (".jpg", ".jpeg", ".png", ".bmp", ".webp")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--keep", type=float, default=99.0, help="percent of dataset images that must pass")
    ap.add_argument("--out", default="quality_metrics.csv")
    args = ap.parse_args()

    rows = []
    for root, _, files in os.walk(args.data):
        for f in files:
            if f.lower().endswith(VALID):
                p = os.path.join(root, f)
                try:
                    img = Image.open(p).convert("RGB")
                except Exception:  # noqa: BLE001
                    continue
                rows.append({"file": p, **measure(img)})
    if not rows:
        sys.exit("No images found")

    with open(args.out, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    def pct(key, q):
        return float(np.percentile([r[key] for r in rows], q))

    low = 100 - args.keep
    print(f"{len(rows)} images measured\n")
    for key in ("blur_score", "brightness", "overexposed_ratio", "skin_ratio"):
        print(f"{key:18s} p1={pct(key, 1):8.2f}  p5={pct(key, 5):8.2f}  median={pct(key, 50):8.2f}  p99={pct(key, 99):8.2f}")

    print("\nSuggested .env lines (errors block, warnings only warn):")
    print(f"Q_BLUR_ERROR={pct('blur_score', low) * 0.5:.1f}")
    print(f"Q_BLUR_WARNING={pct('blur_score', low):.1f}")
    print(f"Q_DARK_ERROR={min(40.0, pct('brightness', low) * 0.7):.1f}")
    print(f"Q_DARK_WARNING={pct('brightness', low):.1f}")
    print(f"Q_BRIGHT_ERROR={max(235.0, pct('brightness', args.keep)):.1f}")
    print(f"Q_GLARE_WARNING={max(0.25, pct('overexposed_ratio', args.keep)):.3f}")
    print(f"Q_SKIN_WARNING={pct('skin_ratio', low):.3f}")
    print(f"\nPer-image values saved to {os.path.abspath(args.out)}")


if __name__ == "__main__":
    main()
