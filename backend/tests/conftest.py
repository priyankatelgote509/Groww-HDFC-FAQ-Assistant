"""Test configuration: keep the embedding warm-up out of the test run."""
from __future__ import annotations

import os

# Set before ``app.config`` is imported by any test module.
os.environ["WARMUP_ON_START"] = "false"
