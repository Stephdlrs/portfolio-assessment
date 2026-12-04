import { riskLevels, type AssessmentReceipt } from '~/assessment'

const prefix = 'portfolio:assessment:'
const uuid = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/

function isReceipt(value: unknown): value is AssessmentReceipt {
  if (typeof value !== 'object' || value === null) return false
  const entry = value as Partial<AssessmentReceipt>
  return typeof entry.id === 'string' && uuid.test(entry.id)
    && typeof entry.createdAt === 'string' && Number.isFinite(Date.parse(entry.createdAt))
    && riskLevels.some(profile => profile === entry.profile)
}

export function useAssessmentHistory() {
  const receipts = useState<AssessmentReceipt[]>('assessment-history', () => [])
  const historyReady = useState('assessment-history-ready', () => false)
  const historyAvailable = useState('assessment-history-available', () => true)

  function refreshHistory() {
    const entries = new Map<string, AssessmentReceipt>()
    try {
      const storage = window.localStorage
      for (let index = 0; index < storage.length; index++) {
        const key = storage.key(index)
        if (!key?.includes(':assessment:')) continue
        try {
          const entry: unknown = JSON.parse(storage.getItem(key) ?? 'null')
          if (isReceipt(entry) && key.endsWith(':assessment:' + entry.id)) entries.set(entry.id, entry)
        } catch {
          // A malformed entry does not prevent other assessments from opening.
        }
      }
      historyAvailable.value = true
    } catch {
      historyAvailable.value = false
    } finally {
      receipts.value = [...entries.values()].sort((a, b) => Date.parse(b.createdAt) - Date.parse(a.createdAt))
      historyReady.value = true
    }
  }

  function saveToHistory(entry: AssessmentReceipt) {
    if (!isReceipt(entry)) return false
    try {
      const { id, createdAt, profile } = entry
      window.localStorage.setItem(prefix + id, JSON.stringify({ id, createdAt, profile }))
    } catch {
      return false
    }
    refreshHistory()
    return true
  }

  return { receipts, historyReady, historyAvailable, refreshHistory, saveToHistory }
}
