import { BytePairEncodingCore, type RawBytePairRanks } from 'gpt-tokenizer/esm/BytePairEncodingCore'
import type { Inspection } from './types'
import { CL100K_TOKEN_SPLIT_REGEX, O200K_TOKEN_SPLIT_REGEX, R50K_TOKEN_SPLIT_REGEX } from 'gpt-tokenizer/esm/encodingParams/constants'

export interface Tokenizer {
  count(text: string): number
  split(text: string, limit: number): string[]
  inspect(text: string, limit: number): Inspection
}

/** Half of an emoji has no UTF-8 form; Python's tiktoken also reads it as U+FFFD. Keeps the length. */
export const wellFormed = (text: string) => text.replace(/\p{Surrogate}/gu, '\uFFFD')

const utf8Size = (codePoint: number) => (codePoint < 0x80 ? 1 : codePoint < 0x800 ? 2 : codePoint < 0x10000 ? 3 : 4)

function utf8Length(text: string) {
  let size = 0
  for (const c of text) size += utf8Size(c.codePointAt(0)!)
  return size
}

/**
 * Where each token ends in `text`, given token sizes in bytes. A token that stops inside a character is joined
 * with the next ones up to the end of that character, so `limit` can be passed by a token or two.
 */
function boundaries(text: string, tokenSizes: Iterable<number>, limit: number) {
  const ends: { end: number; tokens: number }[] = []
  if (!(limit > 0)) return ends
  let at = 0
  let bytes = 0
  let tokens = 0
  for (const size of tokenSizes) {
    tokens++
    bytes += size
    while (bytes > 0 && at < text.length) {
      const codePoint = text.codePointAt(at)!
      if (utf8Size(codePoint) > bytes) break
      bytes -= utf8Size(codePoint)
      at += codePoint > 0xffff ? 2 : 1
    }
    if (bytes > 0) continue
    ends.push({ end: at, tokens })
    if (tokens >= limit) break
  }
  return ends
}

/** Pairs the pieces of `split` with the ids behind them: `counts` says how many tokens each piece took. */
function inspection(ids: number[], ends: { end: number; tokens: number }[], cut: (from: number, to: number) => string, ms: number): Inspection {
  let start = 0
  let first = 0
  const pieces = ends.map(({ end, tokens }) => {
    const piece = { text: cut(start, end), ids: ids.slice(first, tokens) }
    start = end
    first = tokens
    return piece
  })
  return { pieces, total: ids.length, ms }
}

/** tiktoken-style byte pair encoding. No special tokens are registered, so "<|endoftext|>" is ordinary text. */
function bytePair(ranks: RawBytePairRanks, pattern: RegExp): Tokenizer {
  const core = new BytePairEncodingCore({ bytePairRankDecoder: ranks, tokenSplitRegex: pattern })
  const sizeOf = (token: number) => {
    const value = ranks[token]
    return typeof value === 'string' ? utf8Length(value) : value.length
  }
  function* sizes(text: string) {
    for (const tokens of core.encodeNativeGenerator(text)) for (const token of tokens) yield sizeOf(token)
  }
  return {
    count: (text) => core.countNative(wellFormed(text)),
    split(text, limit) {
      let start = 0
      return boundaries(wellFormed(text), sizes(wellFormed(text)), limit).map(({ end }) => text.slice(start, (start = end)))
    },
    inspect(text, limit) {
      const clean = wellFormed(text)
      const from = performance.now()
      const ids: number[] = []
      for (const tokens of core.encodeNativeGenerator(clean)) for (const token of tokens) ids.push(token)
      const ms = performance.now() - from
      return inspection(ids, boundaries(clean, ids.map(sizeOf), limit), (a, b) => text.slice(a, b), ms)
    },
  }
}

/**
 * Llama 3's vocabulary comes from llama3-tokenizer-js; the merging is done by gpt-tokenizer, because Llama 3 is
 * the same kind of tokenizer. The package's own encoder can mis-order merges in long runs of non-Latin text.
 */
async function llama3(): Promise<Tokenizer> {
  const { default: source } = await import('llama3-tokenizer-js')
  const vocab = (source as unknown as { vocabById: string[] }).vocabById

  // The vocabulary is written in GPT-2's printable alphabet: undo it to get the bytes of each token
  const byteOf = new Map<string, number>()
  let extra = 256
  for (let b = 0; b < 256; b++) {
    const printable = (b >= 0x21 && b <= 0x7e) || (b >= 0xa1 && b <= 0xac) || b >= 0xae
    byteOf.set(String.fromCharCode(printable ? b : extra++), b)
  }
  const utf8 = new TextDecoder('utf-8', { fatal: true, ignoreBOM: true })
  const ranks = vocab.slice(0, vocab.indexOf('<|begin_of_text|>')).map((token) => {
    const bytes = Array.from(token, (c) => byteOf.get(c)!)
    if (bytes[0] === 0xef && bytes[1] === 0xbb && bytes[2] === 0xbf) return bytes // how gpt-tokenizer stores a BOM
    try {
      return utf8.decode(Uint8Array.from(bytes))
    } catch {
      return bytes
    }
  })

  // Llama 3 cuts text like cl100k_base except for white space, where it does what o200k_base does
  const cut = (pattern: RegExp, before: string) => {
    const at = pattern.source.indexOf(before)
    if (at < 0) throw new Error('Unexpected split pattern in gpt-tokenizer')
    return at
  }
  const head = CL100K_TOKEN_SPLIT_REGEX.source.slice(0, cut(CL100K_TOKEN_SPLIT_REGEX, '|\\p{White_Space}+$'))
  const tail = O200K_TOKEN_SPLIT_REGEX.source.slice(cut(O200K_TOKEN_SPLIT_REGEX, '|\\p{White_Space}*[\\r\\n]+'))
  return bytePair(ranks, new RegExp(head + tail, CL100K_TOKEN_SPLIT_REGEX.flags))
}

/**
 * Mistral 7B's SentencePiece tokenizer. It works on the whole text at once, but no token has a space after another
 * character and line breaks never merge, so the text can be encoded word by word with the same result.
 */
async function mistral7b(): Promise<Tokenizer> {
  const { default: source } = await import('mistral-tokenizer-js')
  const WORDS = /\n|[ ▁]*[^ ▁\n]+|[ ▁]+/g
  const cache = new Map<string, number[]>()

  function* encode(text: string) {
    if (!text) return
    // The space in front is part of how Mistral reads any text, not a special token
    for (const [word] of (' ' + text).matchAll(WORDS)) {
      let tokens = cache.get(word)
      if (!tokens) {
        tokens = source.encode(word, false, false)
        if (cache.size > 50_000) cache.clear()
        cache.set(word, tokens)
      }
      yield tokens
    }
  }
  const sizeOf = (token: number) => {
    const value = source.vocabById[token]
    return /^<0x..>$/.test(value) ? 1 : utf8Length(value)
  }
  function* sizes(text: string) {
    for (const tokens of encode(text)) for (const token of tokens) yield sizeOf(token)
  }
  return {
    count(text) {
      let total = 0
      for (const tokens of encode(wellFormed(text))) total += tokens.length
      return total
    },
    split(text, limit) {
      const clean = wellFormed(text)
      let start = 0
      return boundaries(('▁' + clean).replaceAll(' ', '▁'), sizes(clean), limit)
        .map(({ end }) => text.slice(start, (start = end - 1)))
        .filter(Boolean) // the added space can be a token of its own
    },
    inspect(text, limit) {
      const clean = wellFormed(text)
      cache.clear() // so the time is for real work, not for words remembered from an earlier run
      const from = performance.now()
      const ids = [...encode(clean)].flat()
      const ms = performance.now() - from
      const ends = boundaries(('▁' + clean).replaceAll(' ', '▁'), ids.map(sizeOf), limit)
      const { pieces, total } = inspection(ids, ends, (a, b) => text.slice(Math.max(0, a - 1), b - 1), ms)
      // The added space can be a token of its own: show its id with the first visible piece
      if (pieces.length > 1 && pieces[0].text === '') pieces[1].ids.unshift(...pieces.shift()!.ids)
      return { pieces, total, ms }
    },
  }
}

const loaders: Record<string, () => Promise<Tokenizer>> = {
  o200k_base: async () => bytePair((await import('gpt-tokenizer/esm/bpeRanks/o200k_base')).default, O200K_TOKEN_SPLIT_REGEX),
  cl100k_base: async () => bytePair((await import('gpt-tokenizer/esm/bpeRanks/cl100k_base')).default, CL100K_TOKEN_SPLIT_REGEX),
  r50k_base: async () => bytePair((await import('gpt-tokenizer/esm/bpeRanks/r50k_base')).default, R50K_TOKEN_SPLIT_REGEX),
  llama3,
  mistral7b,
}

const loaded = new Map<string, Promise<Tokenizer>>()

export function tokenizer(id: string): Promise<Tokenizer> {
  let promise = loaded.get(id)
  if (!promise) {
    if (!Object.hasOwn(loaders, id)) return Promise.reject(new Error(`Unknown tokenizer: ${id}`))
    promise = loaders[id]()
    loaded.set(id, promise)
    promise.catch(() => loaded.delete(id))
  }
  return promise
}

export async function countAll(text: string): Promise<Record<string, number | null>> {
  const counts = Object.keys(loaders).map(async (id) => {
    try {
      return [id, (await tokenizer(id)).count(text)] as const
    } catch (error) {
      console.warn(`Tokenizer ${id} failed`, error)
      return [id, null] as const
    }
  })
  return Object.fromEntries(await Promise.all(counts))
}
