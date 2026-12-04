import type { Answer } from '~/intake'

export function useAssessmentDraft() {
  const answers = useState<Record<string, Answer>>('intake-answers', () => ({}))
  const stepIndex = useState('intake-step', () => 0)
  const submissionId = useState<string | undefined>('intake-submission', () => undefined)
  const submitting = useState('intake-submitting', () => false)
  const hasDraft = computed(() => Object.keys(answers.value).length > 0)

  function clearDraft() {
    answers.value = {}
    stepIndex.value = 0
    submissionId.value = undefined
  }

  return { answers, stepIndex, submissionId, submitting, hasDraft, clearDraft }
}
