<script setup lang="ts">
import type { AssessmentReceipt } from '~/assessment'

const { receipts, historyReady, historyAvailable } = useAssessmentHistory()
const { hasDraft } = useAssessmentDraft()
const { localAssessmentHistory } = useRuntimeConfig().public
const { data, status, refresh } = useFetch<{ assessments: AssessmentReceipt[] }>('/api/assessments/history', {
  server: false,
  immediate: localAssessmentHistory,
  cache: 'no-store',
  timeout: 8000,
  retry: 0,
})
const entries = computed(() => localAssessmentHistory ? data.value?.assessments ?? [] : receipts.value)
const pageSize = 5
const route = useRoute()
const pageCount = computed(() => Math.max(1, Math.ceil(entries.value.length / pageSize)))
const currentPage = computed(() => {
  const requested = Number(route.query.page)
  return Number.isSafeInteger(requested) ? Math.min(pageCount.value, Math.max(1, requested)) : 1
})
const visibleEntries = computed(() => entries.value.slice((currentPage.value - 1) * pageSize, currentPage.value * pageSize))
const loading = computed(() => localAssessmentHistory
  ? status.value === 'idle' || status.value === 'pending'
  : !historyReady.value)
const historyDate = new Intl.DateTimeFormat('en-GB', { dateStyle: 'medium', timeStyle: 'short' })

useHead({ title: 'Assessment history | Portfolio Assessment' })
</script>

<template>
  <main id="main-content" tabindex="-1" class="mx-auto max-w-[52rem] px-4 pt-7 pb-12 outline-none sm:px-6 sm:pt-12">
    <section aria-labelledby="home-heading" class="rounded-2xl bg-primary-hover px-5 py-7 text-white sm:px-8 sm:py-9">
      <h1 id="home-heading" class="font-serif text-[clamp(2rem,5vw,3.25rem)] leading-tight tracking-tight">Investment assessments</h1>
      <p class="mt-3 max-w-lg leading-relaxed text-blue-100">Understand your risk profile and see an example of how it could translate into a portfolio.</p>
      <NuxtLink to="/assessments/new" class="button mt-5 bg-surface text-primary-hover hover:bg-primary-soft focus-visible:outline-white">
        {{ hasDraft ? 'Continue assessment' : 'Start an assessment' }} <span aria-hidden="true" class="ms-2">→</span>
      </NuxtLink>
    </section>

    <section aria-labelledby="history-heading" class="mt-7 sm:mt-9">
      <h2 id="history-heading" class="font-serif text-2xl tracking-tight text-primary-hover sm:text-[1.8rem]">Assessment history</h2>
      <p v-if="!localAssessmentHistory" class="mt-1.5 text-sm leading-relaxed text-muted">Results you save here are available in this browser.</p>

      <div v-if="loading" role="status" class="mt-4 rounded-xl border border-line bg-surface px-4 py-5 text-sm text-muted">Loading history…</div>
      <div v-else-if="localAssessmentHistory && status === 'error'" class="mt-4 rounded-xl border border-line bg-surface px-4 py-5 text-sm text-muted">
        <p role="alert">Couldn’t load your assessment history.</p>
        <button type="button" class="button mt-2 border-line text-primary hover:bg-primary-soft" @click="refresh()">Try again</button>
      </div>
      <div v-else-if="!localAssessmentHistory && !historyAvailable" class="mt-4 rounded-xl border border-line bg-surface px-4 py-5 text-sm text-muted">Browser storage is unavailable. You can still open assessments using their result links.</div>
      <ul v-else-if="entries.length" role="list" class="mt-4 divide-y divide-line rounded-xl border border-line bg-surface">
        <li v-for="entry in visibleEntries" :key="entry.id">
          <NuxtLink :to="`/assessments/${entry.id}`" class="flex items-center justify-between gap-3 rounded-xl px-4 py-3.5 outline-offset-[-3px] hover:bg-primary-soft/55 sm:px-5">
            <div>
              <span class="block font-semibold text-primary-hover">{{ entry.profile }} <span class="font-normal">risk profile</span></span>
              <time :datetime="entry.createdAt" class="mt-0.5 block text-sm text-muted">{{ historyDate.format(new Date(entry.createdAt)) }}</time>
            </div>
            <span class="shrink-0 text-sm font-semibold text-primary">View result <span aria-hidden="true">→</span></span>
          </NuxtLink>
        </li>
      </ul>
      <div v-else class="mt-4 rounded-xl border border-line bg-surface px-4 py-5 sm:px-5">
        <p class="font-semibold">No saved assessments yet</p>
        <p class="mt-1 text-sm leading-relaxed text-muted">
          Completed assessments appear here.
          <template v-if="!localAssessmentHistory"> If you have an earlier result link, open it and select Save to history.</template>
        </p>
      </div>
      <nav v-if="!loading && pageCount > 1 && status !== 'error'" aria-label="History pages" class="mt-3 flex items-center justify-between gap-3 text-sm">
        <NuxtLink v-if="currentPage > 1" :to="{ query: { ...route.query, page: currentPage === 2 ? undefined : currentPage - 1 } }" class="button border-line bg-surface text-primary hover:bg-primary-soft">Previous</NuxtLink>
        <span v-else></span>
        <span aria-live="polite" class="text-muted">Page {{ currentPage }} of {{ pageCount }}</span>
        <NuxtLink v-if="currentPage < pageCount" :to="{ query: { ...route.query, page: currentPage + 1 } }" class="button border-line bg-surface text-primary hover:bg-primary-soft">Next</NuxtLink>
        <span v-else></span>
      </nav>
    </section>
  </main>
</template>
