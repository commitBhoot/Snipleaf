// Packages that ship without (complete) types. Only what we use.
declare module 'mistral-tokenizer-js' {
  const tokenizer: {
    encode(text: string, addBos: boolean, addPrecedingSpace: boolean): number[]
    vocabById: string[]
  }
  export default tokenizer
}
