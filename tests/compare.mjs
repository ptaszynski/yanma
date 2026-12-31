// Compares the engine of the online demo with results of the Python package.
//
//     node compare.mjs SITE EXPECTED.jsonl
//
// SITE is the output of demo/build.py. Every line of the file has a text, its
// passages and its words (see test_demo.py). Prints the number of lines and
// the largest difference of a probability, or the lines that differ.
import fs from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";
import zlib from "node:zlib";

const [site, file] = process.argv.slice(2);
const load = (name) => import(pathToFileURL(path.resolve(site, name)));
const { DATA } = await load("config.js");
const { start } = await load("engine/engine.js");
const engine = await start(async (name) => {
  const b = zlib.gunzipSync(fs.readFileSync(path.join(site, DATA, name)));
  return new Uint8Array(b.buffer.slice(b.byteOffset, b.byteOffset + b.length));
});

let lines = 0, wrong = 0, most = 0;
for (const line of fs.readFileSync(file, "utf8").split("\n")) {
  if (!line) continue;
  const [text, spans, words] = JSON.parse(line);
  const got = await engine.analyze(text);
  const want = JSON.stringify([spans, words.map((x) => x.slice(0, 3))]);
  const have = JSON.stringify([
    got.spans.map((x) => [x.start, x.end, x.type, x.reason]),
    got.words.map((x) => [x.start, x.end, x.kind])]);
  lines++;
  if (want !== have) {
    if (++wrong <= 5) {
      console.log(JSON.stringify(text) + "\n  Python     " + want +
        "\n  JavaScript " + have);
    }
    continue;
  }
  words.forEach((x, i) => {
    most = Math.max(most, Math.abs(x[3] - got.words[i].probability));
  });
}
console.log(JSON.stringify({ lines, wrong, most }));
process.exitCode = wrong ? 1 : 0;
