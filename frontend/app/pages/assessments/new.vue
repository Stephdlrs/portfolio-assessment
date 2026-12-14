<script setup lang="ts">
import type { AssessmentReceipt } from '~/assessment'
import { intakeSteps, validateAnswer, type Answer } from '~/intake'

useHead({ title: 'New assessment | Portfolio Assessment' })

const { answers, stepIndex, submissionId, submitting, clearDraft } = useAssessmentDraft()
const { saveToHistory } = useAssessmentHistory()
const router = useRouter()
const { localAssessmentHistory } = useRuntimeConfig().public
const attempted = ref(false)
const currentStep = computed(() => intakeSteps[stepIndex.value]!)
const isLastStep = computed(() => stepIndex.value === intakeSteps.length - 1)
const form = ref<HTMLFormElement>()
const stepHeading = ref<HTMLHeadingElement>()
const submitError = ref('')
const serverErrors = ref<Record<string, string>>({})

type NoteSuggestion = { field: string, proposedValue: string, evidence: string, description?: string }

const { data: noteReview } = await useFetch<{ enabled: boolean }>('/api/assessments/note-review', {
  timeout: 2000,
  retry: 0,
})
const hasNote = computed(() => {
  const note = answers.value.additionalCircumstances
  return typeof note === 'string' && !!note.trim()
})
const canReview = computed(() => noteReview.value?.enabled && hasNote.value)
const reviewState = ref<'idle' | 'checking' | 'confirm' | 'unavailable' | 'done'>('idle')
const reviewHeading = ref<HTMLHeadingElement>()
const suggestions = ref<NoteSuggestion[]>([])
const selectedChanges = ref<string[]>([])
const busy = computed(() => submitting.value || reviewState.value === 'checking')
const fields = intakeSteps.flatMap(step => step.groups.flatMap(group => group.questions))
const reviewItems = computed(() => suggestions.value.map(suggestion => {
  const question = fields.find(field => field.key === suggestion.field)
  const options = question && 'options' in question ? question.options : []
  return {
    ...suggestion,
    label: suggestion.description ? (suggestion.field === 'bondPreference' ? 'Bond selection' : 'Investment markets') : question?.label ?? suggestion.field,
    current: options.find(option => option.value === answers.value[suggestion.field])?.label,
    proposed: options.find(option => option.value === suggestion.proposedValue)?.label,
  }
}))
const submitLabel = computed(() => {
  if (submitting.value) return 'Saving assessment…'
  if (!isLastStep.value) return 'Continue to ' + intakeSteps[stepIndex.value + 1]?.shortTitle.toLowerCase()
  if (reviewState.value === 'checking') return 'Checking your note…'
  if (reviewState.value === 'confirm') {
    return selectedChanges.value.length ? 'Apply changes and view results' : 'Keep answers and view results'
  }
  return 'View my results'
})

const errors = computed(() => {
  const messages: Record<string, string | undefined> = {}
  for (const question of currentStep.value.groups.flatMap(group => group.questions)) {
    messages[question.key] = serverErrors.value[question.key]
      ?? (attempted.value ? validateAnswer(question, answers.value[question.key]) : undefined)
  }
  return messages
})

async function focusStep() {
  await nextTick()
  window.scrollTo(0, 0)
  stepHeading.value?.focus({ preventScroll: true })
}

function showStep(index: number) {
  attempted.value = false
  submitError.value = ''
  stepIndex.value = index
  return focusStep()
}

function updateAnswer(key: string, value: Answer) {
  reviewState.value = 'idle'
  suggestions.value = []
  selectedChanges.value = []
  // Edits invalidate earlier confirmations. Apply confirmed fields together below.
  delete answers.value.marketPreference
  delete answers.value.bondPreference
  answers.value[key] = value
  delete serverErrors.value[key]
  submitError.value = ''
  submissionId.value = undefined
}

async function focusInvalidField() {
  await nextTick()
  form.value?.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus()
}

async function continueToNextStep() {
  if (submitting.value) return

  attempted.value = true
  if (Object.values(errors.value).some(Boolean)) {
    await focusInvalidField()
    return
  }

  if (!isLastStep.value) {
    await showStep(stepIndex.value + 1)
    return
  }

  if (canReview.value && reviewState.value === 'idle') {
    reviewState.value = 'checking'
    try {
      const response = await $fetch<{ suggestions: NoteSuggestion[] }>('/api/assessments/note-review', {
        method: 'POST',
        body: { answers: answers.value },
        timeout: 12000,
        retry: 0,
      })
      if (router.currentRoute.value.path !== '/assessments/new') return
      suggestions.value = response.suggestions
      reviewState.value = suggestions.value.length ? 'confirm' : 'done'
    } catch {
      reviewState.value = 'unavailable'
    }

    if (reviewState.value !== 'done') {
      await nextTick()
      reviewHeading.value?.focus()
      return
    }
  }

  if (reviewState.value === 'confirm') {
    const confirmed = suggestions.value.filter(suggestion => selectedChanges.value.includes(suggestion.field))
    for (const suggestion of confirmed) {
      answers.value[suggestion.field] = suggestion.proposedValue
    }
    if (confirmed.length) submissionId.value = undefined
  }
  reviewState.value = 'done'
  submitting.value = true
  submitError.value = ''
  let invalidStep = -1
  try {
    submissionId.value ??= crypto.randomUUID()
    const receipt = await $fetch<AssessmentReceipt>('/api/assessments', {
      method: 'POST',
      body: { submissionId: submissionId.value, answers: answers.value },
      timeout: 12000,
      retry: 0,
    })
    if (!localAssessmentHistory) saveToHistory(receipt)
    clearDraft()
    if (router.currentRoute.value.path === '/assessments/new') {
      await navigateTo(`/assessments/${receipt.id}`)
    }
  } catch (error) {
    const failure = error as { statusCode?: number, data?: { fields?: Record<string, string> } }
    if (failure.statusCode === 422 && failure.data?.fields) {
      serverErrors.value = failure.data.fields
      invalidStep = intakeSteps.findIndex(step => step.groups.some(group =>
        group.questions.some(question => serverErrors.value[question.key]),
      ))
    }

    if (failure.statusCode === 409) submissionId.value = undefined
    if (invalidStep === -1) {
      submitError.value = failure.statusCode === 413
        ? 'Your additional notes are too long. Shorten them and try again.'
        : 'We couldn’t finish your assessment. Your answers are still here. Please try again.'
    }
  } finally {
    submitting.value = false
  }

  if (invalidStep !== -1) {
    await showStep(invalidStep)
    await focusInvalidField()
  }
}
</script>

<template>
  <main id="main-content" tabindex="-1" class="mx-auto grid max-w-5xl items-start gap-5 px-4 pt-6 pb-12 outline-none sm:px-8 sm:pt-9 lg:grid-cols-[12rem_minmax(0,1fr)] lg:gap-8 lg:pt-12">
    <div>
      <h1 class="font-serif text-[clamp(1.65rem,4vw,2.15rem)] leading-[1.12] tracking-tight text-primary-hover">Investment assessment</h1>
      <nav aria-label="Questionnaire progress" class="mt-4 lg:mt-6">
        <ol class="grid grid-cols-3 gap-1.5 rounded-xl border border-line bg-surface p-1.5 lg:grid-cols-1 lg:border-0 lg:bg-transparent lg:p-0" role="list">
          <li
            v-for="(step, index) in intakeSteps"
            :key="step.title"
            class="group min-w-0 rounded-lg text-[0.8125rem] leading-snug font-semibold text-muted aria-[current=step]:bg-primary-soft aria-[current=step]:text-primary-hover sm:text-sm"
            :aria-current="index === stepIndex ? 'step' : undefined"
          >
            <button v-if="index < stepIndex" type="button" :disabled="busy" class="flex min-h-11 w-full cursor-pointer items-center justify-center gap-1.5 rounded-lg px-1 text-primary hover:bg-primary-soft/65 sm:gap-2 lg:justify-start lg:px-3" @click="showStep(index)">
              <span aria-hidden="true" class="grid size-5 shrink-0 place-items-center rounded-full bg-primary-soft text-xs">✓</span> {{ step.shortTitle }}<span class="sr-only"> (completed)</span>
            </button>
            <span v-else class="flex min-h-11 items-center justify-center gap-1 rounded-lg px-1 sm:gap-2 lg:justify-start lg:px-3">
              <span class="grid size-5 shrink-0 place-items-center rounded-full bg-background text-[0.6875rem] group-aria-[current=step]:bg-primary group-aria-[current=step]:text-white" aria-hidden="true">{{ index + 1 }}</span>
              {{ step.shortTitle }}
            </span>
          </li>
        </ol>
      </nav>
    </div>

    <form ref="form" class="min-w-0 rounded-2xl border border-line bg-surface shadow-xs" aria-labelledby="step-heading" novalidate @submit.prevent="continueToNextStep">
      <div class="rounded-t-2xl border-b border-line bg-primary-soft/55 px-4 py-5 sm:px-8 sm:py-7">
        <p class="mb-1.5 text-xs font-semibold text-primary">Step {{ stepIndex + 1 }} of {{ intakeSteps.length }}</p>
        <h2 id="step-heading" ref="stepHeading" tabindex="-1" class="font-serif text-[1.75rem] leading-tight tracking-tight text-primary-hover outline-none sm:text-[2.25rem]">{{ currentStep.title }}</h2>
        <p class="mt-1.5 max-w-lg text-sm leading-relaxed text-muted sm:text-base">{{ currentStep.description }}</p>
      </div>

      <fieldset :disabled="busy" class="min-w-0 divide-y divide-line">
        <section v-for="(group, index) in currentStep.groups" :key="group.title ?? index" class="px-4 py-5 sm:px-8 sm:py-6">
          <h3 v-if="group.title" class="mb-4 text-base font-semibold text-primary-hover">{{ group.title }}</h3>
          <div class="grid min-w-0 items-start gap-x-5 gap-y-4 sm:grid-cols-2 sm:gap-y-2">
            <IntakeField
              v-for="question in group.questions"
              :key="question.key"
              class="sm:pb-2"
              :class="question.wide ? 'sm:col-span-2' : 'sm:row-span-2 sm:grid-rows-subgrid'"
              :question="question"
              :model-value="answers[question.key]"
              :currency="typeof answers.baseCurrency === 'string' ? answers.baseCurrency : undefined"
              :error="errors[question.key]"
              @update:model-value="updateAnswer(question.key, $event)"
            />
          </div>
        </section>
      </fieldset>

      <div v-if="isLastStep && canReview && reviewState === 'idle'" class="mx-4 mb-5 rounded-xl bg-primary-soft/65 px-4 py-3 text-sm leading-relaxed text-primary-hover sm:mx-8">
        Gemini checks your answers and looks for market or bond preferences. You choose what to apply. Use fictional details for this demo.
      </div>

      <p v-if="isLastStep && hasNote && !canReview" class="mx-4 mb-5 text-sm text-muted sm:mx-8">
        Note review is off. Your note will be saved without changing your portfolio.
      </p>

      <section v-if="isLastStep && reviewState === 'checking'" role="status" class="mx-4 mb-5 flex items-center gap-3 rounded-xl border border-line bg-primary-soft/65 px-4 py-4 sm:mx-8">
        <span aria-hidden="true" class="size-5 shrink-0 rounded-full border-2 border-primary/25 border-t-primary motion-safe:animate-spin"></span>
        <div>
          <p class="text-sm font-semibold text-primary-hover">Checking your note against your answers</p>
          <p class="text-sm text-muted">If anything differs, you can review it before seeing your result.</p>
        </div>
      </section>

      <section v-if="isLastStep && reviewState === 'confirm'" aria-labelledby="note-review-heading" class="mx-4 mb-5 overflow-hidden rounded-xl border border-line sm:mx-8">
        <div class="border-b border-line bg-primary-soft/65 px-4 py-4 sm:px-5">
          <h3 id="note-review-heading" ref="reviewHeading" tabindex="-1" class="font-serif text-xl text-primary-hover">Review suggested changes</h3>
          <p class="mt-1 text-sm text-muted">Select the changes that reflect your circumstances.</p>
        </div>
        <div class="divide-y divide-line">
          <div v-for="item in reviewItems" :key="item.field" class="space-y-3 px-4 py-4 sm:px-5">
            <p class="text-sm font-semibold">{{ item.label }}</p>
            <blockquote class="border-s-2 border-line ps-3 text-sm leading-relaxed break-words text-muted">“{{ item.evidence }}”</blockquote>
            <div v-if="item.description" class="rounded-lg bg-primary-soft p-3 text-sm text-primary-hover">
              <p class="font-semibold">{{ item.description }}</p>
              <p class="mt-1">This may reduce diversification.</p>
            </div>
            <dl v-else class="grid gap-2 text-sm sm:grid-cols-2">
              <div class="rounded-lg bg-background p-3">
                <dt class="text-xs text-muted">Current answer</dt>
                <dd class="mt-1 font-medium">{{ item.current }}</dd>
              </div>
              <div class="rounded-lg bg-primary-soft p-3 text-primary-hover">
                <dt class="text-xs">Suggested answer</dt>
                <dd class="mt-1 font-semibold">{{ item.proposed }}</dd>
              </div>
            </dl>
            <label class="inline-flex min-h-10 cursor-pointer items-center gap-2 text-sm font-semibold text-primary">
              <input v-model="selectedChanges" type="checkbox" :value="item.field" :aria-label="'Apply suggestion for ' + item.label" class="size-4 accent-primary">
              Apply this change
            </label>
          </div>
        </div>
      </section>

      <div v-if="isLastStep && reviewState === 'unavailable'" class="mx-4 mb-5 rounded-xl border border-line bg-background p-4 sm:mx-8">
        <h3 ref="reviewHeading" tabindex="-1" class="text-sm font-semibold">We couldn’t check your note</h3>
        <p class="mt-1 text-sm text-muted">You can view your results using the answers on the form. Your note will be saved with the assessment.</p>
      </div>

      <div v-if="submitError" role="alert" class="mx-5 mb-4 rounded-lg bg-error/5 px-4 py-3 text-sm font-medium text-error sm:mx-8">
        {{ submitError }}
      </div>

      <div class="flex flex-wrap items-center justify-between gap-2 rounded-b-2xl border-t border-line bg-background/75 px-4 py-3.5 sm:px-8">
        <button v-if="stepIndex > 0" type="button" :disabled="busy" class="button gap-2 text-primary hover:bg-primary-soft disabled:cursor-wait disabled:opacity-60" @click="showStep(stepIndex - 1)"><span aria-hidden="true">←</span> Back</button>
        <span v-if="submitting" role="status" class="sr-only">Saving your assessment.</span>
        <button type="submit" :disabled="busy" class="button ms-auto gap-2 bg-primary text-white hover:bg-primary-hover disabled:cursor-wait disabled:opacity-60">
          {{ submitLabel }}
          <span v-if="!busy" aria-hidden="true">→</span>
        </button>
      </div>
    </form>
  </main>
</template>
