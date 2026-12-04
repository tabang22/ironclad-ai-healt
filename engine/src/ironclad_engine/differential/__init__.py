"""Stage 4 - matches a case against the knowledge base and ranks possible
illnesses, with the reasons for and against. No AI. See engine.py."""
from .engine import Differential, Possibility, find_possibilities

__all__ = ["Differential", "Possibility", "find_possibilities"]
