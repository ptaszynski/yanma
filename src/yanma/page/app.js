// Part of yanma. License: BSD-3-Clause.
//
// The page of the online demo and of the offline demo. In the mode "browser",
// the files in engine/ do the work, for one sentence of up to 1,000
// characters. In the mode "local", the program behind `yanma demo` does it.
import * as config from "./config.js";
import { EXAMPLES, TEXTS } from "./texts.js";

const LOCAL = config.MODE === "local";
const MAX = LOCAL ? 0 : 1000;
const TYPES = ["PERSON", "PUBLIC_PERSON", "USER", "ADDRESS", "URL", "EMAIL", "TEL", "BANK_ACCOUNT"];
const LINES = 200;                      // lines that the page shows at first
const ROWS = 200;                       // rows of the table

const $ = (id) => document.getElementById(id);
const make = (tag, props = {}, ...children) => {
  const x = Object.assign(document.createElement(tag), props);
  x.append(...children);
  return x;
};

let language = "en";
let T = TEXTS.en;
let result = null;                      // see show()
let shown = LINES;
let busy = false;
let status = null;                      // [function of T, is it an error?]
let lastFile = null;
const keep = new Set();                 // types that stay in the text

// ---------------------------------------------------------------------------
// The program
// ---------------------------------------------------------------------------

let engine = null;
let ready = false;

async function readPart(name) {
  const { unzip } = await import("./engine/dictionary.js");
  for (let i = 0; ; i++) {
    try {
      const answer = await fetch(config.DATA + name);
      if (!answer.ok) throw new Error(`${name}: ${answer.status}`);
      return await unzip(answer.body);
    } catch (e) {
      if (i === 2) throw e;
      await new Promise((go) => setTimeout(go, 400 * (i + 1)));
    }
  }
}

function getEngine() {
  engine ??= import("./engine/engine.js").then((m) => m.start(readPart));
  engine.then(() => { ready = true; }, () => { engine = null; });
  return engine;
}

/** The passages and the words of a text. */
async function analyze(text) {
  if (LOCAL) {
    const answer = await fetch("api/text", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text }),
    });
    if (!answer.ok) throw new Error(String(answer.status));
    const { spans, words } = await answer.json();
    return { spans, words };
  }
  if (!ready) tell((t) => t.starting);
  const program = await getEngine();
  const r = await program.analyze(text, (n, all) => tell((t) => t.parts(n, all)));
  return {
    spans: r.spans.map((x) => [x.start, x.end, x.type, x.reason]),
    words: r.words.map((x) => [x.start, x.end, x.kind, x.probability]),
  };
}

// ---------------------------------------------------------------------------
// Text
// ---------------------------------------------------------------------------

const length = (text) => {
  let n = text.length;
  for (const m of text.matchAll(/[\uD800-\uDBFF][\uDC00-\uDFFF]/g)) n -= m.length;
  return n;
};

/** Cuts a text by the positions of its characters. The positions of the
 *  program count characters, but strings in JavaScript count units of 16
 *  bits. */
function cutter(text) {
  if (length(text) === text.length) return (a, b) => text.slice(a, b);
  const chars = Array.from(text);
  return (a, b) => chars.slice(a, b).join("");
}

/** The first sentence of a text. A sentence ends at a line break or at 。!?
 *  outside of brackets, when more words follow. */
function firstSentence(text) {
  const trimmed = text.replace(/^\s+/, "");
  const line = trimmed.split(/[\r\n\u2028\u2029]/, 1)[0];
  let depth = 0;
  for (let i = 0; i < line.length; i++) {
    const c = line[i];
    if ("「『(（【[［".includes(c)) depth++;
    else if ("」』)）】]］".includes(c)) depth = Math.max(0, depth - 1);
    else if (depth === 0 && ("。｡".includes(c) ? !line.startsWith("娘", i - 1)
      : "!?！？".includes(c) && /[^\x00-\x7F]/.test(line[i - 1] ?? ""))) {
      const end = /^[。｡!?！？…♪☆★♡♥~〜～ー\-」』)）】\]］\s]*/.exec(line.slice(i))[0].length + i;
      if (/[\p{L}\p{N}]{2}/u.test(line.slice(end))) return line.slice(0, end).trimEnd();
      i = end - 1;
    }
  }
  return line.trimEnd();
}

/** A text as lines, each with its passages. */
function linesOf(text, spans) {
  const cut = cutter(text);
  const out = [];
  let k = 0;
  let at = 0;
  for (const line of text.split("\n")) {
    const end = at + length(line);
    const mine = [];
    for (; k < spans.length && spans[k][0] < end; k++) {
      const [s, e, type, reason] = spans[k];
      mine.push([s - at, e - at, type, reason]);
    }
    out.push({ text: line, spans: mine });
    at = end + 1;
  }
  return { lines: out, cut };
}

/** The complete text with placeholders. */
function maskedText({ text, spans }) {
  const cut = cutter(text);
  const out = [];
  let pos = 0;
  for (const [s, e, type] of spans) {
    if (keep.has(type)) continue;
    out.push(cut(pos, s), `[[${type}]]`);
    pos = e;
  }
  out.push(cut(pos, undefined));
  return out.join("");
}

// ---------------------------------------------------------------------------
// The page
// ---------------------------------------------------------------------------

function tell(text, bad = false) {
  status = text && [text, bad];
  $("status").textContent = text ? text(T) : "";
  $("status").classList.toggle("bad", bad);
}

function reasonOf(type, reason) {
  return T.reasons[`${type} ${reason}`] ?? reason;
}

function renderLine({ text, spans }, masked) {
  const cut = cutter(text);
  const line = make("div");
  let pos = 0;
  for (const [s, e, type, reason] of spans) {
    if (keep.has(type)) continue;
    line.append(cut(pos, s), make("mark", {
      className: type, textContent: masked ? `[[${type}]]` : cut(s, e),
      title: masked ? T.kinds[type] : `${T.kinds[type]}: ${reasonOf(type, reason)}`,
    }));
    pos = e;
  }
  line.append(cut(pos, undefined));
  return line;
}

function render() {
  $("result").hidden = !result;
  if (!result) return;
  const { lines, all } = result;
  const some = lines.slice(0, shown);
  $("masked").replaceChildren(...some.map((x) => renderLine(x, true)));
  $("marked").replaceChildren(...some.map((x) => renderLine(x, false)));
  $("more").hidden = lines.length <= shown;
  $("more").textContent = T.more(Math.min(LINES, lines.length - shown));

  const total = result.counts
    ? TYPES.reduce((n, x) => n + (result.counts[x] ?? 0), 0)
    : result.spans.filter((x) => !keep.has(x[2])).length;
  $("numbers").textContent = total ? T.numbers(total, all) : "";
  const rows = [];
  for (const x of lines) {
    const cut = cutter(x.text);
    for (const [s, e, type, reason] of x.spans) {
      if (keep.has(type) || rows.length === ROWS) continue;
      rows.push(make("tr", {},
        make("td", { lang: "ja", textContent: cut(s, e) }),
        make("td", {}, make("span", { className: `tag ${type}`, textContent: T.kinds[type] })),
        make("td", { textContent: reasonOf(type, reason) })));
    }
    if (rows.length === ROWS) break;
  }
  $("table").hidden = !rows.length;
  $("table").tBodies[0].replaceChildren(...rows);

  const notes = [];
  if (!total) notes.push(T.none);
  if (result.cutOff) notes.push(T.oneSentence);
  if (result.file && result.all > lines.length) notes.push(T.firstLines(lines.length));
  if (total > rows.length) notes.push(T.rows(rows.length, total));
  $("note").textContent = notes.join(" ");
  $("note").hidden = !notes.length;
  $("copy").hidden = Boolean(result.file);
  $("download").hidden = !LOCAL;

  $("reading").hidden = !result.words?.length;
  if (result.words?.length) {
    const cut = cutter(result.text);
    $("words").replaceChildren(...result.words
      .filter(([s, e]) => cut(s, e).trim())
      .map(([s, e, kind, p]) => {
        const bar = make("span");
        bar.style.width = `${Math.round(100 * p)}%`;
        return make("div", { className: "word" },
          make("b", { textContent: cut(s, e) }),
          make("small", { textContent: T.classes[kind] ?? T.classes[kind[0]] ?? kind }),
          make("small", { textContent: `${Math.round(100 * p)}%` }),
          make("i", {}, bar));
      }));
  }
}

/** A new result: {text, spans, words, cutOff} for a text, or {file, lines,
 *  all, counts, address} for a file. */
function show(value) {
  shown = LINES;
  result = value;
  if (!value.file) {
    result.lines = linesOf(value.text, value.spans).lines;
    result.all = result.lines.length;
  }
  render();
  tell(null);
}

function translate() {
  T = TEXTS[language];
  document.documentElement.lang = language;
  document.title = T.title;
  for (const x of document.querySelectorAll("[data-t]")) x.textContent = T[x.dataset.t];
  if (LOCAL) {
    document.querySelector("label[for=input]").textContent = T.inputLocal;
    $("hint").textContent = T.hintLocal;
  }
  $("language").textContent = language === "en" ? "日本語" : "English";
  $("language").lang = language === "en" ? "ja" : "en";
  $("facts").replaceChildren(...(LOCAL ? T.factsLocal : T.facts).map((x) => make("li", { textContent: x })));
  $("examples").replaceChildren(...T.names.map((name, i) => make("button", {
    type: "button", textContent: name, onclick: () => { $("input").value = EXAMPLES[i]; count(); runText(); },
  })));
  $("types").replaceChildren(...TYPES.map((type) => make("label", {},
    make("input", {
      type: "checkbox", checked: !keep.has(type),
      onchange: (e) => {
        if (e.target.checked) keep.delete(type);
        else keep.add(type);
        if (result?.file && lastFile) runFile(lastFile);
        else render();
      },
    }),
    make("span", { className: `tag ${type}`, textContent: T.kinds[type] }))));
  $("version").textContent = `yanma ${config.VERSION}`;
  count();
  render();
  if (status) tell(...status);
}

function count() {
  const n = length($("input").value);
  $("count").textContent = T.count(n, MAX);
  const over = MAX > 0 && n > MAX;
  $("count").classList.toggle("over", over);
  $("run").disabled = busy || over;
  if (over) tell((t) => t.tooLong, true);
  else if (status?.[1]) tell(null);
}

async function work(task) {
  if (busy) return;
  busy = true;
  $("run").disabled = $("open").disabled = true;
  try {
    await task();
  } catch (e) {
    console.error(e);
    tell((t) => (LOCAL ? t.failedLocal : t.failed), true);
  } finally {
    busy = false;
    $("open").disabled = false;
    $("run").disabled = MAX > 0 && length($("input").value) > MAX;
  }
}

function runText() {
  const written = $("input").value;
  if (!written.trim() || (MAX && length(written) > MAX)) return Promise.resolve();
  return work(async () => {
    tell((t) => t.working);
    const text = LOCAL ? written.replace(/\r\n?/g, "\n") : firstSentence(written);
    const cutOff = !LOCAL && text.length < written.trim().length;
    show({ text, cutOff, ...await analyze(text) });
  });
}

function runFile(file) {
  lastFile = file;
  return work(async () => {
    tell((t) => t.sending);
    const query = new URLSearchParams({ name: file.name, keep: [...keep].join(",") });
    const answer = await fetch(`api/file?${query}`, { method: "POST", body: file });
    if (!answer.ok) throw new Error(String(answer.status));
    const reader = answer.body.pipeThrough(new TextDecoderStream()).getReader();
    let rest = "";
    let last = null;
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      const rows = (rest + value).split("\n");
      rest = rows.pop();
      for (const row of rows) {
        last = JSON.parse(row);
        const { lines, read, size } = last;
        if (read) tell((t) => t.progress(lines, size ? Math.round((100 * read) / size) : null));
      }
    }
    if (last?.error) {
      tell(() => last.error, true);
      return;
    }
    show({
      file: last.name, address: `api/result/${last.id}`, lines: last.lines, counts: last.counts,
      all: last.counts.lines ?? 0,
    });
    tell(() => file.name);
  });
}

function copyText() {
  navigator.clipboard.writeText(maskedText(result)).then(() => {
    $("copy").textContent = T.copied;
    setTimeout(() => { $("copy").textContent = T.copy; }, 1500);
  });
}

function download(event) {
  const link = $("download");
  if (result.file) {
    link.href = result.address;
    link.download = result.file;
    return;
  }
  const url = URL.createObjectURL(new Blob([maskedText(result)], { type: "text/plain" }));
  link.href = url;
  link.download = "masked.txt";
  setTimeout(() => { URL.revokeObjectURL(url); }, 10000);
  event.stopPropagation();
}

function begin() {
  try {
    language = localStorage.getItem("yanma-language") ?? "";
  } catch { language = ""; }
  if (!(language in TEXTS)) language = (navigator.language ?? "").startsWith("ja") ? "ja" : "en";
  if (LOCAL) {
    $("input").rows = 8;
    $("open").hidden = false;
    $("offline").hidden = true;
  }
  translate();

  $("language").onclick = () => {
    language = language === "en" ? "ja" : "en";
    try { localStorage.setItem("yanma-language", language); } catch { /* not allowed */ }
    translate();
  };
  $("form").onsubmit = (e) => { e.preventDefault(); runText(); };
  $("input").oninput = count;
  $("input").onkeydown = (e) => {
    if (e.key === "Enter" && !e.isComposing && e.keyCode !== 229 && (!LOCAL || e.ctrlKey || e.metaKey)) {
      e.preventDefault();
      runText();
    }
  };
  $("more").onclick = () => { shown += LINES; render(); };
  $("copy").onclick = copyText;
  $("download").onclick = download;
  if (LOCAL) {
    $("open").onclick = () => $("file").click();
    $("file").onchange = () => { if ($("file").files[0]) runFile($("file").files[0]); $("file").value = ""; };
    const form = $("form");
    form.ondragover = (e) => { e.preventDefault(); form.classList.add("drop"); };
    form.ondragleave = () => form.classList.remove("drop");
    form.ondrop = (e) => {
      e.preventDefault();
      form.classList.remove("drop");
      if (e.dataTransfer.files[0]) runFile(e.dataTransfer.files[0]);
    };
  }
  if (!LOCAL && !("DecompressionStream" in window)) {
    tell((t) => t.old, true);
    $("run").disabled = true;
    return;
  }
  [$("input").value] = EXAMPLES;
  count();
  runText();
}

begin();
