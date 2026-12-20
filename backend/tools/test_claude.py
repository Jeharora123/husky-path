"""Quick Claude connection test. Never prints your key.

Run from the backend/ folder:   python tools/test_claude.py   (or add model names to test, e.g. claude-sonnet-5-5)
"""
import os
import sys
import time
from pathlib import Path

import httpx
from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
load_dotenv(Path(__file__).resolve().parent.parent / ".env")
import ai  # noqa: E402

KEY = os.getenv("ANTHROPIC_API_KEY", "").strip()
models = sys.argv[1:] or [os.getenv("CLAUDE_MODEL", ai.DEFAULT_MODEL).strip() or ai.DEFAULT_MODEL]
if not KEY:
    sys.exit("No ANTHROPIC_API_KEY in backend/.env")
for model in models:
    started = time.monotonic()
    try:
        r = httpx.post(ai.CLAUDE_URL, timeout=60,
                       headers={"x-api-key": KEY, "anthropic-version": ai.API_VERSION, "content-type": "application/json"},
                       json={"model": model, "max_tokens": 20, "messages": [{"role": "user", "content": "Say OK."}]})
    except httpx.HTTPError as e:
        print(f"[FAIL] {model}: {e.__class__.__name__}")
        continue
    secs = time.monotonic() - started
    if r.status_code == 200:
        print(f"[OK]   {model}: answered in {secs:.1f}s")
    else:
        try:
            msg = r.json().get("error", {}).get("message", "")[:200]
        except ValueError:
            msg = r.text[:200]
        print(f"[FAIL] {model}: HTTP {r.status_code} - {msg}")
