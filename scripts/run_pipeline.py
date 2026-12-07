#!/usr/bin/env python3
"""Run stages 2 to 5 in order: normalise, combine, translate, then build and check the site (SRD.md sections 5 and 6).

Everything under data/generated/ is rebuilt from the source extractions and the
hand-kept files in data/. Run it again whenever a source extraction, a mapping,
a duplicate decision or the translation map changes.

Usage: python3 scripts/run_pipeline.py
"""
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

for stage in ("normalise.py", "combine.py", "translate.py", "researchers.py", "build_site.py", "check_site.py"):
    print(f"\n== {stage} ==", flush=True)
    result = subprocess.run([sys.executable, "-B", str(HERE / stage)])
    if result.returncode:
        sys.exit(f"{stage} failed; later stages were not run.")
