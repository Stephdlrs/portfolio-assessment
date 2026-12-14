// The assignment defines these five display levels in ascending risk order.
export const riskLevels = [
  'Conservative',
  'Moderately conservative',
  'Balanced',
  'Growth',
  'Aggressive',
] as const

export type AssessmentReceipt = {
  id: string
  createdAt: string
  profile: string
}

export function formatAssessmentDate(date: string) {
  return new Intl.DateTimeFormat('en-GB', { dateStyle: 'long', timeZone: 'UTC' }).format(new Date(date))
}

export type RiskScore = {
  score: number
  maxScore: number
  rawProfile: string
  profile: string
  breakdown: {
    field: string
    label: string
    points: number
    weight: number
    awarded: number
    available: number
  }[]
  caps: { field: string, profile: string, reason: string }[]
}

export type PortfolioHolding = {
  ticker: string
  amount?: string
  selectionSummary?: string
  strategy?: string
  historicalMean?: number
  role?: string
  name: string
  weight: number
  currency: string
  expenseRatio: number | null
  reason: string
  selectionReasons?: string[]
  market: {
    last_close: number
    last_close_date: string
    return_1y_pct: number | null
    return_3y_annualised_pct: number | null
    volatility_1y_pct: number | null
    max_drawdown_3y_pct: number | null
    source: 'yfinance' | 'bundled_snapshot'
  } | null
}

export type PortfolioSleeve = {
  key: 'equity' | 'fixed_income' | 'cash_like'
  label: string
  targetWeight: number
  unallocatedWeight: number
  cashHeld?: { amount: string, weight: number, reason: string }
  holdings: PortfolioHolding[]
}

export type SavedPortfolio = {
  allocationVersion: string
  notePreference?: string
  fallback?: string
  coverage?: {
    funds: number
    sleeves: number
    equityRegions: number
    bondGroups?: number
    requiredGroups?: number
    decisions?: Array<{
      key: string
      label: string
      policy: string
      total: number
      candidates: number
      selected: number
      reason: string
    }>
  }
  risk?: {
    objective: 'volatility' | 'tracking' | 'historical_return' | 'diversified'
    return?: number
    bestReturn?: number
    onePerRoleReturn?: number | null
    weightedVolatility?: number
    limit?: number
    volatility: number
    minimum?: number
    achieved?: number
    allowance: number
    candidates: number
    observations: number
    fee: number
    start: string
    end: string
    source: 'bundled' | 'refresh'
    benchmark?: Record<string, number>
  }
  baseCurrency: string
  sleeves: PortfolioSleeve[]
  unallocatedWeight: number
  unavailableReason: string | null
}

export type SavedAssessment = {
  id: string
  createdAt: string
  result: {
    profile: string
    explanation: string
    scoringVersion: string
    capacity: RiskScore
    tolerance: RiskScore
    portfolio?: SavedPortfolio
  }
}
