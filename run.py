"""One command for the whole project: python run.py

Downloads 36 monthly files (330 MB; the site is slow), trains and tests the model, and writes the dashboard and the CRM table.
"""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STEPS = ["extract.consumidor", "analysis.run", "dashboard.build"]

if __name__ == "__main__":
    for step in STEPS:
        print(f"== {step}", flush=True)
        subprocess.run([sys.executable, "-X", "utf8", "-m", step], cwd=ROOT, check=True)
