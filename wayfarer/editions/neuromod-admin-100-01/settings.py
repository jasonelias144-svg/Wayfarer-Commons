import os, sys
from pathlib import Path
from edition_clock import END, ID, START

ROOT = Path(__file__).resolve().parent
BASE = ROOT.parent
RUNTIME = ROOT / "runtime"
sys.path.insert(0, str(RUNTIME))
os.umask(0o077)
SUIT = "NeuroMod v144"
