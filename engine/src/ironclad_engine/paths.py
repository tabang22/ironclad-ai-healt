"""Where the engine's folders are on disk.

This file lives at engine/src/ironclad_engine/paths.py, so the engine
folder is three levels up. Every other module asks here instead of
working out paths itself, so files can move without breaking things.
"""
from pathlib import Path

ENGINE_DIR = Path(__file__).resolve().parents[2]  # .../engine
PROMPTS_DIR = ENGINE_DIR / "prompts"              # instructions for Claude
WEB_DIR = ENGINE_DIR / "web"                      # old web pages (legacy)
EXAMPLES_DIR = ENGINE_DIR / "examples"            # made-up test patients
ENV_FILE = ENGINE_DIR / ".env"                    # local secrets (never uploaded)
KNOWLEDGE_DIR = ENGINE_DIR.parent / "knowledge"   # medical knowledge base (project root)
