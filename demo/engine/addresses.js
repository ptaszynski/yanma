// Part of yanma. License: BSD-3-Clause.
//
// Postal addresses in JavaScript. The functions have the names and the order
// of those in yanma/addresses.py, which also explains the rules.
import {
  fullmatch, isDigit, match, matchedGroup, matches, pattern, search, span, strip, translate,
} from "./text.js";
import { TABLES } from "./rules.js";

const P = (name) => pattern("addresses." + name);

const MAP = new Map([["\u3000", " "], ["\u00a0", " "]]);
for (let c = 0xff01; c < 0xff5f; c++) {
  MAP.set(String.fromCharCode(c), String.fromCharCode(c - 0xfee0));
}
/** Full-width letters and digits as ordinary ones. */
export const narrow = (text) => translate(text, MAP);
const NARROW = new Map(MAP);
for (const c of TABLES.ADDRESS_DASHES) NARROW.set(c, "-");

const PLAIN = new Map(Object.entries(TABLES.PLAIN));
export const plain = (name) => translate(name, PLAIN);

const SPACES = new Set([" ", "\u3000"]);

/** The municipalities and towns of the list. */
export class Places {
  constructor(text) {
    this.cities = new Set();
    this.towns = new Set();
    for (const line of text.split("\n")) {
      if (line) (line[0] === "C" ? this.cities : this.towns).add(line.slice(2));
    }
    this.long = Math.max(...Array.from(this.cities, (x) => x.length));
  }

  citiesIn(region) {
    const r = plain(region);
    const out = [];
    for (let i = 0; i < r.length - 1; i++) {
      for (let n = Math.min(this.long, r.length - i); n > 1; n--) {
        if ("市区町村".includes(r[i + n - 1]) && this.cities.has(r.slice(i, i + n))) {
          out.push([i, i + n]);
          break;
        }
      }
    }
    return out;
  }

  townStart(region) {
    const r = plain(region);
    for (let n = Math.min(16, r.length); n > 0; n--) {
      if (this.towns.has(r.slice(r.length - n))) return r.length - n;
    }
    const m = search(P("JO_TOWN"), r);
    return m ? m.index : null;
  }

  isTown(name) {
    return this.towns.has(plain(name));
  }

  beginsWithTown(name) {
    const r = plain(name);
    for (let n = r.length - 1; n > 1; n--) if (this.towns.has(r.slice(0, n))) return true;
    return false;
  }
}

const skeleton = (chain) => {
  let out = "";
  let pos = 0;
  for (const m of matches(P("NUMBER"), chain)) {
    out += chain.slice(pos, m.index) + "n";
    pos = m.end;
  }
  return (out + chain.slice(pos)).replaceAll(" ", "");
};

/** Spans [start, end, reason] of the addresses in one line. */
export function findAddresses(line, places) {
  const d = translate(line, NARROW);
  const out = [];
  const postal = P("POSTAL");
  for (const m of matches(postal, d)) {
    out.push([...span(postal, m, matchedGroup(postal, m)), "postal_code"]);
  }
  const street = P("KYOTO_STREET");
  for (const m of matches(street, line)) out.push([...span(street, m, 1), "street"]);
  let pos = 0;
  for (;;) {
    const m = search(P("CHAIN"), d, pos);
    if (!m) break;
    pos = Math.max(m.end, m.index + 1);
    const found = one(line, d, m, places);
    if (!found) continue;
    let [s, e, kind] = found;
    const b = match(P("BUILDING"), line, e);
    if (b) e = Math.max(e, b.end);
    out.push([s, e, kind]);
    pos = e;
  }
  if (out.length < 2) return out;
  out.sort((a, b) => a[0] - b[0] || a[1] - b[1] || (a[2] < b[2] ? -1 : a[2] > b[2] ? 1 : 0));
  const merged = [out[0]];
  for (const [s, e, kind] of out.slice(1)) {
    const last = merged.at(-1);
    if (s < last[1]) merged[merged.length - 1] = [last[0], Math.max(e, last[1]), last[2]];
    else merged.push([s, e, kind]);
  }
  return merged;
}

function town(name, places) {
  if (!name) return [false, true];
  if (name[0] === "の") return [false, false];
  const parts = name.split(/[ \u3000]/);
  if (parts.length > 1) {
    if (parts.length > 3 || !parts.every((x) => fullmatch(P("PLAIN_TOWN"), x))) {
      return [false, false];
    }
    name = parts.join("");
  }
  if (places.isTown(name) || fullmatch(P("JO_TOWN"), name)) return [true, true];
  const fits = name.length <= 25 && fullmatch(P("PLAIN_TOWN"), name) && !isDigit(name.at(-1));
  return [fits && (name.includes("字") || places.beginsWithTown(name)), fits];
}

function counter(d, e, sk, strong, loose) {
  if (sk.endsWith("号") || sk.endsWith("地")) return false;
  if (loose && d.slice(e, e + 1) === " ") return false;
  const m = match(P("COUNTER"), d, e);
  if (!m) return false;
  return !(loose && match(P("KANJI_OR_KATAKANA"), d, m.end) !== null &&
           !"時分秒円".includes(d[m.end - 1]));
}

function result(chain) {
  const n = chain.split("-");
  if (!n.every((x) => /^[0-9]+$/.test(x))) return false;
  return n.some((x) => x[0] === "0") ||
    ([3, 4].includes(n.length) && ["3", "4", "5"].includes(n[0]) &&
     n.reduce((a, x) => a + Number(x), 0) === 10);
}

function stripEnd(text) {
  let e = text.length;
  while (e > 0 && SPACES.has(text[e - 1])) e--;
  return text.slice(0, e);
}

function one(line, d, m, places) {
  const s = m.index;
  let e = m.end;
  while (d[e - 1] === " ") e--;
  const sk = skeleton(d.slice(s, e));
  const strong = fullmatch(P("STRONG"), sk);
  const digits = "0123456789".includes(d[s]);
  if (!strong && !fullmatch(P("LOOSE"), sk) && !["n", "n番", "n丁目"].includes(sk)) return null;
  if (["n", "n番"].includes(sk) && !digits) return null;
  if (fullmatch(P("MOST"), d.slice(s, e))) return null;     // 一番の一押し, 一番一生懸命
  if (e < d.length && d[e] === "-" && isDigit(d.slice(e + 1, e + 2))) return null;
  if (fullmatch(P("DATE"), d.slice(s, e))) return null;
  const r = search(P("REGION"), line, s - 40, s);
  if (!r) return null;
  const region = stripEnd(r[0]);
  if (!region || s - r.index - region.length > 1) return null;
  const a = r.index;
  const next = d.slice(e, e + 1);
  const letter = /^[A-Za-z]$/.test(next) && !"FB".includes(next);
  let ends = places.citiesIn(region).map(([i, j]) => [i, j, region.slice(i, j)]);
  if (!ends.length) {
    ends = matches(P("PREFECTURE_AND_CITY"), region).map((p) => [p.index, p.end, p[0]]);
  }
  for (const [i, j, city] of ends) {
    const rest = region.slice(j);
    let k = 0;
    while (k < rest.length && SPACES.has(rest[k])) k++;
    const name = rest.slice(k);
    const [known, fits] = town(name, places);
    if (!fits) continue;
    const whole = "市区".includes(city.at(-1)) || city.slice(0, -3).includes("郡") ||
      search(P("DISTRICT_BEFORE"), region.slice(0, i)) !== null;
    if (!name && !whole) break;
    const start = a + j + k;
    if (strong) return counter(d, e, sk, strong, true) ? null : [start, e, "number"];
    if (sk === "n丁目") return search(P("JO_END"), name) ? [start, e, "number"] : null;
    if (letter) return null;
    if (sk === "n" || sk === "n番") {
      return known && (next === "" || " )」、。,(/[<\0".includes(next)) ? [start, e, "short"] : null;
    }
    if (counter(d, e, sk, strong, known)) return null;
    if (digits && (known || name.length >= 2 ||
                   (!name && "町村".includes(city.at(-1)) && whole))) {
      return [start, e, "short"];
    }
    return null;
  }
  if (!strong || letter) return null;
  const chome = sk.includes("丁目");
  if (!chome && (counter(d, e, sk, strong, false) || result(d.slice(s, e)))) return null;
  let t = places.townStart(region);
  if (t !== null && region.length - t === 1 && !chome && (
    "中大東西南北上下前後町表平台作流関界原島林森".includes(region[t]) ||
    search(P("KANJI_OR_DIGIT_END"), region.slice(0, t)) ||
    search(P("KATAKANA_END"), region))) {
    t = null;
  }
  if (t && !chome && !sk.startsWith("n番地") && match(P("HIRAGANA_PAIR"), region, t - 1)) {
    t = null;                               // ください9-9-9
  }
  if (t === null && ((chome && digits) || sk.startsWith("n番地"))) {
    const q = search(P("RUN"), region);
    if (q) t = q.index;
    else if (chome) return [s, e, "town"];
  }
  if (t === null) return null;
  const q = search(P("STREET_BEFORE"), region.slice(0, t));
  return [a + (q ? q.index : t), e, "town"];
}
