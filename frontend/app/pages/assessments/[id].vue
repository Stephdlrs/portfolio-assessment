<script setup lang="ts">
import { formatAssessmentDate, riskLevels, type SavedAssessment } from '~/assessment'

const route = useRoute()
const endpoint = computed(() => '/api/assessments/' + encodeURIComponent(String(route.params.id)))
const { data: assessment, status, error, refresh } = await useFetch<SavedAssessment>(endpoint, {
  lazy: true,
  retry: 0,
  timeout: 12000,
})

useHead({ title: 'Assessment result | Portfolio Assessment' })

const { receipts, historyReady, saveToHistory } = useAssessmentHistory()
const { localAssessmentHistory } = useRuntimeConfig().public
const resultHeading = ref<HTMLHeadingElement>()
const actionMessage = ref('')
const manualLink = ref('')
const linkField = ref<HTMLInputElement>()
const result = computed(() => assessment.value?.result)
const profileIndex = computed(() => riskLevels.findIndex(level => level === result.value?.profile))
const savedHere = computed(() => receipts.value.some(entry => entry.id === assessment.value?.id))

function rememberResult() {
  if (!assessment.value) return
  const { id, createdAt, result: savedResult } = assessment.value
  actionMessage.value = saveToHistory({ id, createdAt, profile: savedResult.profile })
    ? 'Saved to history in this browser.'
    : 'This browser couldn’t save the result. You can copy the result link.'
}

async function copyResultLink() {
  const url = new URL(route.path, window.location.origin).href
  try {
    await navigator.clipboard.writeText(url)
    manualLink.value = ''
    actionMessage.value = 'Result link copied.'
  } catch {
    manualLink.value = url
    actionMessage.value = 'Select and copy the result link below.'
    await nextTick()
    linkField.value?.focus()
    linkField.value?.select()
  }
}

watch(resultHeading, heading => heading?.focus({ preventScroll: true }), { flush: 'post' })
watch(() => route.path, () => {
  actionMessage.value = ''
  manualLink.value = ''
})
</script>

<template>
  <main id="main-content" tabindex="-1" class="mx-auto max-w-[52rem] px-4 pt-6 pb-12 outline-none sm:px-6 sm:pt-9">
    <NuxtLink to="/" class="mb-4 inline-flex min-h-10 items-center gap-2 rounded-md text-sm font-semibold text-primary hover:underline">
      <span aria-hidden="true">←</span> Assessment history
    </NuxtLink>

    <section v-if="status === 'pending' || status === 'idle'" role="status" class="rounded-2xl border border-line bg-surface p-6 text-muted">
      Loading your saved assessment…
    </section>

    <section v-else-if="error || !result" class="rounded-2xl border border-line bg-surface p-5 sm:p-8" aria-labelledby="result-error-heading">
      <h1 id="result-error-heading" class="font-serif text-3xl tracking-tight">
        {{ error?.statusCode === 404 ? 'Assessment not found' : 'Couldn’t load this assessment' }}
      </h1>
      <p class="mt-2 text-muted">
        {{ error?.statusCode === 404 ? 'Check that you have the full result link.' : 'The assessment service may be temporarily unavailable. Try loading this result again.' }}
      </p>
      <button v-if="error?.statusCode !== 404" type="button" class="button mt-5 bg-primary text-white hover:bg-primary-hover" @click="refresh()">Try again</button>
      <NuxtLink v-else to="/assessments/new" class="button mt-5 bg-primary text-white hover:bg-primary-hover">Start a new assessment</NuxtLink>
    </section>

    <template v-else>
      <section class="rounded-2xl bg-primary-hover p-5 text-white sm:p-8" aria-labelledby="result-heading">
        <div class="grid gap-6 sm:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)] sm:items-end sm:gap-8">
          <div>
            <p class="text-sm font-semibold text-blue-100">Your risk profile</p>
            <h1 id="result-heading" ref="resultHeading" tabindex="-1" class="mt-1 font-serif text-[clamp(2rem,5vw,3.5rem)] leading-tight tracking-tight outline-none">
              {{ result.profile }}
            </h1>
            <p class="mt-2 max-w-md text-sm leading-relaxed text-blue-100 sm:text-base">{{ result.explanation }}</p>
          </div>
          <figure v-if="profileIndex >= 0">
            <figcaption class="mb-2 flex items-baseline justify-between gap-2 text-xs text-blue-100">
              <span class="font-semibold">Risk scale</span>
              <span>{{ profileIndex + 1 }} of {{ riskLevels.length }}</span>
            </figcaption>
            <div class="grid grid-cols-5 gap-1.5" aria-hidden="true">
              <span v-for="(level, index) in riskLevels" :key="level" class="h-2 rounded-full" :class="index === profileIndex ? 'bg-white' : 'bg-white/25'"></span>
            </div>
            <div class="mt-2 flex justify-between gap-2 text-xs text-blue-100">
              <span>Lower risk</span><span>Higher risk</span>
            </div>
          </figure>
        </div>
      </section>

      <PortfolioSummary v-if="result.portfolio" :portfolio="result.portfolio" />

      <RiskProfileBreakdown :capacity="result.capacity" :tolerance="result.tolerance" :scoring-version="result.scoringVersion" />

      <footer v-if="assessment" class="mt-5 space-y-3 border-t border-line pt-4">
        <div class="flex flex-wrap items-center justify-between gap-3">
          <p class="text-sm text-muted">Completed <time :datetime="assessment.createdAt">{{ formatAssessmentDate(assessment.createdAt) }}</time></p>
          <div class="flex flex-wrap items-center gap-2">
            <button v-if="!localAssessmentHistory && historyReady && !savedHere" type="button" class="button border-line bg-surface text-primary hover:bg-primary-soft" @click="rememberResult">Save to history</button>
            <button type="button" aria-describedby="sharing-note" class="button border-line bg-surface text-primary hover:bg-primary-soft" @click="copyResultLink">Copy result link</button>
          </div>
        </div>
        <p id="sharing-note" class="text-xs leading-relaxed text-muted">Anyone with the result link can open this summary. This assessment is for demonstration only and does not constitute investment advice.</p>
        <p v-if="actionMessage" role="status" class="text-sm font-medium text-primary-hover">{{ actionMessage }}</p>
        <input v-if="manualLink" ref="linkField" :value="manualLink" readonly aria-label="Result link" class="field-control">
      </footer>
    </template>
  </main>
</template>
