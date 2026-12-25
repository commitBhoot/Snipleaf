import type { Compressed, Inspection } from './types'

/** What the two workers can be asked. Each request carries an id; the reply repeats it. */
export interface Calls {
  load: { args: []; result: void }
  compress: { args: [text: string, question: string, budget: number, name: string]; result: Compressed }
  count: { args: [text: string]; result: Record<string, number | null> }
  inspect: { args: [text: string, tokenizerId: string, limit: number]; result: Inspection }
  split: { args: [text: string, tokenizerId: string, limit: number]; result: string[] }
}

export type Request = { [K in keyof Calls]: { id: number; op: K; args: Calls[K]['args'] } }[keyof Calls]

export type Reply =
  | { id: number; result: unknown }
  /** fatal: the worker is no longer usable and must be replaced */
  | { id: number; error: string; fatal: boolean }
  | { progress: string }
