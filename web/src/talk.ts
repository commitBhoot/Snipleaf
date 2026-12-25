import answers from './data/answers.json'
import benchmarks from './data/benchmarks.json'
import tokenizers from './data/tokenizers.json'
import perf from './data/perf.json'

export interface Topic { id: string; ask: string; words: string; say: string; code?: string; go?: [href: string, label: string] }

const pct = (after: number, before: number) => `${Math.round((1 - after / before) * 100)}%`
const [article, log, json] = answers.rows
const packed = benchmarks.loghub.reduce((s, l) => ({ b: s.b + l.before, a: s.a + l.after }), { b: 0, a: 0 })
const squad = benchmarks.squad.rows[1]
const monthly = (tokens: number) => `$${Math.round(tokens / json.questions * 1000 * 30 * 4 / 1e6).toLocaleString('en-US')}`

/** Every prepared answer. Written in advance; the figures come from the benchmark files. */
export const topics: Topic[] = [
  { id: 'what', ask: 'What do you do?', words: 'what do does snipleaf project tool page purpose explain about help job idea',
    say: 'We read long text before an AI model does. We pass on the parts that matter for your question and leave out the rest, so you pay for less and the model has less to dig through.', go: ['#/playground', 'Try it on your text'] },
  { id: 'achieve', ask: 'What can we achieve with this?', words: 'achieve achievement benefit benefits gain goal advantage useful worth point value result results possible why use need help business company team work money save saving savings bill bills cheaper cost costs price reduce',
    say: `Smaller AI bills for the same questions. In our JSON test, 1,000 requests a day would cost about ${monthly(json.fullTokens)} a month with the full text and ${monthly(json.shortTokens)} with ours, at an example price of $4 per million tokens. The model got ${json.shortRight} of ${json.questions} right both ways. You can also fit longer logs and files into one request.`, go: ['#/playground', 'Work out your own cost'] },
  { id: 'token', ask: 'What is a token?', words: 'token tokens tokenization tokenisation mean meaning definition word piece',
    say: 'A token is a small piece of text, often a word or part of one. AI models read and charge by the token, so fewer tokens means a smaller bill.', go: ['#/playground', 'See text cut into tokens'] },
  { id: 'how', ask: 'How do you work?', words: 'how work works method algorithm technique inside engine compress compression pack packing shrink steps',
    say: 'Three steps. We write anything that repeats only once. If everything now fits your limit, we send it all. If not, we keep the parts that share words with your question.', go: ['#/how', 'See each step'] },
  { id: 'lost', ask: 'Does anything get lost?', words: 'lost lose losing loss lossless lossy missing miss remove removed delete cut quality safe exact original restore',
    say: 'Not when we only pack. We unpack it again and check it matches the original. But when the text is still over your limit we send an excerpt, and that can miss something. We always tell you which one you got.', go: ['#/playground', 'Check what would be sent'] },
  { id: 'correct', ask: 'Will the model still answer correctly?', words: 'answer answers correct correctly accurate accuracy right wrong quality good trust reliable proof real model',
    say: `We asked ${answers.model} the same ${log.questions} questions both ways. Packed logs: ${log.shortRight} right, against ${log.fullRight} with the full text. Packed JSON: ${json.shortRight} against ${json.fullRight}. Short excerpts of articles: ${article.shortRight} against ${article.fullRight}, so excerpts do miss a few.`, go: ['#/benchmarks/quality', 'See the benchmarks'] },
  { id: 'howmuch', ask: 'How much do you save?', words: 'much many percent percentage save saves saved saving savings reduce reduction less fewer number numbers benchmark benchmarks',
    say: `${pct(packed.a, packed.b)} fewer tokens on logs from ${benchmarks.loghub.length} real systems, with nothing lost. ${pct(json.shortTokens, json.fullTokens)} fewer on our JSON test. When we send only ${squad.budget} tokens of an article, the answer is still there ${Math.round(squad.ours.kept)}% of the time.`, go: ['#/benchmarks/quality', 'See the benchmarks'] },
  { id: 'best', ask: 'What text works best?', words: 'best text kind type types file files format log logs json code csv document documents pdf support supported suitable input',
    say: 'Server logs and JSON, because they repeat themselves so much. Code and long documents work too: there we pick out the parts your question is about. Short text gains little.', go: ['#/playground', 'Try a sample'] },
  { id: 'bad', ask: 'What are you bad at?', words: 'bad weak weakness limit limits limitation limitations fail fails cannot problem problems disadvantage worst downside drawback struggle',
    say: "We match by words, not meaning, so a question that uses different words from the text can miss. An excerpt can leave out something you need. And we can't count things in the parts we leave out, apart from the errors and warnings in logs.", go: ['#/about', 'Read the known gaps'] },
  { id: 'private', ask: 'Is my text private?', words: 'private privacy secure security safe data upload send server store stored collect leak confidential secret',
    say: 'Yes. Everything on this site runs in your browser, so your text and your questions here stay on your device. If you then send the result to an AI model, that company sees what you send.' },
  { id: 'models', ask: 'Which AI models can I use?', words: 'which model models openai gpt chatgpt claude gemini llama mistral deepseek qwen kimi compatible any provider support',
    say: 'Any model that reads text. We change what you send, not the model. Each one counts tokens in its own way, so the size of the saving differs a little.', go: ['#/benchmarks/tokenizers', 'Compare models'] },
  { id: 'newest', ask: 'How do the newest models compare?', words: 'newest new latest recent compare comparison model models tokenizer tokenizers update updated graph open source weekly',
    say: `We have measured ${tokenizers.rows.length} current tokenizers on the same samples, from OpenAI and from open models. The list was last updated on ${new Date(tokenizers.updated).toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' })}.`, go: ['#/benchmarks/tokenizers', 'See the newest models'] },
  { id: 'use', ask: 'How do I use this in my project?', words: 'use install setup start project app integrate integration mcp python library package api code agent langchain langgraph deploy developer connect claude command',
    say: 'Use the Python package in your own code, or connect it to a coding agent through MCP. For Claude Code, run these in the project folder, with the full path to your Python in the second one.', code: 'pip install -e engine\nclaude mcp add snipleaf -- <path to python> -m snipleaf.server', go: ['#/home/add', 'See the setup steps'] },
  { id: 'headroom', ask: 'How do you compare with Headroom?', words: 'headroom competitor competitors alternative alternatives versus vs compare other tool tools different difference better',
    say: 'It is mixed. Headroom made two of the logs far smaller, but kept 5% of their lines or less. On the other five files we sent fewer tokens. We chose the files and wrote the questions ourselves, so run it and judge for yourself.', go: ['#/benchmarks/savings', 'See the table'] },
  { id: 'check', ask: 'How can I check your numbers?', words: 'check verify proof reproduce repeat run test benchmark benchmarks numbers believe trust myself yourself evidence data',
    say: 'Every test on this site can be run again, and we list the commands. All but one are free. The one that asks a real AI model needs your own OpenAI key and costs under a dollar.', go: ['#/benchmarks/method', 'Get the commands'] },
  { id: 'speed', ask: 'How fast is it?', words: 'fast speed slow latency time milliseconds ms performance quick seconds long take',
    say: `Fast enough not to notice. On our laptop a ${Math.round(perf.compress[0].before / 1000)},000 token server log took ${Math.round(perf.compress[0].latency.p50)} milliseconds, and the JSON sample took ${Math.round(perf.compress[1].latency.p50)}. Your device and browser will differ.`, go: ['#/benchmarks/speed', 'See the speed graphs'] },
  { id: 'train', ask: 'Is this for training models?', words: 'train trained training trains finetune fine-tune finetuning tune teach dataset',
    say: 'No, it is for using a model that is already trained, small or large. It shortens what you send with each question. It does not train or change the model.', go: ['#/how', 'See how it works'] },
  { id: 'small', ask: 'Does it help small language models?', words: 'small little local tiny slm offline laptop hugging face huggingface phone edge language',
    say: 'It should suit them well, because small models have less room for text and slow down on long input. We have not measured one yet, so treat that as a good reason to try, not as a result.' },
  { id: 'tokenizer', ask: 'Are you a new tokenizer?', words: 'tokenizer tokeniser own new train trained vocabulary replace',
    say: 'No. A model only understands the tokenizer it was trained with, so nobody can swap it. We make the text shorter before it gets there, which works with every model.' },
  { id: 'free', ask: 'Is it free?', words: 'free pay paid charge subscription licence license',
    say: 'This site is free to use and needs no account, and the code is under the MIT License. You still pay your AI company for whatever you send to its model.' },
  { id: 'who', ask: 'Is this an AI?', words: 'who you name human ai chatbot bot real alive hello hi hey',
    say: "Ask anything about Snipleaf. These answers were written in advance, so they are quick, free and private." },
]
const byId = new Map(topics.map(t => [t.id, t]))
export const topic = (id: string) => byId.get(id)!

/** The main points, in order. */
export const tour = ['what', 'achieve', 'how', 'correct', 'lost', 'bad', 'check'].map(topic)
export const suggested = ['achieve', 'howmuch', 'best', 'use', 'private', 'models', 'headroom', 'small', 'newest'].map(topic)

const skip = new Set('a an the is are was be to of in on for and or it its this that these with i me my we our us can could would will should did if so at by from as have has there please tell just your get give show when then'.split(' '))
const stem = (w: string) => w.length > 4 ? w.replace(/(ations?|ing|ed|es|s|ly|e)$/, '') : w.length > 3 ? w.replace(/s$/, '') : w
const split = (s: string) => s.toLowerCase().normalize('NFKD').replace(/['’]/g, '').match(/[a-z0-9]+/g)?.filter(w => !skip.has(w)).map(stem) ?? []
const vague = new Set(['what', 'how', 'do', 'doe', 'does', 'you', 'work', 'why', 'which', 'use', 'about', 'help'].map(stem))

const index = topics.map(t => ({ t, words: new Set(split(`${t.words} ${t.ask}`)), title: new Set(split(t.ask)) }))
const seen = new Map<string, number>()
for (const { words } of index) for (const w of words) seen.set(w, (seen.get(w) ?? 0) + 1)

/** The best prepared answer, or null when the question is not about anything covered here. */
export function answer(question: string): Topic | null {
  const asked = [...new Set(split(question))]
  const same = topics.find(t => split(t.ask).join(' ') === split(question).join(' '))
  if (same) return same
  // Training is the one thing people mix up with everything else here, so it always gets the direct answer.
  if (/\b(train|fine-?tun)/i.test(question)) return topic('train')
  const clear = asked.filter(w => !vague.has(w))
  // Mostly unknown words means a question about something else.
  if (clear.length && clear.filter(w => seen.has(w)).length < clear.length / 3) return null
  let best: Topic | null = null
  let top = 0
  for (const { t, words, title } of index) {
    let score = 0
    for (const w of asked) if (words.has(w)) score += Math.log(1 + topics.length / seen.get(w)!) * (vague.has(w) ? 0.3 : 1) * (title.has(w) ? 1.4 : 1)
    if (score > top) [best, top] = [t, score]
  }
  return top >= 0.6 ? best : null
}
