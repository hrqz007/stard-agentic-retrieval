"""Two fixed disjoint parts of the STARD train split, never dev."""
from pathlib import Path
import os

name = os.environ.get("STARD_SET","pilot100")
N_QUERIES = {"pilot100":100,"rest1135":1135}[name]
ROOT = Path("runs")/name
