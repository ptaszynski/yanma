// Tests the page of the online demo and of the offline demo in real browsers.
//
//     node tests/page.mjs SITE EXPECTED.jsonl [chromium] [firefox] [webkit]
//
// SITE is the output of demo/build.py. EXPECTED.jsonl is a file that
// test_demo.py writes when the variable YANMA_TEST_FILE has its name. The
// script needs the npm package playwright with its browsers, the installed
// package yanma, and the complete dictionary.
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import fs from "node:fs";
import http from "node:http";
import { createRequire } from "node:module";
import path from "node:path";

const playwright = createRequire(import.meta.url)("playwright");
const [site, expected, ...some] = process.argv.slice(2);
const KINDS = { ".html": "text/html", ".css": "text/css", ".js": "text/javascript", ".svg": "image/svg+xml" };
const FIRST = "昨日は[[PERSON]]ちゃんと渋谷で映画を見てきました♪";

/** A server for the folder of the online demo, at /yanma/ as on GitHub. */
function serve() {
  const server = http.createServer((ask, answer) => {
    const name = decodeURIComponent(ask.url.split("?")[0]).replace(/^\/yanma\//, "") || "index.html";
    fs.readFile(path.join(site, path.normalize("/" + name)), (error, data) => {
      answer.writeHead(error ? 404 : 200, { "Content-Type": KINDS[path.extname(name)] ?? "application/octet-stream" });
      answer.end(error ? "" : data);
    });
  });
  return new Promise((go) => {
    server.listen(0, "127.0.0.1", () => go([`http://127.0.0.1:${server.address().port}/yanma/`, server]));
  });
}

/** The offline demo: `yanma demo` with any free port. */
function offlineDemo() {
  const demo = spawn(process.env.PYTHON ?? "python", ["-m", "yanma", "demo", "--no-browser", "--port", "0"]);
  return new Promise((go, stop) => {
    let text = "";
    demo.stderr.on("data", (x) => {
      text += x;
      const address = /http:\S+/.exec(text);
      if (address) go([address[0], demo]);
    });
    demo.on("exit", () => stop(new Error(text)));
  });
}

const text = (page, id) => page.evaluate((x) => document.getElementById(x).innerText, id);

/** A page with a list of its errors and of its requests to other servers. */
async function open(browser, address, options) {
  const context = await browser.newContext({ locale: "en-US", viewport: { width: 1100, height: 900 }, ...options });
  const page = await context.newPage();
  const log = [];
  page.on("console", (m) => { if (m.type() === "error") log.push(m.text()); });
  page.on("pageerror", (e) => log.push(e.message));
  page.on("request", (r) => { if (!r.url().startsWith(address) && !r.url().startsWith("blob:")) log.push(r.url()); });
  await page.goto(address);
  await page.waitForFunction((x) => document.getElementById("masked").innerText === x, FIRST);
  return { page, log, context };
}

async function mask(page, input, output) {
  await page.fill("#input", input);
  await page.click("#run");
  await page.waitForFunction((x) => document.getElementById("masked").innerText === x, output);
}

async function online(browser, address) {
  const { page, log, context } = await open(browser, address);
  await mask(page, "田中さんが来た。佐藤さんも来た。", "[[PERSON]]さんが来た。");
  assert.match(await text(page, "note"), /only the first one/);
  await mask(page, "電話は090-0000-0000です", "電話は[[TEL]]です");
  assert.equal(await text(page, "note"), "");
  assert.equal(await page.locator("#table tbody tr").count(), 1);
  assert.ok(await page.locator("#words .word").count() > 3 || !(await page.locator("#reading").evaluate((x) => x.open)));

  // 1,000 characters are allowed, and 1,001 are too many
  const long = "田中さんと".repeat(199) + "会ったよ。";
  assert.equal(long.length, 1000);
  await mask(page, long, "[[PERSON]]さんと".repeat(199) + "会ったよ。");
  await page.fill("#input", long + "😀");
  assert.equal(await text(page, "count"), "1,001 / 1,000");
  assert.match(await text(page, "status"), /at most 1,000 characters/);
  assert.ok(await page.locator("#run").isDisabled());

  // a type that stays in the text, and the other language
  await page.click("#examples button:nth-child(3)");
  await page.waitForFunction(() => document.getElementById("masked").innerText.startsWith("[[PUBLIC_PERSON]]"));
  await page.click("#options summary");
  await page.locator("#types input").nth(1).uncheck();
  assert.match(await text(page, "masked"), /^夏目漱石の.*\[\[PERSON\]\]先生/);
  await page.click("#language");
  assert.equal(await text(page, "run"), "置き換える");
  assert.equal(await page.getAttribute("html", "lang"), "ja");

  // the same results as the Python package
  const rows = fs.readFileSync(expected, "utf8").trim().split("\n").map((x) => JSON.parse(x));
  const wrong = await page.evaluate(async (all) => {
    const { DATA } = await import("./config.js");
    const { start } = await import("./engine/engine.js");
    const { unzip } = await import("./engine/dictionary.js");
    const engine = await start(async (name) => unzip((await fetch(DATA + name)).body));
    const out = [];
    for (const [line, spans, words] of all) {
      const got = await engine.analyze(line);
      const have = JSON.stringify([got.spans.map((x) => [x.start, x.end, x.type, x.reason]),
        got.words.map((x) => [x.start, x.end, x.kind])]);
      if (have !== JSON.stringify([spans, words.map((x) => x.slice(0, 3))])) out.push([line, have]);
    }
    return out;
  }, rows);
  assert.deepEqual(wrong.slice(0, 5), []);
  assert.deepEqual(log, []);
  await context.close();

  // a telephone in Japanese, and a part of the dictionary that cannot be loaded
  const phone = await open(browser, address, { locale: "ja-JP", viewport: { width: 360, height: 740 } });
  assert.equal(await text(phone.page, "run"), "置き換える");
  assert.ok(await phone.page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  await phone.page.route("**/words/**", (x) => x.abort());
  await phone.page.fill("#input", "鈴木さんは札幌で寿司を食べた");
  await phone.page.click("#run");
  await phone.page.waitForSelector("#status.bad");
  await phone.page.unroute("**/words/**");
  await phone.page.click("#run");
  await phone.page.waitForFunction(() => document.getElementById("masked").innerText.startsWith("[[PERSON]]さんは札幌"));
  await phone.context.close();
  return rows.length;
}

async function offline(browser, address) {
  const { page, log, context } = await open(browser, address, { acceptDownloads: true });
  await mask(page, "田中さんが来た。\n佐藤さんも来た。", "[[PERSON]]さんが来た。\n[[PERSON]]さんも来た。");
  await mask(page, "田中さんと".repeat(1000), "[[PERSON]]さんと".repeat(1000));
  const lines = Array.from({ length: 5000 }, (_, i) => `${i} 鈴木さんの電話は090-0000-0000です。\n`);
  await page.setInputFiles("#file", { name: "blog.txt", mimeType: "text/plain", buffer: Buffer.from(lines.join("")) });
  await page.waitForFunction(() => /first 200 lines/.test(document.getElementById("note").innerText));
  assert.match(await text(page, "numbers"), /10,000 passages in 5,000 lines/);
  const [file] = await Promise.all([page.waitForEvent("download"), page.click("#download")]);
  assert.equal(file.suggestedFilename(), "blog.masked.txt");
  assert.equal(fs.readFileSync(await file.path(), "utf8"),
    lines.join("").replaceAll("鈴木", "[[PERSON]]").replaceAll("090-0000-0000", "[[TEL]]"));
  assert.deepEqual(log, []);
  await context.close();
}

const [address, server] = await serve();
const [local, demo] = await offlineDemo();
try {
  await Promise.all((some.length ? some : ["chromium", "firefox", "webkit"]).map(async (name) => {
    const browser = await playwright[name].launch();
    const t = Date.now();
    const lines = await online(browser, address);
    await offline(browser, local);
    console.log(`${name} ${browser.version()}: ${lines} lines, ${((Date.now() - t) / 1000).toFixed(1)} s`);
    await browser.close();
  }));
} finally {
  demo.removeAllListeners("exit");
  demo.kill();
  server.close();
}
process.exit();
