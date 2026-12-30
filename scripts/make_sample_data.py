"""Generate the demo shop sheets: python scripts/make_sample_data.py [--data-dir data] [--overwrite]"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.sample_data import write_all  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default="data")
    ap.add_argument("--overwrite", action="store_true", help="replace existing sheets")
    args = ap.parse_args()
    written = write_all(args.data_dir, overwrite=args.overwrite)
    print("\n".join(f"wrote {p}" for p in written) or "all sheets already exist (use --overwrite)")


if __name__ == "__main__":
    main()
