"""Turns the regular expressions of the Python package into JavaScript.

The page has to find the same passages as the program, so its patterns are not
written a second time. This program reads the syntax tree that the parser of
Python builds for a pattern, and writes it in the syntax of JavaScript. The
differences between the two languages are:

- \\w, \\d and \\s mean the characters of Python (Unicode), not those of
  JavaScript,
- a pattern that ignores case lists both forms of every letter, because the two
  languages do not agree about all letters,
- possessive quantifiers and atomic groups become a lookahead with a group
  and a reference to it, so the numbers of the groups change.

The searched text contains only characters of the basic plane. The function
flat() in text.js replaces all other characters by STAND_IN and similar signs.
"""
from __future__ import annotations

import functools
import re
import unicodedata
from re import _constants as C
from re import _parser as parser

BASIC_PLANE = "".join(chr(i) for i in range(0x10000)
                      if not 0xD800 <= i < 0xE000)
WORD = r"\p{L}\p{N}_"
STAND_IN = {"\U0001F4DE": "\u260E"}         # telephone receiver: telephone


def basic(code):
    """A character of the basic plane for a character of a pattern."""
    return code if code <= 0xFFFF else ord(STAND_IN[chr(code)])


def character(code, in_class):
    """One character in a pattern."""
    c = chr(code)
    if c.isascii() and c.isalnum():
        return c
    if c in ("\\]^-[/" if in_class else "\\^$.*+?()[]{}|/"):
        return "\\" + c
    if c != " " and (unicodedata.category(c)[0] in "CZM"):
        return "\\u%04x" % code
    return c


@functools.lru_cache(None)
def accepted(source, ignore_case):
    """The characters of the basic plane that a pattern accepts."""
    return frozenset(re.findall(source, BASIC_PLANE,
                                re.I if ignore_case else 0))


def ranges(chars):
    """The content of a character class with these characters."""
    runs = []
    for c in sorted(map(ord, chars)):
        if runs and runs[-1][1] == c - 1:
            runs[-1][1] = c
        else:
            runs.append([c, c])
    return "".join(character(a, True) + ("-" * (b > a + 1) + character(b, True)
                                         if b > a else "") for a, b in runs)


def character_class(items, ignore_case):
    names = {str(av) for op, av in items if op is C.CATEGORY}
    negated = any(op is C.NEGATE for op, _ in items)
    if "CATEGORY_NOT_WORD" in names:        # [^\W\d_]: any letter
        rest = [av for op, av in items if op is C.LITERAL]
        if not negated or rest != [ord("_")] or \
                names != {"CATEGORY_NOT_WORD", "CATEGORY_DIGIT"}:
            raise ValueError("unknown class: %r" % (items,))
        return r"[\p{L}\p{Nl}\p{No}]"
    if "CATEGORY_NOT_SPACE" in names:       # [^\S\n]: any space but \n
        if not negated or len(names) > 1:
            raise ValueError("unknown class: %r" % (items,))
        return "[" + ranges(accepted(r"\s", False) - {
            chr(av) for op, av in items if op is C.LITERAL}) + "]"
    out = ""
    for op, av in items:
        if op is C.LITERAL or op is C.RANGE:
            a, b = av if op is C.RANGE else (basic(av), basic(av))
            if b > 0xFFFF:
                raise ValueError("a range outside of the basic plane")
            out += ranges(accepted("[\\u%04x-\\u%04x]" % (a, b), True)
                          if ignore_case else map(chr, range(a, b + 1)))
        elif op is C.CATEGORY:
            out += {"CATEGORY_WORD": WORD, "CATEGORY_DIGIT": r"\p{Nd}",
                    "CATEGORY_SPACE": ranges(accepted(r"\s", False))}[str(av)]
        elif op is not C.NEGATE:
            raise ValueError(op)
    return "[" + "^" * negated + out + "]"


class Writer:
    def __init__(self):
        self.count = 0
        self.groups = {}                    # number in Python: in JavaScript

    def sequence(self, items, flags):
        return "".join(self.item(op, av, flags) for op, av in items)

    def item(self, op, av, flags):
        ignore = bool(flags & re.I)
        if op is C.LITERAL:
            av = basic(av)
            both = accepted("[\\u%04x]" % av, True) if ignore else ()
            return "[" + ranges(both) + "]" if len(both) > 1 \
                else character(av, False)
        if op is C.NOT_LITERAL:
            return character_class([(C.NEGATE, None), (C.LITERAL, av)], ignore)
        if op is C.IN:
            return character_class(av, ignore)
        if op is C.ANY:
            return r"[^\n]"
        if op is C.BRANCH:
            return "(?:" + "|".join(self.sequence(x, flags)
                                    for x in av[1]) + ")"
        if op is C.SUBPATTERN:
            group, add, remove, content = av
            flags = (flags | add) & ~remove
            if group is None:
                return "(?:" + self.sequence(content, flags) + ")"
            self.count += 1
            self.groups[group] = self.count
            return "(" + self.sequence(content, flags) + ")"
        if op is C.MAX_REPEAT or op is C.MIN_REPEAT:
            return self.repeat(*av, flags) + "?" * (op is C.MIN_REPEAT)
        if op is C.POSSESSIVE_REPEAT or op is C.ATOMIC_GROUP:
            self.count += 1
            number = self.count
            return "(?:(?=(" + (
                self.repeat(*av, flags) if op is C.POSSESSIVE_REPEAT
                else self.sequence(av, flags)) + "))\\%d)" % number
        if op is C.ASSERT or op is C.ASSERT_NOT:
            direction, content = av
            return "(?" + "<" * (direction < 0) + \
                ("=" if op is C.ASSERT else "!") + \
                self.sequence(content, flags) + ")"
        if op is C.AT and av in (C.AT_BEGINNING, C.AT_BEGINNING_STRING):
            return "^"
        if op is C.AT and av in (C.AT_END, C.AT_END_STRING):
            return "$"
        if op is C.GROUPREF:
            return "(?:\\%d)" % self.groups[av]
        raise ValueError(op)

    def repeat(self, least, most, content, flags):
        x = self.sequence(content, flags)
        if len(content) != 1 or content[0][0] not in (
                C.LITERAL, C.NOT_LITERAL, C.IN, C.ANY):
            x = "(?:" + x + ")"
        if (least, most) == (0, 1):
            return x + "?"
        if most == C.MAXREPEAT:
            return x + ("*" if least == 0 else "+" if least == 1
                        else "{%d,}" % least)
        return x + ("{%d}" % least if least == most
                    else "{%d,%d}" % (least, most))


def javascript(pattern):
    """The source of a compiled pattern in JavaScript, and the new numbers of
    its groups."""
    if pattern.flags & ~(re.IGNORECASE | re.UNICODE):
        raise ValueError("this flag is not supported: %r" % pattern)
    w = Writer()
    source = w.sequence(parser.parse(pattern.pattern, pattern.flags),
                        pattern.flags)
    return source, w.groups
