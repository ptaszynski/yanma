"""yanma (Yet Another Name MAsker) finds names of persons and other personal
information in Japanese text and replaces them with placeholders.

    >>> import yanma
    >>> yanma.mask("昨日は田中さんと遊んだ。")
    '昨日は[[PERSON]]さんと遊んだ。'

The class Masker has all options, and `yanma demo` in a terminal opens a page
to try the program.
"""
from .masker import TYPES, Masker, Span, Word

__version__ = "1.0.0"
__all__ = ["TYPES", "Masker", "Span", "Word", "mask", "spans"]

_usual = None


def _masker():
    global _usual
    if _usual is None:
        _usual = Masker()
    return _usual


def mask(text):
    """The text with a placeholder for every passage with personal
    information, with the usual options of Masker."""
    return _masker().mask(text)


def spans(text):
    """The passages that mask() replaces, as a list of Span."""
    return _masker().spans(text)
