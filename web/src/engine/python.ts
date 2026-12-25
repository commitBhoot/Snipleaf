import { loadPyodide } from 'pyodide'
import asmUrl from 'pyodide/pyodide.asm.mjs?url'
import lockUrl from 'pyodide/pyodide-lock.json?url'
import wasmUrl from 'pyodide/pyodide.asm.wasm?url'
import stdlibUrl from 'pyodide/python_stdlib.zip?url'
import initPy from '../../../engine/snipleaf/__init__.py?raw'
import packPy from '../../../engine/snipleaf/pack.py?raw'
import routerPy from '../../../engine/snipleaf/router.py?raw'
import selectPy from '../../../engine/snipleaf/select.py?raw'
import tokensPy from '../../../engine/snipleaf/tokens.py?raw'
import { tokenizer, wellFormed } from './tokenizers'
import type { Compressed } from './types'

const SOURCES = { '__init__.py': initPy, 'tokens.py': tokensPy, 'pack.py': packPy, 'select.py': selectPy, 'router.py': routerPy }

// tokens.count is replaced before router is imported, because the other modules copy the name when they load.
// The result travels as JSON text, so no Python object is left for JavaScript to free.
const BRIDGE = `
import json, sys
sys.path.insert(0, "/engine")

def connect(js_count):
    from snipleaf import tokens
    tokens.count = lambda text: int(js_count(text))
    from snipleaf import router

    def run(text, question, budget, name):
        r = router.compress(text, question, budget, name)
        kept = router.kept_map(r.text, r.method, text.count("\\n") + 1, 120)
        return json.dumps({"text": r.text, "method": r.method, "lossless": r.lossless, "kept": kept})

    return run

connect
`

type Run = (text: string, question: string, budget: number, name: string) => string

async function download(url: string, type: string): Promise<Blob> {
  const response = await fetch(new URL(url, import.meta.url)).catch(() => null)
  if (!response?.ok) throw new Error('Could not download the Python engine. Check your connection and try again.')
  return new Blob([await response.arrayBuffer()], { type })
}

/**
 * Pyodide expects its files side by side under fixed names, but Vite renames them. So we fetch them ourselves and
 * hand over blob URLs. It also hangs if its WebAssembly cannot load, so both the download and the browser's
 * support are checked first.
 */
export async function startPython(progress: (message: string) => void): Promise<(...args: Parameters<Run>) => Compressed> {
  progress('Downloading Python')
  const [asm, wasm, stdlib, lock, o200k] = await Promise.all([
    download(asmUrl, 'text/javascript'),
    download(wasmUrl, 'application/wasm'),
    download(stdlibUrl, 'application/zip'),
    download(lockUrl, 'application/json'),
    tokenizer('o200k_base'),
  ])

  progress('Starting Python')
  if (!WebAssembly.validate(await wasm.arrayBuffer())) {
    throw new Error('This browser is too old to run Python. Please update it and try again.')
  }
  const urls = [asm, wasm, stdlib].map((blob) => URL.createObjectURL(blob))
  const [asmBlob, wasmBlob, stdLibURL] = urls
  try {
    const pyodide = await loadPyodide({
      // The dev server rewrites scripts it serves with imports that a blob URL cannot resolve, so load it directly there.
      createPyodideModule: (await import(/* @vite-ignore */ import.meta.env.DEV ? new URL(asmUrl, import.meta.url).href : asmBlob)).default,
      indexURL: wasmBlob + '#/', // Pyodide appends the file name, which lands in the ignored #fragment
      stdLibURL,
      lockFileContents: await lock.text(),
      packageBaseUrl: wasmBlob + '#/', // never used: no packages are installed
    })

    progress('Loading snipleaf')
    pyodide.FS.mkdirTree('/engine/snipleaf')
    for (const [name, source] of Object.entries(SOURCES)) pyodide.FS.writeFile(`/engine/snipleaf/${name}`, source)
    const connect = pyodide.runPython(BRIDGE)
    const run: Run = connect((text: string) => o200k.count(text))
    connect.destroy()

    return (text, question, budget, name) =>
      JSON.parse(run(wellFormed(text), wellFormed(question), Math.max(0, Math.floor(budget)), wellFormed(name)))
  } finally {
    urls.forEach((url) => URL.revokeObjectURL(url))
  }
}
