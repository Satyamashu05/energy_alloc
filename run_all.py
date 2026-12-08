"""One command to regenerate everything.

python run_all.py            data, forecasts, tests, all experiments, deliverables (about 75 min)
python run_all.py --quick    data, forecasts, tests, headline replay only (about 6 min)
python run_all.py --build    rebuild deliverables from existing outputs (about 1 min)
"""
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent

DATA = [["-m", "evgrid.data"], ["-m", "evgrid.forecast"],
        ["-m", "pytest", "-q", "-p", "no:cacheprovider", "tests"]]
EVIDENCE = [["-m", "evgrid.tune"], ["-m", "evgrid.experiments"]]
BUILD = [["-m", f"evgrid.{m}"] for m in ("figures", "report", "deck", "deck_pdf", "dashboard")]


def main():
    if "--quick" in sys.argv:
        steps = DATA + [["-m", "evgrid.experiments", "assumptions", "ladder"]]
    elif "--build" in sys.argv:
        steps = BUILD
    else:
        steps = DATA + EVIDENCE + BUILD
    for step in steps:
        print("\n>>", " ".join(step), flush=True)
        t = time.time()
        subprocess.run([sys.executable, *step], check=True, cwd=ROOT)
        print(f"<< {time.time() - t:.0f}s", flush=True)


if __name__ == "__main__":
    main()
