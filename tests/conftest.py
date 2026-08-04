"""
Shared pytest fixtures.
"""
import sys
from pathlib import Path

# Make project modules importable without install
REPO_ROOT = Path(__file__).parent.parent
for mod in ("ai_inference", "spark_aggregator", "api_server"):
    p = str(REPO_ROOT / mod)
    if p not in sys.path:
        sys.path.insert(0, p)
