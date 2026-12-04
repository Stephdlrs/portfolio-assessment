<script setup lang="ts">
import type { PortfolioSleeve, SavedPortfolio } from '~/assessment'

const { portfolio } = defineProps<{ portfolio: SavedPortfolio }>()

const sleeveColors = {
  equity: 'bg-primary',
  fixed_income: 'bg-[#327b80]',
  cash_like: 'bg-[#b68a4a]',
} satisfies Record<PortfolioSleeve['key'], string>
const sleeves = computed(() => portfolio.sleeves.filter(sleeve => sleeve.targetWeight > 0))
</script>

<template>
  <section class="mt-4 rounded-2xl border border-line bg-surface p-5 sm:p-6" aria-labelledby="portfolio-heading">
    <h2 id="portfolio-heading" class="font-serif text-2xl tracking-tight text-primary-hover sm:text-[1.8rem]">Illustrative portfolio</h2>

    <div v-if="portfolio.unavailableReason" class="mt-3 rounded-xl border border-primary/15 bg-primary-soft p-4 text-sm leading-relaxed">
      <h3 class="mb-1 font-semibold text-primary">No ETF allocation available</h3>
      <p>{{ portfolio.unavailableReason }}</p>
    </div>

    <template v-else>
      <figure class="mt-4" aria-label="Portfolio allocation targets">
        <div class="flex h-2.5 overflow-hidden rounded-full bg-line" aria-hidden="true">
          <div
            v-for="sleeve in sleeves"
            :key="sleeve.key"
            :class="sleeveColors[sleeve.key]"
            :style="{ width: sleeve.targetWeight + '%' }"
          ></div>
        </div>
        <dl class="mt-3 grid grid-cols-3 gap-2 text-sm sm:gap-4">
          <div v-for="sleeve in sleeves" :key="sleeve.key" class="flex flex-col rounded-lg bg-background px-2.5 py-2 sm:px-3">
            <dt class="flex items-baseline gap-1.5 text-xs font-medium text-muted sm:text-sm">
              <span class="size-2 shrink-0 rounded-full" :class="sleeveColors[sleeve.key]" aria-hidden="true"></span>
              {{ sleeve.label }}
            </dt>
            <dd class="mt-auto pt-0.5 text-xl font-semibold text-primary-hover tabular-nums sm:text-2xl">{{ sleeve.targetWeight }}%</dd>
          </div>
        </dl>
      </figure>

      <p v-if="portfolio.unallocatedWeight" class="mt-4 rounded-lg bg-primary-soft px-3.5 py-3 text-sm leading-relaxed">
        <strong class="font-semibold">{{ portfolio.unallocatedWeight }}% remains unallocated.</strong>
        Your selected preferences limited which portions the catalog could fill.
      </p>

      <div class="mt-4 space-y-3">
        <section
          v-for="sleeve in sleeves"
          :key="sleeve.key"
          :aria-labelledby="`portfolio-sleeve-${sleeve.key}`"
          class="rounded-xl border border-line"
        >
          <header class="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1 rounded-t-xl border-b border-line bg-background px-3.5 py-2.5 sm:px-4">
            <h3 :id="`portfolio-sleeve-${sleeve.key}`" class="flex items-center gap-2 text-sm font-semibold text-primary-hover">
              <span class="size-2 shrink-0 rounded-full" :class="sleeveColors[sleeve.key]" aria-hidden="true"></span>
              {{ sleeve.label }}
            </h3>
            <p class="text-xs text-muted">
              <strong class="text-sm font-semibold text-primary-hover tabular-nums">{{ sleeve.targetWeight }}%</strong>
              {{ sleeve.unallocatedWeight ? 'target allocation' : 'of portfolio' }}
            </p>
          </header>
          <div class="divide-y divide-line">
            <PortfolioHoldingCard v-for="holding in sleeve.holdings" :key="holding.ticker" :holding="holding" />
            <div v-if="sleeve.cashHeld" class="px-3.5 py-3 text-sm sm:px-4">
              <p class="font-semibold text-primary-hover">
                {{ new Intl.NumberFormat('en-US', { style: 'currency', currency: portfolio.baseCurrency }).format(Number(sleeve.cashHeld.amount)) }} held in cash
              </p>
              <p class="mt-1 text-muted">{{ sleeve.cashHeld.reason }}</p>
            </div>
            <p v-if="sleeve.unallocatedWeight" class="px-3.5 py-3 text-sm text-muted sm:px-4">
              {{ sleeve.unallocatedWeight }}% of portfolio unallocated
            </p>
          </div>
        </section>
      </div>
      <p v-if="portfolio.baseCurrency !== 'USD'" class="mt-3 text-xs leading-relaxed text-muted">
        ETF prices are shown in USD. Exchange rates can affect their value in {{ portfolio.baseCurrency }}.
      </p>
    </template>
  </section>
</template>
