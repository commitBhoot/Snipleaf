import raw from '../../data/hero.json'

export interface Row { line: number; sent: boolean; tokens: string[] }
export interface Doc {
  id: string; question: string; method: string; lossless: boolean; before: number; after: number; lines: number; rows: Row[]
  sentLines?: number; kept?: number[]
  packed?: Row[]; records?: number; once?: string[]
}
/** A recorded run of the engine, written by scripts/make_hero.py. */
export const hero = raw as Omit<typeof raw, 'docs'> & { docs: Doc[] }
