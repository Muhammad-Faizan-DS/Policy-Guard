"""Vercel FastAPI entrypoint. Local development uses ssa.api:app directly."""

import os

os.environ["SSA_HOSTED"] = "1"

from ssa.api import app

__all__ = ["app"]
