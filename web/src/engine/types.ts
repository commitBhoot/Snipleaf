export type Method = 'full' | 'packed-log' | 'packed-json' | 'json-outline' | 'selected' | 'no-match'

export interface Compressed {
  text: string
  method: Method
  lossless: boolean
  /** 120 slices of the document, each 0..1: the share of its lines that is sent */
  kept: number[]
}

export interface TokenizerInfo {
  id: string
  /** e.g. "o200k_base" */
  name: string
  /** models that use it, e.g. "GPT-4o, GPT-5" */
  models: string
  /** ordinary tokens in the vocabulary, without control tokens */
  vocab: number
}

/** A run of whole characters. Usually one token; a character split over several tokens lists them all. */
export interface Piece {
  text: string
  ids: number[]
}

export interface Inspection {
  pieces: Piece[]
  total: number
  /** milliseconds to encode the whole text, once the vocabulary is loaded */
  ms: number
}

export interface Engine {
  /** Every tokenizer that runs exactly, in the browser. Never an approximation. */
  tokenizers: TokenizerInfo[]
  /** Loads the Python engine. Safe to call more than once. Rejects with a readable message, and can be retried. */
  load(onProgress?: (message: string) => void): Promise<void>
  /** Runs snipleaf's router.compress on the visitor's machine. budget is in o200k_base tokens. */
  compress(text: string, question: string, budget: number, name: string): Promise<Compressed>
  /** Token counts by tokenizer id. One failing tokenizer is null rather than failing all. */
  count(text: string): Promise<Record<string, number | null>>
  /** The first `limit` tokens as text pieces, for showing where a tokenizer cuts. Joined, they equal the start of the text. */
  split(text: string, tokenizerId: string, limit: number): Promise<string[]>
  /** The same pieces with their token ids, the full token count and the time the encoding took on this device. */
  inspect(text: string, tokenizerId: string, limit: number): Promise<Inspection>
}
