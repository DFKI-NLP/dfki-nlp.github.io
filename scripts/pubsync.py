#!/usr/bin/env python3
"""Entry point: python scripts/pubsync.py {run,add} --help"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pubsync.cli import main  # noqa: E402

sys.exit(main())
