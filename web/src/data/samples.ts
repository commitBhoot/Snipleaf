import log from '../../../server/samples/incident.log?raw'
import services from '../../../server/samples/services.json?raw'
import code from '../../../server/samples/select.py?raw'

export const samples = [
  { id: 'incident.log', label: 'Server log', question: 'Why did checkout start failing?', text: log },
  { id: 'services.json', label: 'JSON', question: 'Which services run a single replica, and who owns them?', text: services },
  { id: 'select.py', label: 'Python code', question: 'How does the selection stay within the token budget?', text: code },
]
