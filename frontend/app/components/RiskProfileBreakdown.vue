<script setup lang="ts">
import type { RiskScore } from '~/assessment'

const { capacity, tolerance, scoringVersion } = defineProps<{
  capacity: RiskScore
  tolerance: RiskScore
  scoringVersion: string
}>()

const ratings = computed(() => [
  { title: 'Risk capacity', description: 'How much risk your finances can support.', score: capacity },
  { title: 'Risk tolerance', description: 'How much risk you feel comfortable taking.', score: tolerance },
])
const ratingsWithLimits = computed(() => ratings.value.filter(({ score }) => score.caps.length))
</script>

<template>
  <section class="mt-4 rounded-2xl border border-line bg-surface p-5 sm:p-6" aria-labelledby="risk-breakdown-heading">
    <h2 id="risk-breakdown-heading" class="font-serif text-2xl tracking-tight text-primary-hover sm:text-[1.8rem]">
      How your risk profile was determined
    </h2>
    <p class="mt-1.5 text-sm leading-relaxed text-muted">Your overall profile uses the lower of these two ratings.</p>

    <div class="mt-4 grid gap-3 sm:grid-cols-2">
      <div v-for="{ title, description, score } in ratings" :key="title" class="rounded-xl border border-line bg-background px-3.5 py-4 sm:px-4">
        <h3 class="text-sm font-semibold text-primary-hover">{{ title }}</h3>
        <p class="mt-1 text-xl font-semibold leading-tight text-primary-hover">{{ score.profile }}</p>
        <p class="mt-1.5 text-sm leading-relaxed text-muted">{{ description }}</p>
      </div>
    </div>

    <section v-for="{ title, score } in ratingsWithLimits" :key="title" class="mt-3 rounded-xl bg-primary-soft px-3.5 py-3 text-sm leading-relaxed text-primary-hover sm:px-4">
      <h3 class="font-semibold">
        <template v-if="score.rawProfile !== score.profile">{{ title }} lowered from {{ score.rawProfile }} to {{ score.profile }}</template>
        <template v-else>{{ title }} limits</template>
      </h3>
      <p v-if="score.caps.length === 1" class="mt-1">{{ score.caps[0]?.reason }}</p>
      <ul v-else class="mt-1 list-disc space-y-1 ps-5">
        <li v-for="limit in score.caps" :key="limit.field">{{ limit.reason }}</li>
      </ul>
    </section>

    <details class="group mt-3 rounded-xl border border-line">
      <summary class="disclosure flex min-h-11 cursor-pointer items-center justify-between gap-3 rounded-xl px-3.5 py-2.5 text-sm font-semibold text-primary hover:bg-primary-soft focus-visible:outline-offset-[-3px] sm:px-4">
        <span>Questionnaire score breakdown</span>
        <span class="me-1 size-2 shrink-0 rotate-45 border-e-2 border-b-2 border-current group-open:rotate-225" aria-hidden="true"></span>
      </summary>
      <div class="divide-y divide-line border-t border-line">
        <section v-for="{ title, score } in ratings" :key="title" class="px-3.5 py-3 sm:px-4">
          <header class="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
            <h3 class="text-sm font-semibold text-primary-hover">{{ title }}</h3>
            <p class="text-sm font-semibold text-primary-hover tabular-nums">{{ score.score }} of {{ score.maxScore }} points</p>
          </header>
          <dl class="mt-2 divide-y divide-line">
            <div v-for="item in score.breakdown" :key="item.field" class="flex items-start justify-between gap-3 py-2 text-sm">
              <dt>{{ item.label }}</dt>
              <dd class="shrink-0 text-muted tabular-nums">{{ item.awarded }} of {{ item.available }}</dd>
            </div>
          </dl>
        </section>
        <p class="px-3.5 py-3 text-xs text-muted sm:px-4">Scoring version {{ scoringVersion }}</p>
      </div>
    </details>
  </section>
</template>
