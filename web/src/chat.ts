/** Lets any button on the page open the question window, with or without a question. */
const bus = new EventTarget()
export const openChat = (topicId?: string) => bus.dispatchEvent(new CustomEvent('open', { detail: topicId }))
export const onOpen = (f: (topicId?: string) => void) => {
  const h = (e: Event) => f((e as CustomEvent<string | undefined>).detail)
  bus.addEventListener('open', h)
  return () => bus.removeEventListener('open', h)
}
