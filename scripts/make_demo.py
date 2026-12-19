"""Generate the starter library bundled in the portable edition."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine.demo import generate
from engine.runtime import ROOT, Tools

if __name__ == "__main__":
    generate(ROOT / "build" / "starter", Tools(), starter=True)
