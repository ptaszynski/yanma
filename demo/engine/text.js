// Part of yanma. License: BSD-3-Clause.
//
// Small functions that behave like those of Python. The patterns come from
// rules.js, which tools/build_demo.py writes from the patterns of the Python
// package, so that both versions of the tool use the same rules.
import { RULES } from "./rules.js";

class Pattern {
  constructor([source, groups]) {
    const spans = Object.keys(groups).length ? "d" : "";
    this.groups = groups;
    this.anywhere = new RegExp(source, "gu" + spans);
    this.here = new RegExp(source, "yu" + spans);
    this.whole = new RegExp("^(?:" + source + ")$", "u");
  }
}

const compiled = new Map();

/** The pattern with this name, such as "contacts.SCHEME_RE". */
export function pattern(name) {
  if (!compiled.has(name)) {
    if (!(name in RULES)) throw new Error("no pattern with the name " + name);
    compiled.set(name, new Pattern(RULES[name]));
  }
  return compiled.get(name);
}

function run(rx, text, pos, end) {
  if (end !== undefined && end < text.length) text = text.slice(0, end);
  pos = Math.max(0, pos);
  if (pos > text.length) return null;
  rx.lastIndex = pos;
  const m = rx.exec(text);
  if (m) m.end = m.index + m[0].length;
  return m;
}

/** Like rx.search(text, pos, end) in Python. */
export const search = (rx, text, pos = 0, end) => run(rx.anywhere, text, pos, end);

/** Like rx.match(text, pos, end) in Python. */
export const match = (rx, text, pos = 0, end) => run(rx.here, text, pos, end);

/** Like rx.fullmatch(text). */
export const fullmatch = (rx, text) => rx.whole.test(text);

/** Like list(rx.finditer(text)). */
export function matches(rx, text) {
  const out = [];
  let pos = 0;
  for (;;) {
    const m = search(rx, text, pos);
    if (!m) return out;
    out.push(m);
    pos = m.end > m.index ? m.end : m.end + 1;
    if (pos > text.length) return out;
  }
}

/** First position and position after the end of a group, as in m.span(k). */
export const span = (rx, m, k) => m.indices[rx.groups[k]];
export const group = (rx, m, k) => m[rx.groups[k]];

/** The number of the only group that matched, as m.lastindex in Python. */
export function matchedGroup(rx, m) {
  let last = 0;
  for (const k of Object.keys(rx.groups)) {
    if (m[rx.groups[k]] !== undefined) last = Math.max(last, Number(k));
  }
  return last;
}

/** Like text.find(part, start, end) in Python. */
export function find(text, part, start, end = text.length) {
  const at = text.indexOf(part, Math.max(0, start));
  return at >= 0 && at + part.length <= end ? at : -1;
}

export const count = (text, part) => text.split(part).length - 1;

/** The text without these characters at both ends, as text.strip(c). */
export function strip(text, c) {
  let a = 0;
  let b = text.length;
  while (a < b && text[a] === c) a++;
  while (b > a && text[b - 1] === c) b--;
  return text.slice(a, b);
}

/** Replaces single characters with the help of a map. */
export function translate(text, map) {
  let out = "";
  for (const c of text) out += map.get(c) ?? c;
  return out;
}

export const same = (a, b) => a.length === b.length && a.every((x, i) => x === b[i]);

export const isLetterOrDigit = (c) => c.length === 1 && /[A-Za-z0-9]/.test(c);
/** Like c.isdigit() and c.isspace() for one character or an empty text. */
export const isDigit = (c) => fullmatch(pattern("text.DIGIT"), c);
export const isSpace = (c) => fullmatch(pattern("text.SPACE"), c);

// --------------------------------------------------------------------------
// Characters outside of the basic plane
// --------------------------------------------------------------------------

// A string in JavaScript counts an emoji as two characters, a string in Python
// as one. The rules therefore work on a copy of the text in which one
// character of the basic plane stands for every such character. It belongs to
// the same kind: a letter, a digit, a telephone (📞) or another sign.
const STAND_IN = { letter: "\u3400", digit: "\u0660", telephone: "\u260e", sign: "\u2400" };

/** The characters of a text as a list, and the copy for the rules. */
export function flat(text) {
  const chars = Array.from(text);
  let copy = "";
  for (const c of chars) {
    if (c.length === 1) copy += c >= "\ud800" && c <= "\udfff" ? STAND_IN.sign : c;
    else if (c === "📞") copy += STAND_IN.telephone;
    else if (/\p{Nd}/u.test(c)) copy += STAND_IN.digit;
    else if (/[\p{L}\p{N}]/u.test(c)) copy += STAND_IN.letter;
    else copy += STAND_IN.sign;
  }
  return { chars, copy };
}
