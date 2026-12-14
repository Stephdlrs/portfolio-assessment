<script setup lang="ts">
import type { PortfolioSleeve, SavedPortfolio } from '~/assessment'

const { portfolio } = defineProps<{ portfolio: SavedPortfolio }>()

const sleeveColors = {
  equity: 'bg-primary',
  fixed_income: 'bg-[#327b80]',
  cash_like: 'bg-[#b68a4a]',
} satisfies Record<PortfolioSleeve['key'], string>
const sleeves = computed(() => portfolio.sleeves.filter(sleeve => sleeve.targetWeight > 0))
const coverage = computed(() => portfolio.coverage)
const risk = computed(() => portfolio.risk)
const count = computed(() => sleeves.value.reduce((sum, sleeve) => sum + sleeve.holdings.length, 0))
const diversified = computed(() => risk.value?.objective === 'diversified')
const historical = computed(() => diversified.value || risk.value?.objective === 'historical_return')
const fmt = (value?: number, digits = 2) => value == null ? '—' : value.toFixed(digits) + '%'
const month = (date: string) => new Intl.DateTimeFormat('en-GB', {
  month: 'short', year: 'numeric', timeZone: 'UTC',
}).format(new Date(date))
const reference = computed(() => Object.entries(risk.value?.benchmark ?? {})
  .map(([ticker, weight]) => `${weight}% ${ticker}`).join(', '))
</script>

<template>
  <section class="mt-4 rounded-2xl border border-line bg-surface p-5 sm:p-6" aria-labelledby="portfolio-heading">
    <h2 id="portfolio-heading" class="font-serif text-2xl tracking-tight text-primary-hover sm:text-[1.8rem]">Illustrative portfolio</h2>

    <div v-if="portfolio.unavailableReason" class="mt-3 rounded-xl border border-primary/15 bg-primary-soft p-4 text-sm leading-relaxed">
      <h3 class="mb-1 font-semibold text-primary">No ETF allocation available</h3>
      <p>{{ portfolio.unavailableReason }}</p>
    </div>

    <template v-else>
      <p v-if="portfolio.notePreference" class="mt-3 rounded-lg bg-primary-soft px-3.5 py-3 text-sm leading-relaxed text-primary-hover">
        <strong>From your note</strong> · {{ portfolio.notePreference }} This may reduce diversification.
      </p>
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
            <dd v-if="sleeve.holdings.length" class="text-xs text-muted">
              {{ sleeve.holdings.length }} {{ sleeve.holdings.length === 1 ? 'fund' : 'funds' }}
            </dd>
            <dd v-else-if="sleeve.cashHeld" class="text-xs text-muted">Held directly</dd>
          </div>
        </dl>
      </figure>

      <div v-if="risk" class="mt-4 text-sm leading-relaxed">
        <template v-if="historical">
          <dl class="grid grid-cols-2 gap-3 border-y border-line py-3 tabular-nums">
            <div>
              <dt class="text-xs text-muted sm:text-sm">Historical mean return</dt>
              <dd class="text-xl font-semibold text-primary-hover">{{ fmt(risk.return) }}</dd>
            </div>
            <div>
              <dt class="text-xs text-muted sm:text-sm">Estimated volatility</dt>
              <dd class="text-xl font-semibold text-primary-hover">{{ fmt(risk.volatility) }}
                <span v-if="!diversified" class="block text-xs font-normal text-muted sm:inline">of {{ fmt(risk.limit) }} budget</span>
              </dd>
            </div>
          </dl>
          <p class="mt-2 text-xs leading-relaxed text-muted">
            Annualised in USD · {{ month(risk.start) }} – {{ month(risk.end) }}.
            <template v-if="diversified">Past performance doesn’t predict future results.</template>
            <template v-else>We selected the mix using this same history.
            Future volatility and losses can exceed the budget. Returns may be lower or negative.</template>
          </p>
        </template>
        <p v-else-if="risk.objective === 'volatility'">
          These {{ count }} funds aim to reduce portfolio swings while keeping your target mix.
          The calculation considers how the funds moved together.
        </p>
        <p v-else>
          These {{ count }} funds aim to follow broad markets at your target mix.
        </p>
        <p v-if="historical && sleeves.some(s => s.cashHeld)" class="mt-1 text-xs text-muted">
          Direct cash is modelled with zero return and volatility.
        </p>
        <details v-if="!historical" class="mt-3 rounded-xl bg-primary-soft px-4 py-3">
          <summary class="cursor-pointer font-semibold text-primary-hover">
            How we chose the funds · {{ risk.volatility }}% estimated annual volatility
          </summary>
          <div class="mt-3 space-y-2">
            <p v-if="portfolio.coverage">
              We screened {{ portfolio.coverage.funds }} ETFs across {{ portfolio.coverage.sleeves }} categories.
              {{ risk.candidates }} funds matched the investment roles and your restrictions.
              We looked for the fewest funds that stayed close to the best result.
            </p>
            <p v-if="portfolio.coverage?.equityRegions === 3">
              The stock split follows the FTSE Global All Cap regional weights from 31 August 2026.
              Of the stock portion, 61.91% goes to the US, 28.09% to other developed markets and 10% to emerging markets.
            </p>
            <p v-else-if="portfolio.coverage?.equityRegions === 2">
              Eligible funds cover the US and other markets in two groups. The stock portion targets
              61.91% in the US and 38.09% internationally.
            </p>
            <p v-else>A global fund provides stock exposure because eligible regional funds were unavailable.</p>
            <p v-if="coverage?.requiredGroups">
              This mix needs at least {{ coverage.requiredGroups }} funds, one per investment role.
              <template v-if="count === coverage.requiredGroups">That was enough to meet the limit below. We favoured the lowest annual fees, then the closest result.</template>
              <template v-else>We needed extra funds to stay within the limit below.</template>
              Historical returns help estimate how funds move together. We don’t assume the past winners will keep winning.
            </p>
            <p v-if="reference">
              We compared the mix with {{ reference }}. The estimated tracking error was {{ risk.achieved }}%.
              This measures how much returns differed from that reference over time.
            </p>
            <p>
              The lowest {{ reference ? 'tracking error' : 'volatility' }} was {{ risk.minimum }}%.
              We allowed up to {{ risk.allowance }} extra percentage points to simplify the portfolio.
              Annual fund fees average {{ risk.fee }}% of the portfolio.
            </p>
            <p class="text-xs leading-relaxed text-muted">
              {{ risk.source === 'bundled' ? 'Saved' : 'Refreshed' }} USD risk data · {{ risk.observations }} daily returns
              from {{ risk.start }} to {{ risk.end }}. Volatility measures variability. Losses can exceed this figure.
              <template v-if="sleeves.some(s => s.cashHeld)">Direct cash is modelled with zero return and volatility.</template>
            </p>
          </div>
        </details>
      </div>
      <p v-else-if="portfolio.fallback" class="mt-3 text-sm text-muted">{{ portfolio.fallback }}</p>

      <p v-if="portfolio.unallocatedWeight" class="mt-4 rounded-lg bg-primary-soft px-3.5 py-3 text-sm leading-relaxed">
        <strong class="font-semibold">{{ portfolio.unallocatedWeight }}% remains unallocated.</strong>
        Your selected preferences limited which portions the catalog could fill.
      </p>

      <p v-if="sleeves.some(s => s.holdings.some(h => h.amount != null))" class="mt-4 text-xs text-muted">
        Amounts are approximate shares of your initial investment in {{ portfolio.baseCurrency }}.
      </p>
      <div class="mt-3 space-y-3">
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
          <p v-if="sleeve.key === 'fixed_income' && coverage?.bondGroups === 1"
            class="border-b border-line px-4 py-2 text-sm text-muted">
            Only one bond strategy matched your selections.
          </p>
          <div class="divide-y divide-line">
            <PortfolioHoldingCard v-for="holding in sleeve.holdings" :key="holding.ticker" :holding="holding"
              :base-currency="portfolio.baseCurrency" :diversified="diversified" />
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
