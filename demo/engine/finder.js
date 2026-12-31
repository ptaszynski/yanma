// Part of yanma. License: BSD-3-Clause.
//
// Finds names of persons in one line. This is yanma/finder.py in JavaScript,
// together with the part of MeCab that cuts a text into words
// (tokenizer.cpp and viterbi.cpp of MeCab 0.996).
import { decode } from "./dictionary.js";
import { isDigit } from "./text.js";
import { TABLES } from "./rules.js";

const OTHER = 0x25a1;
const RARE = new Map([[0x20bb7, 0x5409], [0x20b9f, 0x53f1]]);
const FORMS = new Set(TABLES.FORMS);
const ROLES = new Set(TABLES.ROLES);
const LONGEST_GROUP = 24;

/** The kinds of characters of a word. */
function shape(word) {
  const s = new Set();
  for (const c of word) {
    if (c >= "ぁ" && c <= "ゖ") s.add("h");
    else if (c >= "ァ" && c <= "ヺ") s.add("k");
    else if (c === "ー") s.add("ー");
    else if ((c >= "一" && c <= "鿿") || c === "々" || c === "ヶ") s.add("K");
    else if (isDigit(c)) s.add("0");
    else if (/\p{L}/u.test(c)) s.add(c < "\x80" ? "a" : "z");
    else s.add("x");
  }
  return [...s].sort().join("");
}

export class Finder {
  constructor(base, dictionary) {
    this.data = base;
    this.dictionary = dictionary;
    this.cut = base.cut;
    this.voiced = new Map(base.voiced.map(([c, i, to]) => [c * 2 + i, to]));
    // the bits of the description of a character in MeCab
    this.kinds = base.infos.map((x) => ({
      type: x & 0x3ffff, main: (x >>> 18) & 255, length: (x >>> 26) & 15,
      group: (x >>> 30) & 1, always: x >>> 31,
    }));
    this.unknown = base.unknown.map((xs) => xs.map(([left, right, cost, kind, fine]) => (
      { left, right, cost, kind, fine, row: null })));
    this.weight = new Map(decode(base.signs).split("\n").map((x, i) => (
      [x, [base.sign_weights[2 * i], base.sign_weights[2 * i + 1]]])));
    this.fine = new Map();
    base.pair2_at.forEach((at, i) => this.fine.set(at, i * 4));
    this.seen = new Map();
  }

  /** The ordinary form of a line, and the place in the line of each of its
   *  characters. */
  normal(chars) {
    const a = chars.map((c) => {
      const x = c.codePointAt(0);
      return x > 0xffff ? RARE.get(x) ?? OTHER : x;
    });
    const out = [];
    const places = [];
    a.forEach((x, i) => {
      if (i && (x === 0xff9e || x === 0xff9f)) {
        const to = this.voiced.get(a[i - 1] * 2 + x - 0xff9e);
        if (to) {
          out[out.length - 1] = to;
          return;
        }
      }
      out.push((x + this.data.form[x]) & 0xffff);
      places.push(i);
    });
    places.push(chars.length);
    return { text: out.map((x) => String.fromCharCode(x)).join(""), places };
  }

  info(text, i) {
    return this.kinds[this.data.kind[i < text.length ? text.charCodeAt(i) : 0]];
  }

  /** All words that can begin at this position, as in Tokenizer::lookup. */
  candidates(text, i) {
    const out = this.dictionary.at(text, i);
    const info = this.info(text, i);
    if (out.length && !info.always) return out;
    const add = (e) => {
      for (const x of this.unknown[info.main]) out.push({ ...x, size: e - i });
    };
    const same = (x, y) => (x.type & y.type) !== 0;
    let e = i + 1;
    let whole = -1;
    if (info.group) {
      let last = info;
      let p = e;
      while (p < text.length && same(last, this.info(text, p))) last = this.info(text, p++);
      if (p - e <= LONGEST_GROUP) add(p);
      whole = p;
    }
    for (let n = 1; n <= info.length && e <= text.length && e !== whole; n++) {
      add(e);
      if (!same(info, this.info(text, e))) break;
      e++;
    }
    if (!out.length) add(e);
    return out;
  }

  /** The words of a line with the smallest sum of costs, as in Viterbi. */
  words(text) {
    const { matrix, left } = this.data;
    const ends = Array.from({ length: text.length + 1 }, () => []);
    ends[0].push({ total: 0, right: 0, before: null });
    const connect = (at, x) => {
      let best = null;
      let least = Infinity;
      for (let k = ends[at].length - 1; k >= 0; k--) {
        const total = ends[at][k].total + matrix[ends[at][k].right + left * x.left] + x.cost;
        if (total < least) {
          least = total;
          best = ends[at][k];
        }
      }
      x.total = least;
      x.before = best;
    };
    for (let i = 0; i < text.length; i++) {
      if (!ends[i].length) continue;
      const found = this.candidates(text, i);
      for (let k = found.length - 1; k >= 0; k--) {
        const x = found[k];
        x.start = i;
        connect(i, x);
        ends[i + x.size].push(x);
      }
    }
    const last = { left: 0, cost: 0 };
    connect(text.length, last);
    const out = [];
    for (let x = last.before; x.before; x = x.before) out.push(x);
    return out.reverse();
  }

  /** The weights of the signs of a word that is not in the dictionary. */
  newWord(word, kind) {
    const key = kind + " " + word;
    if (!this.seen.has(key)) {
      const c = "c=" + TABLES.CLASSES[kind];
      const t = "t=" + shape(word);
      const h = "h=" + (FORMS.has(word) ? 1 : ROLES.has(word) ? 2 : 0);
      const row = new Float32Array(10);
      [["", [c, t, "l=" + Math.min(word.length, 6), h, "f=" + word[0], "e=" + word.at(-1),
             "f2=" + word.slice(0, 2), "e2=" + word.slice(-2)]],
       ["-1", [c, t, h]], ["1", [c, t, h]], ["-2", [c, t]], ["2", [c, t]],
      ].forEach(([place, signs], k) => {
        for (const sign of signs) {
          const w = this.weight.get(place + sign);
          if (w) {
            row[2 * k] += w[0];
            row[2 * k + 1] += w[1];
          }
        }
      });
      this.seen.set(key, row);
    }
    return this.seen.get(key);
  }

  /** For every word the sum of the weights of its signs, for "begins a name"
   *  and "continues a name", compared with "no name". */
  scores(words) {
    const { edge, pair, three, pair2, classes: n, fine } = this.data;
    const s = words.map((x) => Float32Array.from(x.row.subarray(0, 2)));
    const add = (i, from, at) => {
      s[i][0] += from[at];
      s[i][1] += from[at + 1];
    };
    const last = words.length - 1;
    words.forEach((x, i) => {
      // the order of the sums is that of finder.py, so that rounding is equal
      if (i > 0) add(i, words[i - 1].row, 2);
      if (i < last) add(i, words[i + 1].row, 4);
      if (i > 1) add(i, words[i - 2].row, 6);
      if (i < last - 1) add(i, words[i + 2].row, 8);
      if (i === 0) add(i, edge, 0);
      if (i === last) add(i, edge, 2);
      if (i < 2) add(i, edge, 4);
      if (i > last - 2) add(i, edge, 6);
      let a = i ? words[i - 1].kind : 0;
      let b = i < last ? words[i + 1].kind : 0;
      add(i, pair, 4 * (a * n + x.kind));
      add(i, pair, 4 * (x.kind * n + b) + 2);
      add(i, three, 2 * ((a * n + x.kind) * n + b));
      a = i ? words[i - 1].fine : 0;
      b = i < last ? words[i + 1].fine : 0;
      const p = this.fine.get(a * fine + x.fine);
      const q = this.fine.get(x.fine * fine + b);
      if (p !== undefined) add(i, pair2, p);
      if (q !== undefined) add(i, pair2, q + 2);
    });
    return s;
  }

  /** The probability of every word to be in a name (forward-backward). */
  shares(s) {
    const n = s.length;
    const clip = (x) => Math.exp(Math.min(40, Math.max(-40, x)));
    const w = s.map((x) => [1, clip(x[0]), clip(x[1])]);
    const m = [0, 1, 2].map((i) => [0, 1, 2].map((j) => (
      Math.exp(this.data.step[3 * i + j] - this.data.step[0]))));
    m[0][2] = 0;
    const sum = (k) => w.reduce((x, y) => x + y[k], 0);
    const most = sum(1) * Math.max(1, m[0][1], m[1][1], m[2][1]) *
      Math.max(1, m[1][0], m[2][0]) * Math.exp(Math.min(sum(2) * Math.max(m[1][2], m[2][2]), 50));
    if (!(most >= 0.02)) return new Array(n).fill(0);
    const equal = (x) => {
      const total = x[0] + x[1] + x[2];
      return x.map((y) => y / total);
    };
    const f = [];
    w.forEach((x, i) => {
      f.push(equal(i ? x.map((y, j) => (
        y * (f[i - 1][0] * m[0][j] + f[i - 1][1] * m[1][j] + f[i - 1][2] * m[2][j])))
        : [x[0], x[1], 0]));
    });
    const inside = new Array(n);
    let g = [1, 1, 1];
    for (let i = n - 1; i >= 0; i--) {
      inside[i] = 1 - equal(f[i].map((x, j) => x * g[j]))[0];
      const h = w[i].map((x, j) => x * g[j]);
      g = equal(m.map((row) => h[0] * row[0] + h[1] * row[1] + h[2] * row[2]));
    }
    return inside;
  }

  /** The words of a line: {start, end, kind, probability}, with positions in
   *  the line. `tell` see Dictionary.load. */
  async read(chars, tell) {
    const { text, places } = this.normal(chars);
    if (!text) return [];
    await this.dictionary.load(text, tell);
    const words = this.words(text);
    for (const x of words) x.row ??= this.newWord(text.substr(x.start, x.size), x.kind);
    const inside = this.shares(this.scores(words));
    return words.map((x, i) => ({
      start: places[x.start], end: places[x.start + x.size],
      kind: TABLES.CLASSES[x.kind], probability: inside[i],
    }));
  }

  /** The passages of neighboring words that are parts of a name. */
  names(words) {
    const out = [];
    words.forEach((x, i) => {
      if (x.probability < this.cut) return;
      if (i && words[i - 1].probability >= this.cut) out.at(-1)[1] = x.end;
      else out.push([x.start, x.end]);
    });
    return out;
  }
}
