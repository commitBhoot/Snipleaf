/** Pages live after the # so the same files work on any static host: #/home/add is page "home", part "add". */
export const pages = ['home', 'playground', 'benchmarks', 'how', 'about'] as const
export type PageId = (typeof pages)[number]
export interface Place { page: PageId; part: string; known: boolean }

export const to = (page: PageId, part = '') => page === 'home' && !part ? '#/' : `#/${page}${part ? `/${part}` : ''}`

export function place(): Place {
  let [, name = '', part = ''] = location.hash.split('/')
  // Two pages that used to exist: old links still lead somewhere useful.
  if (name === 'architecture') name = 'how', part = ''
  if (name === 'docs') name = 'home', part = 'add'
  const page = pages.find(p => p === name)
  return { page: page ?? 'home', part, known: !!page || !name }
}
