<script setup lang="ts">
import type { PortfolioHolding } from '~/assessment'

const { holding } = defineProps<{ holding: PortfolioHolding }>()

const percent = new Intl.NumberFormat('en', { style: 'percent', maximumFractionDigits: 4 })
const metricPercent = (value: number | null | undefined) => value == null ? 'Unavailable' : percent.format(value / 100)
const market = computed(() => holding.market)
const marketDate = computed(() => market.value && new Intl.DateTimeFormat('en-GB', {
  dateStyle: 'medium', timeZone: 'UTC',
}).format(new Date(market.value.last_close_date)))
const closingPrice = computed(() => market.value && new Intl.NumberFormat('en', {
  style: 'currency', currency: holding.currency, currencyDisplay: 'code',
}).format(market.value.last_close))
</script>

<template>
  <details class="group">
    <summary class="disclosure flex min-h-16 cursor-pointer items-center justify-between gap-3 rounded-lg px-3 py-2.5 hover:bg-primary-soft/40 focus-visible:outline-offset-[-3px] sm:gap-4 sm:px-4">
      <span class="min-w-0">
        <span class="font-semibold text-primary-hover">{{ holding.ticker }}</span>
        <span class="mt-0.5 block text-xs leading-relaxed text-muted sm:text-sm">{{ holding.name }}</span>
      </span>
      <span class="flex shrink-0 items-center gap-3 sm:gap-4">
        <span class="text-right">
          <span class="block text-sm font-semibold text-primary-hover tabular-nums">{{ holding.weight }}%</span>
          <span class="block text-xs text-muted">of portfolio</span>
        </span>
        <span class="me-1 size-2 rotate-45 border-e-2 border-b-2 border-current text-primary group-open:rotate-225" aria-hidden="true"></span>
      </span>
    </summary>
    <div class="space-y-3.5 border-t border-line px-3 pt-3 pb-4 sm:px-4">
      <p class="text-sm leading-relaxed">{{ holding.reason }}</p>
      <dl class="grid grid-cols-2 gap-x-3 gap-y-3 text-sm sm:grid-cols-3">
        <div>
          <dt class="text-muted">Last close</dt>
          <dd class="font-medium tabular-nums">{{ closingPrice ?? 'Unavailable' }}</dd>
        </div>
        <div>
          <dt class="text-muted">1-year return</dt>
          <dd class="font-medium tabular-nums">{{ metricPercent(market?.return_1y_pct) }}</dd>
        </div>
        <div>
          <dt class="text-muted">3-year return per year</dt>
          <dd class="font-medium tabular-nums">{{ metricPercent(market?.return_3y_annualised_pct) }}</dd>
        </div>
        <div>
          <dt class="text-muted">Largest drop from a peak (up to 3 years)</dt>
          <dd class="font-medium tabular-nums">{{ metricPercent(market?.max_drawdown_3y_pct) }}</dd>
        </div>
        <div>
          <dt class="text-muted">Annualised volatility (1 year)</dt>
          <dd class="font-medium tabular-nums">{{ metricPercent(market?.volatility_1y_pct) }}</dd>
        </div>
        <div>
          <dt class="text-muted">Annual fund fee</dt>
          <dd class="font-medium tabular-nums">{{ metricPercent(holding.expenseRatio) }}</dd>
        </div>
      </dl>
      <p v-if="market" class="text-xs leading-relaxed text-muted">
        {{ market.source === 'yfinance' ? 'Yahoo Finance' : 'Bundled snapshot' }} · {{ marketDate }}. Past performance doesn’t predict future results.
      </p>
      <p v-else class="text-xs text-muted">Market data was unavailable when this assessment was saved.</p>
    </div>
  </details>
</template>
