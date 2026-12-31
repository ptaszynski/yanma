// Part of yanma. License: BSD-3-Clause.
//
// The whole program for one line of text, in a browser or in Node.
import { Places } from "./addresses.js";
import { findContacts } from "./contacts.js";
import { Dictionary, decode, unpack } from "./dictionary.js";
import { Finder } from "./finder.js";
import { NameStep } from "./names.js";
import { flat } from "./text.js";

/** `read` returns the unpacked content of a file of the data. */
export async function start(read) {
  const [base, common, persons, places] = await Promise.all(
    ["base.bin", "common.bin", "persons.bin", "places.bin"].map(read));
  const data = unpack(base);
  const finder = new Finder(data, new Dictionary(data, unpack(common), read));
  const known = new Set(decode(persons).split("\n"));
  known.delete("");
  return new Engine(finder, new NameStep(finder, known, new Places(decode(places))));
}

class Engine {
  constructor(finder, step) {
    this.finder = finder;
    this.step = step;
  }

  /** The passages of a line and its words, like Masker.spans() and
   *  Masker.words() in Python. The positions count characters, not the units
   *  of a string in JavaScript. */
  async analyze(line, tell) {
    const { chars, copy } = flat(line.replace(/\r$/, ""));
    const first = findContacts(copy);
    const masked = [];
    const back = [];                    // place in the line for each character
    let pos = 0;
    const inside = [];                  // placeholders in `masked`
    for (const [s, e, type] of first) {
      for (; pos < s; pos++) {
        masked.push(chars[pos]);
        back.push(pos);
      }
      const tag = "[[" + type + "]]";
      inside.push([masked.length, masked.length + tag.length]);
      for (const c of tag) {
        masked.push(c);
        back.push(s);
      }
      pos = e;
    }
    for (; pos < chars.length; pos++) {
      masked.push(chars[pos]);
      back.push(pos);
    }
    back.push(chars.length);
    const words = await this.finder.read(masked, tell);
    const spans = first.concat(
      this.step.spans({ chars: masked, copy: flat(masked.join("")).copy },
        this.finder.names(words)).map(([s, e, type, reason]) => (
        [back[s], back[e - 1] + 1, type, reason])));
    spans.sort((a, b) => a[0] - b[0] || a[1] - b[1]);
    const shown = [];
    for (const { start, end, kind, probability } of words) {
      let s = start;
      let e = end;
      for (const [a, b] of inside) {
        if (a <= s && s < b) s = b;
        else if (s < a && a < e) e = a;
      }
      if (s < e) shown.push({ start: back[s], end: back[e - 1] + 1, kind, probability });
    }
    return {
      spans: spans.map(([start, end, type, reason]) => ({ start, end, type, reason })),
      words: shown,
    };
  }
}
