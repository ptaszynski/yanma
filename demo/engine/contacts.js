// Part of yanma. License: BSD-3-Clause.
//
// The first step in JavaScript: web addresses, e-mail addresses, telephone
// numbers and numbers of bank accounts. The functions have the names and the
// order of those in yanma/contacts.py, which also explains the rules.
// tests/test_demo.py compares the results of both versions.
import {
  count, find, group, isLetterOrDigit, match, matchedGroup, matches, pattern, same, search,
  span, strip, translate,
} from "./text.js";
import { TABLES } from "./rules.js";

const P = (name) => pattern("contacts." + name);

// --------------------------------------------------------------------------
// Maps of characters, used for matching only
// --------------------------------------------------------------------------

const FW_MAP = new Map([["\u3000", " "], ["\u00a0", " "], ["\ufe6b", "@"]]);
for (let c = 0xff01; c < 0xff5f; c++) {
  FW_MAP.set(String.fromCharCode(c), String.fromCharCode(c - 0xfee0));
}
const DASH_MAP = new Map(FW_MAP);
for (const c of TABLES.DASHES) DASH_MAP.set(c, "-");

const REPLACED = TABLES.REPLACED;

// --------------------------------------------------------------------------
// Web addresses
// --------------------------------------------------------------------------

const FW_STOP = new Set(TABLES.FW_STOP);

function afterPrice(m, s) {
  const digits = match(P("LEADING_DIGITS"), m, s);
  if (digits && search(P("PRICE_BEFORE"), m, s - 2, s)) return digits.end;
  return s;
}

function urlEnd(orig, m, s, e) {
  const html = search(P("HTML_END"), m, s, e);
  if (html) e = html.end;
  for (let i = s; i < e; i++) {
    if (FW_STOP.has(orig[i]) ||
        (orig[i] === "？" && (i + 1 >= e || !isLetterOrDigit(m[i + 1])))) {
      e = i;
      break;
    }
  }
  while (e > s) {
    const part = m.slice(s, e);
    const k = search(P("KAO_OPEN"), part) || search(P("KAO_PAIR"), part) ||
      search(P("KAO_LETTERS"), part);
    if (k) {
      e = s + k.index;
      continue;
    }
    const ch = m[e - 1];
    if (".,;:!?'\"*~&$@#".includes(ch)) {
      e--;
      continue;
    }
    if (")]".includes(ch) && count(part, ch === ")" ? "(" : "[") < count(part, ch)) {
      e--;
      continue;
    }
    break;
  }
  return e;
}

function hasLetterOrDigit(m, s, e) {
  for (let i = s; i < e; i++) if (isLetterOrDigit(m[i])) return true;
  return false;
}

// --------------------------------------------------------------------------
// E-mail addresses
// --------------------------------------------------------------------------

const TLDS = new Set(TABLES._TLDS);

function emailEnd(m, s, e) {
  const at = find(m, "@", s, e);
  const www = search(P("WWW_AFTER"), m, at, e);
  if (www) return www.end;
  const last = search(P("_LAST_LABEL"), m, at, e);
  if (!last || TLDS.has(last[0].toLowerCase())) return e;
  const known = match(P("_GLUED"), m, last.index, e);
  return known ? known.end : e;
}

function plainEmails(m) {
  const out = [];
  let a = search(P("EMAIL_RE"), m);
  while (a) {
    const e = emailEnd(m, a.index, a.end);
    out.push([a.index, e]);
    a = match(P("EMAIL_NEXT_RE"), m, e) || search(P("EMAIL_RE"), m, e);
  }
  return out;
}

function emailStart(m, s) {
  const tel = match(P("TEL_BEFORE"), m, s);
  return tel ? tel.end : afterPrice(m, s);
}

// --------------------------------------------------------------------------
// Telephone numbers
// --------------------------------------------------------------------------

const MOBILE = new Set(TABLES.MOBILE);
const FREE = new Set(TABLES.FREE);
const TWO_DIGIT_AREA = new Set(TABLES.TWO_DIGIT_AREA);
const COUNTRY = TABLES.COUNTRY;
const LOCAL_SIZES = new Set(TABLES._LOCAL_SIZES.map(String));
const OTHER_SIZES = new Set(TABLES._OTHER_SIZES.map(String));
const HYPHENS = new Set(["-", "(", ")", ")-"]);

const justBefore = (rx, d, end) => search(rx, d, end - 2000, end);
const only = (kinds, set) => kinds.every((k) => set.has(k));
const sizesOf = (groups) => groups.map((g) => g.length);
const isOneOf = (sizes, list) => list.includes(String(sizes));

function sepKind(sep) {
  const s = sep.replaceAll(" ", "");
  return s ? (strip(s, "-") ? s : "-") : " ";
}

function joint(d, start, end, a, b) {
  const sep = d.slice(a, b);
  const mark = sep.replaceAll(" ", "");
  if (!sep || (sep.includes(" ") && (mark === "-" || mark === ".") &&
               find(d, " ", start, end) < 0) ||
      (mark.length > 1 && !strip(mark, "-") && find(d, "--", start, end) < 0)) {
    return null;
  }
  return sepKind(sep);
}

const mixed = (kinds) => same(kinds, [" ", "-"]) || same(kinds, ["-", " "]);

function sameStyle(kinds, opened) {
  if (kinds.length <= 1) {
    const k = kinds.length ? kinds[0] : "";
    return ["", "-", " ", ".", "・", "･", "/", "_", "*", ")", ")-", "("].includes(k);
  }
  if (new Set(kinds).size === 1) {
    return ["-", " ", ".", "・", "･", "/", "_", "*"].includes(kinds[0]);
  }
  if (mixed(kinds)) return true;
  if (["(", "-("].includes(kinds[0]) && [")", ")-"].includes(kinds[1])) {
    return kinds.slice(2).every((k) => k === "-");
  }
  if (opened && [")", ")-"].includes(kinds[0])) {
    return kinds.slice(1).every((k) => k === kinds[1]) && ["-", " ", "."].includes(kinds[1]);
  }
  return false;
}

function national(groups) {
  const g0 = groups[0];
  if (g0[0] !== "0" || g0.length > 11) return null;
  const digits = groups.join("");
  const n = digits.length;
  const sizes = sizesOf(groups);
  if (n === 11) {
    if (MOBILE.has(digits.slice(0, 3)) && isOneOf(sizes, ["3,4,4", "11", "3,8", "7,4"])) {
      return "mobile";
    }
    if (digits.slice(0, 4) === "0800" && isOneOf(sizes, ["4,3,4", "4,7", "7,4"])) return "free";
    return null;
  }
  if (n !== 10 || digits[1] === "0") return null;
  if (sizes.length < 3 && match(P("DATE_TIME"), digits)) return null;
  if (FREE.has(digits.slice(0, 4)) && (sizes[0] === 4 || same(sizes, [10]))) return "free";
  if (same(sizes, [2, 4, 4])) return TWO_DIGIT_AREA.has(g0) ? "landline" : null;
  if (isOneOf(sizes, ["3,3,4", "4,2,4", "5,1,4", "3,7", "4,6", "6,4", "10"])) return "landline";
  if (same(sizes, [2, 8]) && TWO_DIGIT_AREA.has(g0)) return "landline";
  return null;
}

function otherForm(groups) {
  const digits = groups.join("");
  if (digits[0] !== "0" || digits[1] === "0" || FREE.has(digits.slice(0, 4)) ||
      !OTHER_SIZES.has(String(sizesOf(groups))) || match(P("DATE_TIME"), digits) ||
      groups.slice(1).some((g) => MOBILE.has(g))) {
    return null;
  }
  return "other";
}

function country(digits) {
  for (const n of [3, 2, 1]) {
    const size = COUNTRY[digits.slice(0, n)];
    if (size !== undefined) {
      return (size[0] <= digits.length && digits.length <= size[1]) ||
        (digits.slice(n, n + 1) === "0" && digits.length - 1 === size[1]);
    }
  }
  return null;
}

function amount(d, groups, kinds, end, fits) {
  const sizes = sizesOf(groups);
  if (count(kinds.join(""), "/") > (fits ? 1 : 0) ||
      (kinds.includes(".") && sizes.length > 1 && sizes.slice(1).every((x) => x === 3))) {
    return true;
  }
  return !fits && (fits === false || Math.max(...sizes) <= 2 ||
    match(P("YEAR"), groups[0]) !== null || d.slice(end, end + 1) === ":" ||
    match(P("_COUNTER_AFTER"), d, end) !== null);
}

function international(groups, plus, cue = false) {
  const digits = groups.join("");
  if (digits.startsWith("81")) {
    let rest = digits.slice(2);
    if (groups[0] !== "81" && groups.length > 1) return null;
    if (rest.startsWith("0")) rest = rest.slice(1);
    if (!plus && groups.length - (groups[1] === "0" ? 1 : 0) !== 4) return null;
    if ((rest.length === 10 && ["90", "80", "70", "50"].includes(rest.slice(0, 2))) ||
        (rest.length === 9 && rest[0] !== "0")) {
      return "international";
    }
    return null;
  }
  if (plus && digits.length >= 9 && digits.length <= 15 && digits[0] !== "0" &&
      (groups.length > 1 || digits.length >= (cue ? 10 : 11))) {
    return "international";
  }
  return null;
}

const groupsOf = (run) => matches(P("GROUP_RE"), run[0])
  .map((g) => [g.index + run.index, g.end + run.index]);

function telephones(d) {
  const out = [];
  for (const run of matches(P("DIGIT_RUN_RE"), d)) {
    let groups = groupsOf(run);
    const ndig = groups.reduce((n, [a, b]) => n + b - a, 0);
    if (ndig < 5) continue;
    let hit = [];
    if (ndig >= 9) {
      const before = groups;
      groups = cutGroups(d, groups);
      hit = scan(d, groups, true);
      if (!hit.length) hit = scan(d, groups, false);
      if (hit.length && String(groups) !== String(before)) {
        const ends = new Set(before.map((g) => g[1]));
        hit = hit.map(([s, e, kind]) => [s, e, ends.has(e) ? kind : "cut"]);
      }
    }
    for (const [s, e, kind] of hit.length ? hit : afterCue(d, groups)) {
      out.push([s, e, kind]);
      d = d.slice(0, s) + "\0".repeat(e - s) + d.slice(e);
    }
  }
  return out;
}

function beforeLetters(d) {
  const out = [];
  for (const run of matches(P("DIGIT_RUN_RE"), d)) {
    const end = run.end;
    if (!isLetterOrDigit(d.slice(end, end + 1)) || !run[0].includes(" ")) continue;
    for (const [s, e, kind] of scan(d, groupsOf(run), true)) {
      if (e === end && d.slice(s, e).includes(" ")) out.push([s, e, kind]);
    }
  }
  return out;
}

function cutGroups(d, groups) {
  const out = groups.slice();
  const cue = justBefore(P("CUE_RE"), d, groups[0][0]) !== null;
  let i = 0;
  while (i < out.length) {
    if (out[i][1] - out[i][0] > 24) {
      i++;
      continue;
    }
    if (d[out[i][0]] !== "0") {
      const cut = cutWithCode(d, out, i) || cutBefore(d, out, i, cue);
      if (cut) {
        i = cut[0];
        out.splice(i, 1, [out[i][0], cut[1]], [cut[1], out[i][1]]);
      }
      i++;
      continue;
    }
    const hit = numberAt(d, out, i);
    if (hit) {
      const j = hit[3];
      i = j < out.length &&
        joint(d, hit[0], hit[1], out[j - 1][1], out[j][0]) === "-" ? i + 1 : j;
      continue;
    }
    const cut = cutAt(d, out, i, cue) || cutBefore(d, out, i, cue);
    if (!cut) {
      i++;
      continue;
    }
    const [j, at] = cut;
    out.splice(j, 1, [out[j][0], at], [at, out[j][1]]);
    i = j + 1;
  }
  return out;
}

function cuts(d, groups, i) {
  const out = [];
  const opened = groups[i][0] > 0 && d[groups[i][0] - 1] === "(";
  const first = d.slice(groups[i][0], groups[i][0] + 3);
  for (const k of [3, 2, 1]) {
    const j = i + k - 1;
    if (j >= groups.length) continue;
    const [a, b] = groups[j];
    const head = groups.slice(i, j).map(([x, y]) => d.slice(x, y));
    const kinds = [];
    for (let x = i; x < j; x++) kinds.push(sepKind(d.slice(groups[x][1], groups[x + 1][0])));
    if (!sameStyle(kinds, opened)) continue;
    const used = head.reduce((n, x) => n + x.length, 0);
    for (const total of MOBILE.has(first) ? [11, 10] : [10, 11]) {
      const at = a + total - used;
      if (a + 3 <= at && at < b && national([...head, d.slice(a, at)]) !== null) {
        out.push([j, at, k === 3 && only(kinds, HYPHENS)]);
      }
    }
  }
  return out;
}

function cutAt(d, groups, i, cue) {
  for (let [j, at, hyphens] of cuts(d, groups, i)) {
    const b = groups[j][1];
    if ((b - at <= 2 && match(P("TIME_AFTER"), d, at)) ||
        (b - at <= 4 && match(P("DATE_AFTER"), d, at))) {
      return [j, at];
    }
    if (!cue && same(groups.slice(i, j).map(([x, y]) => y - x), [5, 1])) hyphens = false;
    const rest = [[at, b], ...groups.slice(j + 1, j + 6)];
    if (d[at] === "0" && (numberAt(d, rest, 0) !== null ||
                          cuts(d, rest, 0).some(([, , x]) => x || hyphens || cue))) {
      return [j, at];
    }
    if (!hyphens || (b - at > 4 && !MOBILE.has(d.slice(...groups[i])))) continue;
    const joined = [];
    for (let x = j; x < Math.min(j + 2, groups.length - 1); x++) {
      if (joint(d, groups[i][0], at, groups[x][1], groups[x + 1][0]) === "-") joined.push(x);
    }
    if (b - at === 1 || !joined.includes(j) ||
        (joined.length === 1 && b - at === 3 && groups[j + 1][1] - groups[j + 1][0] === 4)) {
      return [j, at];
    }
  }
  return null;
}

function cutWithCode(d, groups, i) {
  const first = groups[i][0];
  const plus = d.slice(Math.max(0, first - 2), first).includes("+");
  if ((!plus && d.slice(first, groups[i][1]) !== "81") || groups[i][1] - first > 15) return null;
  const head = [];
  for (let j = i; j < Math.min(i + 8, groups.length); j++) {
    const [a, b] = groups[j];
    const places = [a + 4, b, a + 3, a + 2];
    for (let x = a + 5; x < Math.min(b, a + 14); x++) places.push(x);
    for (const at of places) {
      if (at > b) continue;
      const digits = [...head, d.slice(a, at)];
      const number = digits.join("");
      if (international(digits, plus) === null || number.length > 13 ||
          (number.slice(0, 2) !== "81" && country(number) === false)) {
        continue;
      }
      if (at === b) return null;
      if ((b - at <= 2 && match(P("TIME_AFTER"), d, at)) ||
          (b - at <= 4 && match(P("DATE_AFTER"), d, at)) ||
          (d[at] === "0" &&
           numberAt(d, [[at, b], ...groups.slice(j + 1, j + 6)], 0) !== null)) {
        return [j, at];
      }
    }
    head.push(d.slice(a, b));
  }
  return null;
}

function cutBefore(d, groups, i, cue) {
  const [a, b] = groups[i];
  let at = a;
  for (;;) {
    at = find(d, "0", at + 1, Math.min(b - 1, a + 5));
    if (at < 0) return null;
    const rest = [[at, b], ...groups.slice(i + 1, i + 6)];
    const hit = numberAt(d, rest, 0);
    let kinds;
    if (hit === null) {
      if (cutAt(d, rest, 0, cue) === null) continue;
      kinds = ["-"];
    } else {
      const [, end, kind, j] = hit;
      kinds = hit[4];
      if (!["landline", "mobile", "free"].includes(kind) || !only(kinds, HYPHENS) ||
          (j < rest.length && d.slice(end, rest[j][0]) === "-")) {
        continue;
      }
    }
    if (search(P("ITEM_BEFORE"), d, at - 14, at)) return [i, at];
    let k = i;
    while (k && i - k < 3 && d.slice(groups[k - 1][1], groups[k][0]) === "-" &&
           groups[k - 1][1] - groups[k - 1][0] < 5) {
      k--;
    }
    const first = groups[k][0];
    if (d[first] !== "0" && !["+", "-"].includes(d.slice(Math.max(0, first - 1), first)) &&
        !isCode(d, first, kinds) &&
        ((i - k > 1 && kinds.length) || search(P("HOUSE_BEFORE"), d, first - 42, first))) {
      return [i, at];
    }
  }
}

function longAfterCue(d, groups) {
  let n = 0;
  let ndig = 0;
  for (const [a, b] of groups) {
    const gap = n ? d.slice(groups[n - 1][1], a) : "";
    if (gap.includes("/") || (ndig >= 9 && gap.includes(" "))) break;
    n++;
    ndig += b - a;
  }
  const start = groups[0][0];
  const end = groups[n - 1][1];
  const digits = groups.slice(0, n).map(([a, b]) => d.slice(a, b)).join("");
  const sizes = groups.slice(0, n).map(([a, b]) => b - a);
  if (!(ndig >= 9 && ndig <= 15) || n > 5 || match(P("DATE_TIME"), digits) ||
      (d[start] !== "0" && !same(sizes, [3, 3, 4])) ||
      match(P("_COUNTER_AFTER"), d, end) || d.slice(end, end + 1) === ":") {
    return 0;
  }
  return n;
}

function afterCue(d, groups) {
  if (!justBefore(P("CUE_RE"), d, groups[0][0])) return [];
  groups = groups.slice();
  const out = [];
  let i = 0;
  while (i < groups.length) {
    let found = 0;
    for (const k of [4, 3, 0, 2, 1]) {
      if (k === 0) {
        found = longAfterCue(d, groups.slice(i, i + 13));
        if (found) {
          let s = groups[i][0];
          const e = groups[i + found - 1][1];
          if (s && d[s - 1] === "(" && d.slice(s, e).includes(")")) s--;
          out.push([s, e, "after_cue_long"]);
          break;
        }
        continue;
      }
      let n = groups.length;
      if (i + k > n) continue;
      let gs = groups.slice(i, i + k);
      const sizes = gs.map(([a, b]) => b - a);
      const seps = [];
      for (let x = 0; x < k - 1; x++) seps.push(d.slice(gs[x][1], gs[x + 1][0]));
      const total = sizes.reduce((x, y) => x + y, 0);
      if (k > 2 && (!(total >= 9 && total <= 13) || Math.max(...sizes) > 5 ||
                    sizes.at(-1) < 3 || seps.some((x) => sepKind(x) !== "-") ||
                    (seps.at(-1) !== "-" && seps.includes("-")) ||
                    match(P("DATE_FIRST"), d, gs[0][0]))) {
        continue;
      }
      if (k === 2 && [5, 6].includes(sizes[1]) &&
          match(P("TIME_AFTER"), d, gs[1][0] + 4)) {
        const at = gs[1][0] + 4;
        groups.splice(i + 1, 1, [gs[1][0], at], [at, gs[1][1]]);
        gs = groups.slice(i, i + 2);
        sizes[1] = 4;
        n++;
      }
      if (k === 2 && (!LOCAL_SIZES.has(String(sizes)) || sepKind(seps[0]) !== "-" ||
                      match(P("TWO_TIMES"), d, gs[0][0], gs[1][1]))) {
        continue;
      }
      if (same(sizes, [3, 4]) && REPLACED.some((x) => d.slice(0, gs[0][0]).endsWith(x))) {
        continue;
      }
      if (k === 1 && !same(sizes, [7])) continue;
      const last = gs.at(-1);
      if (i + k < n && ["-", "."].includes(
        joint(d, gs[0][0], last[1], last[1], groups[i + k][0]))) {
        continue;
      }
      if (match(P("_COUNTER_AFTER"), d, last[1])) continue;
      out.push([gs[0][0], last[1], k < 3 ? "after_cue" : "after_cue_long"]);
      found = k;
      break;
    }
    if (!found) break;
    i += found;
  }
  return out;
}

function withCode(d, digits, kinds, plus, first, end, fitting) {
  const kind = international(digits, plus, true);
  if (kind === null) return null;
  const number = digits.join("");
  const home = number.startsWith("81");
  const fits = home || country(number);
  if (fitting && !fits) return null;
  const ks = kinds.filter((x) => !["(", ")", ")-", "-("].includes(x));
  const here = d.slice(first, end);
  const doubtful =
    (new Set(ks).size > 1 &&
     (new Set(ks.slice(1)).size > 1 || ![" ", "-", "."].includes(kinds[0]))) ||
    (kinds[0] === "." && kinds.some((k) => k === " " || k === "-") &&
     !same(sizesOf(digits), [1, 3, 3, 4])) ||
    kinds.join("").includes("*") ||
    / -[0-9]/.test(here) ||
    (d.slice(Math.max(0, first - 2), first) === "+(" &&
     (!kinds.length || kinds[0][0] !== ")")) ||
    (!plus && kinds.length > 0 && kinds.every((k) => k === ".")) ||
    (digits.length === 1 && number.length < 11) ||
    (!home && amount(d, digits, kinds, end, fits));
  if (doubtful && justBefore(P("CUE_RE"), d, first) === null &&
      !(plus && justBefore(P("CONTACT_RE"), d, first) !== null)) {
    return null;
  }
  return kind;
}

/** [start, end, kind, index of the next group, separators], or null. */
function numberAt(d, groups, i) {
  const first = groups[i][0];
  const plus = d.slice(Math.max(0, first - 1), first) === "+" ||
    d.slice(Math.max(0, first - 2), first) === "+(";
  const opened = first > 0 && d[first - 1] === "(";
  const lead = d.slice(first, groups[i][1]);
  if (!(plus || lead[0] === "0" || lead === "81")) return null;
  const order = [4, 3, 2, 1, 5].map((k) => [k, false]);
  if (lead[0] !== "0") order.unshift(...[8, 7, 6, 5, 4, 3, 2, 1].map((k) => [k, true]));
  for (const [k, fitting] of order) {
    const j = i + k;
    if (j > groups.length) continue;
    const gs = groups.slice(i, j);
    const digits = gs.map(([a, b]) => d.slice(a, b));
    let kinds = [];
    for (let x = 0; x < k - 1; x++) kinds.push(sepKind(d.slice(gs[x][1], gs[x + 1][0])));
    const last = gs[k - 1][1];
    let kind;
    if (lead[0] === "0") {
      kind = sameStyle(kinds, opened) ? national(digits) : null;
      if (kind === null && k === 3 && sameStyle(kinds, opened) && only(kinds, HYPHENS)) {
        kind = otherForm(digits);
        if (kind && match(P("LETTER_AFTER"), d, last) &&
            isLetterOrDigit(d.slice(Math.max(0, first - 1), first))) {
          kind = null;
        }
      }
    } else {
      kind = withCode(d, digits, kinds, plus, first, last, fitting);
    }
    if (kind === null || (k === 1 && ["0123456789", "0987654321"].includes(digits[0]))) continue;
    if (kinds[0] === " " && kinds.length > 1 && kinds.slice(1).every((x) => x === "-")) {
      kinds = kinds.slice(1);
    } else if (same(kinds, ["-", " "]) &&
               d.slice(Math.max(0, first - 2), first).includes("〒")) {
      continue;
    }
    let s = first;
    if (opened && kinds.length && [")", ")-"].includes(kinds[0])) s--;
    if (s > 0 && d[s - 1] === "+") {
      s--;
      const part = d.slice(s, last);
      if (s > 0 && d[s - 1] === "(" && count(part, ")") > count(part, "(")) s--;
    }
    return [s, last, kind, j, kinds];
  }
  return null;
}

function isCode(d, start, kinds) {
  let code = justBefore(P("CODE_BEFORE"), d, start);
  if (code === null && !kinds.length) code = justBefore(P("ORDER_BEFORE"), d, start);
  return code !== null && search(P("CUE_WORD"), d, code.index, start) === null;
}

function scan(d, groups, strict) {
  const out = [];
  const n = groups.length;
  let i = 0;
  let last = -1;
  while (i < n) {
    const hit = numberAt(d, groups, i);
    if (hit === null || isCode(d, groups[i][0], hit[4])) {
      i++;
      continue;
    }
    const [s, e, kind, j, kinds] = hit;
    let before = i ? joint(d, s, e, groups[i - 1][1], groups[i][0]) : null;
    const after = j < n ? joint(d, s, e, groups[j - 1][1], groups[j][0]) : null;
    if (before === "." && same(kinds, ["-", "-"]) && kind !== "other") before = null;
    const joined = [];
    for (const [sep, other] of [
      [before, last === i], [after, j < n && numberAt(d, groups, j) !== null]]) {
      if (sep === null) continue;
      if ("-.".includes(sep) || sep.at(-1) === "-") joined.push(sep);
      else if (kinds.includes(sep) && !(sep === " " && other)) joined.push(sep);
    }
    if (joined.length && (strict || !["mobile", "international"].includes(kind) ||
                          (!kinds.length && joined.includes(".")) || mixed(kinds))) {
      i++;
      continue;
    }
    out.push([s, e, kind]);
    i = last = j;
  }
  return out;
}

// --------------------------------------------------------------------------
// Bank accounts
// --------------------------------------------------------------------------

const AREA5 = new Set(TABLES.AREA5);

function accounts(d) {
  const out = [];
  for (const a of matches(P("POSTAL_ACCOUNT_RE"), d)) {
    const rx = P("POSTAL_ACCOUNT_RE");
    if (group(rx, a, 2).length >= 4 && AREA5.has(group(rx, a, 1)) &&
        justBefore(P("ACCOUNT_WORD_BEFORE"), d, a.index) === null) {
      out.push([a.index, a.end, "maybe"]);
      continue;
    }
    out.push([a.index, a.end, "postal"]);
  }
  if (search(P("ACCOUNT_FIRST"), d)) {
    const rx = P("ACCOUNT_RE");
    for (const a of matches(rx, d)) {
      const [s, e] = span(rx, a, matchedGroup(rx, a));
      if (match(P("_COUNTER_AFTER"), d, e) === null) out.push([s, e, "bank"]);
    }
  }
  return out;
}

// --------------------------------------------------------------------------
// One line
// --------------------------------------------------------------------------

/** The spans to replace in one line: [start, end, type, kind], sorted. */
export function findContacts(line) {
  if (!search(P("CAND_RE"), line)) return [];
  let [spans, waiting] = findOnce(line, true, false);
  let more = spans;
  while (more.length || waiting) {
    const rest = line.split("");
    for (const [s, e] of spans) rest.fill("\0", s, e);
    [more, waiting] = findOnce(rest.join(""), more.length > 0,
      spans.some((x) => x[2] === "EMAIL"));
    spans = spans.concat(more);
  }
  return spans.sort((a, b) => a[0] - b[0] || a[1] - b[1]);
}

function findOnce(line, wait, mail) {
  const m = translate(line, FW_MAP);
  const spans = [];
  let waiting = false;
  const used = new Uint8Array(line.length);
  const free = (s, e) => !used.subarray(s, e).includes(1);
  const add = (s, e, what, kind) => {
    if (free(s, e)) {
      used.fill(1, s, e);
      spans.push([s, e, what, kind]);
    }
  };

  const low = m.toLowerCase();
  if (low.includes("tp") || low.includes("xxp") || low.includes("www")) {
    let pos = 0;
    for (;;) {
      const a = search(P("SCHEME_RE"), m, pos);
      if (!a) break;
      const s = a.index;
      const b = a.end;
      const body = match(P("BODY_RE"), m, b);
      let e = body ? urlEnd(line, m, b, body.end) : b;
      let kind = "wW".includes(m[s]) ? "www" : "scheme";
      if (!hasLetterOrDigit(m, b, e)) {
        const idn = kind === "scheme" ? match(P("IDN_RE"), m, b) : null;
        if (!idn) {
          pos = Math.max(b, s + 1);
          continue;
        }
        e = m[idn.end - 1] !== "/" ? urlEnd(line, m, b, idn.end) : idn.end;
        kind = "idn";
      } else if (e === body.end && e < m.length && m.charCodeAt(e) > 0x7f &&
                 !m.slice(b, e).includes(".")) {
        const idn = match(P("IDN_RE"), m, b);
        if (idn) {
          e = idn.end;
          kind = "idn";
        }
      }
      add(s, e, "URL", kind);
      pos = e;
    }
  }
  const d = translate(line, DASH_MAP);
  if (search(P("BEFORE_LETTER"), d)) {
    for (const [s, e, kind] of beforeLetters(d)) add(s, e, "TEL", kind);
  }
  if (m.includes("@")) {
    for (const [name, kind] of [
      [null, "plain"], ["EMAIL_SPACE_RE", "spaces"], ["EMAIL_COMMA_RE", "commas"],
      ["EMAIL_PROVIDER_RE", "provider"], ["EMAIL_MARKS_RE", "marks"]]) {
      const found = name === null ? plainEmails(m)
        : matches(P(name), m).map((a) => [a.index, a.end]);
      for (let [s, e] of found) {
        while (".%+".includes(m[s])) s++;
        add(emailStart(m, s), e, "EMAIL", kind);
      }
    }
    const rx = P("EMAIL_NAME_RE");
    for (const a of matches(rx, m)) {
      const name = group(rx, a, 1);
      if (!/^[0-9]+$/.test(name.slice(0, name.indexOf("@")))) {
        add(...span(rx, a, 1), "EMAIL", "name");
      }
    }
  }
  if (low.includes("a") || m.includes("@") || m.includes("っと") || m.includes("ット") ||
      m.includes("ｯﾄ")) {
    for (const a of matches(P("EMAIL_WORD_RE"), m)) add(a.index, a.end, "EMAIL", "word");
  }
  const dot = m.includes(".");
  if (dot) {
    let a = search(P("EMAIL_SYMBOL_RE"), m);
    while (a) {
      add(a.index, a.end, "EMAIL", "symbol");
      a = match(P("EMAIL_SYMBOL_NEXT_RE"), m, a.end) || search(P("EMAIL_SYMBOL_RE"), m, a.end);
    }
  }
  if ((dot || low.includes("at")) && (mail || search(P("MAIL_CUE"), m))) {
    for (const [name, kind] of [
      ["EMAIL_SYMBOL_CUE_RE", "symbol"], ["EMAIL_SPACED_AT_RE", "word"]]) {
      for (const x of matches(P(name), m)) add(x.index, x.end, "EMAIL", kind);
    }
  }
  if (dot) {
    for (const x of matches(P("BARE_RE"), m)) {
      const s = afterPrice(m, x.index);
      const e = urlEnd(line, m, s, x.end);
      if (e <= s || search(P("NOT_A_HOST"), m, s, e)) continue;
      if (wait && m.slice(Math.max(0, s - 3), s).includes("@") && free(s, e) &&
          justBefore(P("NAME_BEFORE"), m, s)) {
        waiting = true;
        continue;
      }
      add(s, e, "URL", "host");
    }
  }
  const maybe = [];
  for (const [s, e, kind] of accounts(d)) {
    if (kind === "maybe") maybe.push([s, e]);
    else add(s, e, "BANK_ACCOUNT", kind);
  }
  for (const [s, e, kind] of telephones(d)) add(s, e, "TEL", kind);
  for (const [s, e] of maybe) add(s, e, "BANK_ACCOUNT", "postal");
  return [spans, waiting];
}
