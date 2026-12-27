"""Plainvoice: rule-based editorial review without authorship guesses."""

from .analyzer import Issue, review_text

__all__ = ["Issue", "review_text"]
__version__ = "0.2.0"
