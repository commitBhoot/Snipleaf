import type { Calls, Reply, Request } from './protocol'
import type { Compressed } from './types'

/** index.ts starts this file twice: once for the tokenizers and once for Python, so neither waits for the other. */
const post = (reply: Reply) => self.postMessage(reply)

let run: ((...args: Calls['compress']['args']) => Compressed) | undefined

async function handle(request: Request): Promise<unknown> {
  switch (request.op) {
    case 'load': {
      const { startPython } = await import('./python')
      run = await startPython((progress) => post({ progress }))
      return
    }
    case 'compress':
      if (!run) throw new Error('The Python engine is not loaded')
      return run(...request.args)
    case 'count':
      return (await import('./tokenizers')).countAll(...request.args)
    case 'inspect': {
      const [text, id, limit] = request.args
      return (await (await import('./tokenizers')).tokenizer(id)).inspect(text, limit)
    }
    case 'split': {
      const [text, id, limit] = request.args
      return (await (await import('./tokenizers')).tokenizer(id)).split(text, limit)
    }
  }
}

self.onmessage = async ({ data }: MessageEvent<Request>) => {
  try {
    post({ id: data.id, result: await handle(data) })
  } catch (error) {
    console.error(error)
    const { name, message } = error instanceof Error ? error : new Error(String(error))
    // A Python exception leaves Python usable. Anything else thrown while it runs (stack or memory exhausted) does not.
    const python = name === 'PythonError'
    const crashed = data.op === 'compress' && run !== undefined && !python
    post({
      id: data.id,
      error: crashed
        ? 'The Python engine crashed on this text (it may be too large or too deeply nested). It restarts on the next try.'
        : python ? message.trim().split('\n').at(-1)! : message,
      fatal: data.op === 'load' || crashed,
    })
  }
}
