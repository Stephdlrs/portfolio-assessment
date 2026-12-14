<script setup lang="ts">
import type { PortfolioHolding } from '~/assessment'

const { holding, baseCurrency, diversified } = defineProps<{
  holding: PortfolioHolding
  baseCurrency: string
  diversified: boolean
}>()

const purposes: Record<string, string> = {
  'US stocks': 'Gives the portfolio exposure to US companies.',
  'Developed markets outside the US': 'Spreads your stock allocation across developed markets outside the US.',
  'Emerging markets': 'Adds companies in emerging economies alongside developed markets.',
  'Stocks outside the US': 'Diversifies the stock allocation beyond the US.',
  'Global stocks': 'Combines domestic and international stocks in one fund.',
  'Broad bonds': 'Provides exposure to a range of bonds in a single fund.',
  'Short-term or floating-rate Treasuries': 'Provides Treasury exposure for the cash-like portion of your portfolio.',
  'Broad US bonds': 'Provides broad US bond exposure across issuers and maturities.',
  'US government bonds': 'Adds US Treasury exposure to the bond allocation.',
  'Inflation-linked bonds': 'Adds bonds whose principal adjusts with inflation.',
  'Corporate bonds': 'Adds exposure to debt issued by companies.',
  'Sharia-compliant fixed income': 'Uses sukuk to fill the fixed-income allocation under your Sharia preference.',
  'Short-term Treasury bills': 'Uses short-term US Treasury bills for the cash-like portion of your portfolio.',
}
const amount = computed(() => holding.amount == null ? null : new Intl.NumberFormat('en-US', {
  style: 'currency', currency: baseCurrency, minimumFractionDigits: 0, maximumFractionDigits: 2,
}).format(Number(holding.amount)))

const percent = new Intl.NumberFormat('en', { style: 'percent', maximumFractionDigits: 2 })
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
    <summary class="disclosure flex min-h-16 cursor-pointer items-center justify-between gap-2 rounded-lg px-3 py-2 hover:bg-primary-soft/40 focus-visible:outline-offset-[-3px] sm:gap-4 sm:px-4">
      <span class="min-w-0">
        <span class="block font-semibold text-primary-hover sm:inline">{{ holding.ticker }}</span>
        <span v-if="holding.role" class="block text-xs text-primary sm:ms-2 sm:inline sm:text-sm">{{ holding.role }}<template v-if="holding.strategy"> · {{ holding.strategy }}</template></span>
        <span class="mt-0.5 text-sm text-muted sm:block" :class="{ hidden: holding.role }">{{ holding.name }}</span>
      </span>
      <span class="flex shrink-0 items-center gap-2 sm:gap-4">
        <span class="text-right tabular-nums">
          <span class="block text-sm font-semibold text-primary-hover">{{ holding.weight }}%</span>
          <span v-if="amount" class="block text-xs text-muted sm:text-sm">{{ amount }}</span>
        </span>
        <span class="me-1 size-2 rotate-45 border-e-2 border-b-2 border-current text-primary group-open:rotate-225" aria-hidden="true"></span>
      </span>
    </summary>
    <div class="space-y-3.5 border-t border-line px-3 pt-3 pb-4 sm:px-4">
      <p v-if="holding.role" class="text-sm font-semibold sm:hidden">{{ holding.name }}</p>
      <p v-if="diversified && holding.role" class="text-sm leading-relaxed">
        <strong>Why this fund?</strong> {{ purposes[holding.role] ?? holding.role }} {{ holding.selectionSummary }}
      </p>
      <p v-else class="text-sm leading-relaxed">{{ holding.reason }}</p>
      <ul v-if="holding.selectionReasons?.length" class="list-disc space-y-1 ps-4 text-xs leading-relaxed text-muted">
        <li v-for="reason in holding.selectionReasons" :key="reason">{{ reason }}</li>
      </ul>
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
          <dt class="text-muted">3-year annualised return</dt>
          <dd class="font-medium tabular-nums">{{ metricPercent(market?.return_3y_annualised_pct) }}</dd>
        </div>
        <div>
          <dt class="text-muted">Max drawdown (up to 3 years)</dt>
          <dd class="font-medium tabular-nums">{{ metricPercent(market?.max_drawdown_3y_pct) }}</dd>
        </div>
        <div>
          <dt class="text-muted">1-year volatility</dt>
          <dd class="font-medium tabular-nums">{{ metricPercent(market?.volatility_1y_pct) }}</dd>
        </div>
        <div>
          <dt class="text-muted">Annual fund fee</dt>
          <dd class="font-medium tabular-nums">{{ metricPercent(holding.expenseRatio) }}</dd>
        </div>
      </dl>
      <p v-if="market" class="text-xs leading-relaxed text-muted">
        {{ market.source === 'yfinance' ? 'Yahoo Finance' : 'Bundled snapshot' }} · {{ marketDate }}
      </p>
      <p v-else class="text-xs text-muted">Market data was unavailable when this assessment was saved.</p>
    </div>
  </details>
</template>
