// Part of yanma. License: BSD-3-Clause.
//
// The dictionary in parts. demo/build.py sorts the words and divides them into
// about 4,200 files. The page knows the first word of each file, so it loads
// only the files in which a word of the sentence can be.

const ARRAYS = {
  int16: Int16Array, uint8: Uint8Array, uint16: Uint16Array, uint32: Uint32Array,
  float32: Float32Array,
};
const decoder = new TextDecoder("utf-8", { ignoreBOM: true });
export const decode = (bytes) => decoder.decode(bytes);

/** The content of a file that is compressed with gzip. */
export async function unzip(stream) {
  const plain = stream.pipeThrough(new DecompressionStream("gzip"));
  return new Uint8Array(await new Response(plain).arrayBuffer());
}

/** The description and the arrays of a file that pack() in build.py wrote. */
export function unpack(bytes) {
  const size = new DataView(bytes.buffer, bytes.byteOffset).getUint32(0, true);
  const head = JSON.parse(decode(bytes.subarray(4, 4 + size)));
  const out = { ...head };
  for (const [name, [kind, at, length]] of Object.entries(head.arrays)) {
    const from = 4 + size + at;
    const part = bytes.slice(from, from + length);
    out[name] = kind === "text" ? part : new ARRAYS[kind](part.buffer);
  }
  return out;
}

/** One file with words, see part() in build.py. */
class Part {
  constructor(bytes, scale) {
    const head = new DataView(bytes.buffer, bytes.byteOffset, 16);
    const [words, entries, rows, text] = [0, 4, 8, 12].map((i) => head.getUint32(i, true));
    let at = 16;
    const take = (Type, n) => {
      const size = n * Type.BYTES_PER_ELEMENT;
      at += size;
      return new Type(bytes.slice(at - size, at).buffer);
    };
    const shared = take(Uint8Array, words);
    const count = take(Uint8Array, words);
    const rest = decode(take(Uint8Array, text)).split("\n");
    this.left = take(Uint16Array, entries);
    this.right = take(Uint16Array, entries);
    this.cost = take(Int16Array, entries);
    this.kind = take(Uint8Array, entries);
    this.fine = take(Uint16Array, entries);
    this.which = take(Uint16Array, entries);
    this.values = take(Int16Array, 10 * rows);
    this.rows = rows;
    this.scale = scale;
    this.words = new Map();
    let word = "";
    let first = 0;
    for (let i = 0; i < words; i++) {
      word = word.slice(0, shared[i]) + rest[i];
      this.words.set(word, [first, first + count[i]]);
      first += count[i];
    }
  }

  /** The entries of a word: its contexts, its cost, its classes, and the
   *  weights of its signs. */
  entries(word) {
    const place = this.words.get(word);
    if (!place) return [];
    const out = [];
    for (let i = place[0]; i < place[1]; i++) {
      const row = new Float32Array(10);
      for (let k = 0; k < 10; k++) {
        row[k] = this.values[k * this.rows + this.which[i]] / this.scale;
      }
      out.push({
        size: word.length, left: this.left[i], right: this.right[i], cost: this.cost[i],
        kind: this.kind[i], fine: this.fine[i], row,
      });
    }
    return out;
  }
}

export class Dictionary {
  /** `read` returns the content of a file of the data. */
  constructor(base, common, read) {
    this.read = read;
    this.scale = base.scale;
    this.heads = decode(base.heads).split("\n");
    this.ones = new Part(base.ones, this.scale);
    this.parts = new Map();
    for (const k of common.parts) this.parts.set(k, new Part(common[k], this.scale));
  }

  /** The number of the part in which a word would be, or -1. */
  place(word) {
    let a = 0;
    let b = this.heads.length;
    while (a < b) {
      const m = (a + b) >> 1;
      if (this.heads[m] <= word) a = m + 1;
      else b = m;
    }
    return a - 1;
  }

  /** The parts that can have words which begin at this position. */
  places(text, i) {
    const last = this.place(text.slice(i));
    const out = [];
    for (let n = 2; n <= text.length - i; n++) {
      const k = this.place(text.slice(i, i + n));
      if (k >= 0 && out.at(-1) !== k) out.push(k);
      if (k === last) break;
    }
    return out;
  }

  /** Loads all parts that a text needs. `tell` receives the number of parts that
   *  are there and of all parts. */
  async load(text, tell = () => {}) {
    const need = new Set();
    for (let i = 0; i < text.length; i++) {
      for (const k of this.places(text, i)) if (!this.parts.has(k)) need.add(k);
    }
    const waiting = [...need];
    let done = 0;
    if (waiting.length) tell(0, need.size);
    const work = async () => {
      while (waiting.length) {
        const k = waiting.pop();
        const name = "words/" + String(k).padStart(4, "0") + ".bin";
        this.parts.set(k, new Part(await this.read(name), this.scale));
        tell(++done, need.size);
      }
    };
    await Promise.all(Array.from({ length: 24 }, work));
  }

  /** All entries whose word stands at this position, from the shortest word to
   *  the longest one. */
  at(text, i) {
    const out = this.ones.entries(text[i]);
    const longest = Math.min(text.length, i + 255);
    const places = this.places(text, i);
    for (let e = i + 2; e <= longest; e++) {
      const word = text.slice(i, e);
      for (const k of places) out.push(...this.parts.get(k).entries(word));
    }
    return out;
  }
}
