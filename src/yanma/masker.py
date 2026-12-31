"""Both steps together: contacts.py and names.py."""
from __future__ import annotations

import re
from bisect import bisect_left, bisect_right
from collections import namedtuple

from . import contacts as first_step

# The types of passages that can be replaced
TYPES = ("PERSON", "PUBLIC_PERSON", "USER", "ADDRESS",
         "URL", "EMAIL", "TEL", "BANK_ACCOUNT")

Span = namedtuple("Span", "start end type reason")
Span.__doc__ = """A passage of a text: text[start:end]. `type` is one of
TYPES. `reason` is the rule that found it (see docs/rules.md)."""

Word = namedtuple("Word", "start end kind probability")
Word.__doc__ = """A word of a text as MeCab cut it. `kind` is its class in the
dictionary (see docs/method.md), and `probability` the probability to be a part
of a name of a person."""


_CR = re.compile("\r(?=\n|\\Z)")


class Masker:
    """Finds passages with personal information and replaces them.

    names        with False, the second step is left out (persons, accounts
                 after @ and postal addresses). The first step works without
                 numpy, MeCab and the dictionary.
    contacts     with False, the first step is left out (web, e-mail,
                 telephone and bank accounts)
    keep         types that stay in the text, for example ["PUBLIC_PERSON"]
    placeholder  the text that stands in place of a passage. The type replaces
                 {}.
    dictionary   folder with another dictionary and its weights
    persons      file with another list of public persons
    places       file with another list of towns
    cut          smallest probability of a name
    near         number of lines before and after a line in which the same name
                 is searched: the number of the weights (usual) or 0 (none)
    low          smallest probability of a passage that is compared with the
                 lines nearby
    """

    def __init__(self, *, names=True, contacts=True, keep=(),
                 placeholder="[[{}]]", dictionary=None, persons=None,
                 places=None, cut=None, near=None, low=None):
        self.keep = frozenset([keep] if isinstance(keep, str) else keep)
        if not self.keep <= set(TYPES):
            raise ValueError("unknown type %s (possible: %s)" % (
                ", ".join(sorted(self.keep - set(TYPES))), ", ".join(TYPES)))
        self.tag = {x: placeholder.replace("{}", x) for x in TYPES}
        self.contacts = contacts
        self.step = None
        if names:
            from . import dictionary as folders
            from .names import PERSONS, PLACES, NameStep
            self.step = NameStep(folders.folder(dictionary),
                                 persons or PERSONS, places or PLACES, cut,
                                 low, near)

    def spans(self, text):
        """All passages to replace, in the order of the text."""
        text, original = _line_ends(text)
        first = _First(text, self.contacts)
        out = first.spans
        if self.step is not None:
            out += [(first.back(s), first.back(e), what, reason)
                    for s, e, what, reason in self.step.spans(first.text)]
            out.sort()
        return [Span(*original(s, e), what, reason)
                for s, e, what, reason in out if what not in self.keep]

    def mask(self, text):
        """The text with a placeholder for every passage."""
        return self.replace(text, self.spans(text))

    def replace(self, text, spans):
        """The text with placeholders for these passages of it."""
        out, pos = [], 0
        for s, e, what, _ in spans:
            out += text[pos:s], self.tag[what]
            pos = e
        out.append(text[pos:])
        return "".join(out)

    def words(self, text):
        """The words of a text, without the passages of the first step."""
        if self.step is None:
            return []
        from .finder import CLASSES
        text, original = _line_ends(text)
        first = _First(text, self.contacts)
        start, stop, kind, _, inside, pos = self.step.finder.read(first.text)
        start, stop = start.tolist(), stop.tolist()
        if pos is not None:
            pos = pos.tolist() + [len(first.text)]
            start, stop = [pos[x] for x in start], [pos[x] for x in stop]
        out = []
        for s, e, k, p in zip(start, stop, kind.tolist(), inside.tolist()):
            s, e = first.outside(s, e)
            if s < e:
                out.append(Word(*original(first.back(s), first.back(e)),
                                CLASSES[k], p))
        return out


def _line_ends(text):
    r"""The text with \n in place of \r\n, so that the last word of a line
    stands at its end. Also returns a function for the positions of a passage
    in the original text."""
    gone = [x.start() for x in _CR.finditer(text)] if "\r" in text else []
    if not gone:
        return text, lambda s, e: (s, e)
    gone = [x - i for i, x in enumerate(gone)]      # places in the new text
    return _CR.sub("", text), lambda s, e: (
        s + bisect_right(gone, s), e + bisect_left(gone, e))


class _First:
    """The result of the first step: `spans` has the passages, and `text` is
    the text with their placeholders, in which the second step searches."""

    def __init__(self, text, use=True):
        self.spans = first_step.find_all(text) if use else []
        self.text, self.begin, self.end, self.shift = text, [], [], []
        if not self.spans:
            return
        out, pos, new = [], 0, 0
        for s, e, what, _ in self.spans:
            tag = first_step.MASK[what]
            out += text[pos:s], tag
            new += s - pos
            self.begin.append(new)
            new += len(tag)
            self.end.append(new)
            self.shift.append(e - new)
            pos = e
        self.text = "".join(out) + text[pos:]

    def back(self, x):
        """The position in the original text for a position in self.text that
        is not inside of a placeholder."""
        i = bisect_right(self.end, x) - 1
        return x + self.shift[i] if i >= 0 else x

    def outside(self, s, e):
        """The part of a word that is not in a placeholder. A row of signs
        such as ]]。 can be one word."""
        i = bisect_right(self.begin, s) - 1
        if i >= 0:
            s = max(s, self.end[i])
        i = bisect_left(self.begin, s)
        if i < len(self.begin):
            e = min(e, self.begin[i])
        return s, e
