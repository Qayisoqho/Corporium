"""Application assets resolve the same way from source and in a frozen build."""
from pathlib import Path
import sys

SOURCE_ROOT = Path(__file__).resolve().parents[1]
ASSET_ROOT = Path(getattr(sys, '_MEIPASS', SOURCE_ROOT))
