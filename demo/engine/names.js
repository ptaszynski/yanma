// Part of yanma. License: BSD-3-Clause.
//
// The second step in JavaScript for one line: names of persons, names of
// accounts after @ and postal addresses. The functions have the names and the
// order of those in yanma/names.py, which also explains the rules. A line is
// an object {chars, copy}, see flat() in text.js.
import { findAddresses, narrow, plain as plainPlace } from "./addresses.js";
import {
  fullmatch, group, isSpace, match, matches, pattern, search, span,
} from "./text.js";
import { TABLES } from "./rules.js";

const P = (name) => pattern("names." + name);

const NOT_AN_ACCOUNT = new Set(TABLES.NOT_AN_ACCOUNT);
const HON = TABLES.HON;

/** The form in which names of persons are compared. */
export function plain(chars) {
  const out = chars.map((c) => {
    const n = c.normalize("NFKC");
    return Array.from(n).length === 1 ? n : c;
  });
  return out.join("").replace(P("FILLER").anywhere, "");
}

export function findAccounts(text) {
  const rx = P("ACCOUNT");
  const out = [];
  for (const m of matches(rx, text)) {
    const w = narrow(group(rx, m, 1)).toLowerCase();
    if (!NOT_AN_ACCOUNT.has(w) && !match(P("VENUE"), w)) out.push(span(rx, m, 1));
  }
  return out;
}

function honorific(text, e) {
  for (const h of HON) if (text.startsWith(h, e)) return e + h.length;
  return e;
}

function wholeWord(text, s, e, low, high) {
  const isKana = (i) => i < text.length && match(P("KATAKANA"), text, i) !== null;
  if (isKana(s)) while (s > low && isKana(s - 1)) s--;
  if (isKana(e - 1) || text[e] === "ー") while (e < high && isKana(e)) e++;
  return [s, e];
}

export function trim(text, s, e) {
  for (let p = Math.max(s + 1, e - 3); p < e; p++) {
    const m = match(P("HALF"), text, p);
    if (m && m.end === e) {
      e = p;
      break;
    }
  }
  for (let i = 0; i < 2; i++) {
    const m = search(P("FORM"), text.slice(s, e));
    if (!m) break;
    e = s + m.index;
  }
  while (e > s + 1 && isSpace(text[e - 1])) e--;
  while (s < e - 1 && isSpace(text[s])) s++;
  return [s, e];
}

export class NameStep {
  constructor(finder, persons, places) {
    this.finder = finder;
    this.public = persons;
    this.places = places;
  }

  isPlace(text, s, e) {
    if (honorific(text, e) > e) return false;
    for (const b of [e, e + 1]) {
      const c = text.slice(b - 1, b);
      if (c === "駅" && b - s > 1) return true;
      if (c && "市区町村都府県".includes(c) &&
          (this.places.cities.has(plainPlace(text.slice(s, b))) ||
           fullmatch(P("PREFECTURE"), text.slice(s, b)))) {
        return true;
      }
    }
    return false;
  }

  title(line, s, e) {
    if (e - s > 2 && !this.public.has(plain(line.chars.slice(s, e)))) {
      for (let p = Math.max(s + 1, e - 8); p < e; p++) {
        const m = match(P("OFFICE"), line.copy, p);
        if (m && m.end >= e) return p;
      }
    }
    return e;
  }

  kind(line, s, e, before) {
    const name = plain(line.chars.slice(s, e));
    if (this.public.has(name) ||
        this.public.has(plain(line.chars.slice(s, honorific(line.copy, e))))) {
      before.add(name);
      return ["PUBLIC_PERSON", "list"];
    }
    if (match(P("OFFICE"), line.copy, e)) {
      before.add(name);
      return ["PUBLIC_PERSON", "office"];
    }
    for (const other of before) {
      if (name && (other.startsWith(name) || other.endsWith(name))) {
        return ["PUBLIC_PERSON", "part"];
      }
    }
    return ["PERSON", "found"];
  }

  /** All passages to replace, as [start, end, type, reason], sorted. */
  spans(line, passages) {
    const text = line.copy;
    const fixed = [];
    if (search(pattern("addresses.CAND_RE"), text)) {
      for (const [s, e, kind] of findAddresses(text, this.places)) {
        fixed.push([s, e, "ADDRESS", kind]);
      }
    }
    for (const [s, e] of findAccounts(text)) fixed.push([s, e, "USER", "at"]);
    const blocked = fixed.map(([s, e]) => [s, e]);
    for (const m of matches(P("PLACEHOLDER"), text)) blocked.push([m.index, m.end]);
    blocked.sort((a, b) => a[0] - b[0] || a[1] - b[1]);
    let found = [];
    let pos = 0;
    passages.forEach(([first, last], i) => {
      let [s, e] = wholeWord(text, first, last, pos,
        i + 1 < passages.length ? passages[i + 1][0] : text.length);
      pos = e;
      let [a, b] = trim(text, s, e);
      if (b < e && !HON.includes(text.slice(b, e).trim()) &&
          this.public.has(plain(line.chars.slice(a, e)))) {
        b = e;
      }
      s = a;
      e = this.title(line, a, b);
      if (blocked.findLast(([x]) => x < e)?.[1] > s) return;
      if (search(P("NAME_CHAR"), text, s, e) && !this.isPlace(text, s, e)) found.push([s, e]);
    });
    found = this.join(line, found);
    const before = new Set();
    for (const [s, e] of found) fixed.push([s, e, ...this.kind(line, s, e, before)]);
    return fixed.sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  }

  join(line, found) {
    const out = [];
    const known = (s, e) => this.public.has(plain(line.chars.slice(s, e)));
    for (const [s, e] of found) {
      if (out.length) {
        const [a, b] = out.at(-1);
        if (b === s || (b === s - 1 && match(P("FILLER"), line.copy, b))) {
          if (known(a, e) || (b === s && !(known(a, b) || known(s, e)))) {
            out[out.length - 1] = [a, e];
            continue;
          }
        }
      }
      out.push([s, e]);
    }
    return out;
  }
}
