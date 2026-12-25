import type { Calls, Reply } from './protocol'
import type { Engine } from './types'

/** A worker that is started when first needed, and again after a crash. */
class Connection {
  private worker?: Worker
  private nextId = 0
  private waiting = new Map<number, { resolve(value: any): void; reject(error: Error): void }>()

  constructor(
    private onProgress: (message: string) => void = () => {},
    private onStop: () => void = () => {},
  ) {}

  call<K extends keyof Calls>(op: K, ...args: Calls[K]['args']): Promise<Calls[K]['result']> {
    return new Promise((resolve, reject) => {
      const worker = (this.worker ??= this.start())
      const id = this.nextId++
      this.waiting.set(id, { resolve, reject })
      worker.postMessage({ id, op, args })
    })
  }

  private start() {
    const worker = new Worker(new URL('./worker.ts', import.meta.url), { type: 'module' })
    worker.onmessage = ({ data }: MessageEvent<Reply>) => {
      if ('progress' in data) return this.onProgress(data.progress)
      const request = this.waiting.get(data.id)
      this.waiting.delete(data.id)
      if ('result' in data) return request?.resolve(data.result)
      request?.reject(new Error(data.error))
      if (data.fatal) this.stop(worker, data.error)
    }
    worker.onerror = (event) => {
      event.preventDefault()
      this.stop(worker, event.message || 'The engine could not start. Check your connection and try again.')
    }
    return worker
  }

  private stop(worker: Worker, reason: string) {
    if (worker !== this.worker) return
    worker.terminate()
    this.worker = undefined
    this.onStop()
    const waiting = [...this.waiting.values()]
    this.waiting.clear()
    for (const { reject } of waiting) reject(new Error(reason))
  }
}

const listeners = new Set<(message: string) => void>()
let loading: Promise<void> | undefined

const tokenizers = new Connection()
const python = new Connection(
  (message) => listeners.forEach((listener) => listener(message)),
  () => (loading = undefined),
)

async function load(onProgress?: (message: string) => void) {
  if (onProgress) listeners.add(onProgress)
  try {
    await (loading ??= python.call('load'))
  } finally {
    if (onProgress) listeners.delete(onProgress)
  }
}

export const engine: Engine = {
  // Model names as given by the packages' own documentation
  tokenizers: [
    { id: 'o200k_base', name: 'o200k_base', models: 'GPT-5, GPT-4.1, GPT-4o, o1, o3, o4', vocab: 199_998 },
    { id: 'cl100k_base', name: 'cl100k_base', models: 'GPT-4, GPT-4 Turbo, GPT-3.5 Turbo', vocab: 100_256 },
    { id: 'r50k_base', name: 'r50k_base', models: 'GPT-3, GPT-2', vocab: 50_256 },
    { id: 'llama3', name: 'Llama 3', models: 'Llama 3, Llama 3.1', vocab: 128_000 },
    { id: 'mistral7b', name: 'Mistral 7B', models: 'Mistral 7B', vocab: 32_000 },
  ],
  load,
  async compress(text, question, budget, name) {
    await load()
    return python.call('compress', text, question, budget, name)
  },
  count: (text) => tokenizers.call('count', text),
  inspect: (text, tokenizerId, limit) => tokenizers.call('inspect', text, tokenizerId, limit),
  split: (text, tokenizerId, limit) => tokenizers.call('split', text, tokenizerId, limit),
}
