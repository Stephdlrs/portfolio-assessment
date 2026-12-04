export type Choice = {
  value: string
  label: string
  detail?: string
}

type QuestionDetails = {
  key: string
  label: string
  hint?: string
  wide?: boolean
  optional?: boolean
  placeholder?: string
}

export type Question = QuestionDetails & (
  | { type: 'year' | 'amount' | 'textarea', allowZero?: boolean }
  | { type: 'select' | 'radio' | 'checkbox', options: Choice[] }
)

type Step = {
  title: string
  shortTitle: string
  description: string
  groups: { title?: string, questions: Question[] }[]
}

const choices = (values: Record<string, string>): Choice[] =>
  Object.entries(values).map(([value, label]) => ({ value, label }))

export const intakeSteps: Step[] = [
  {
    title: 'Your financial picture',
    shortTitle: 'Finances',
    description: 'Start with what you plan to invest and how much flexibility you have.',
    groups: [
      { title: 'Investment plan', questions: [
        {
          key: 'investmentHorizon',
          type: 'select',
          label: 'When might you need this money?',
          options: choices({ under_2: 'Under 2 years', '2_to_5': '2–5 years', '5_to_10': '5–10 years', '10_plus': '10+ years' }),
        },
        {
          key: 'baseCurrency',
          type: 'radio',
          label: 'Investment currency',
          options: choices({ USD: 'USD', AED: 'AED', EUR: 'EUR', GBP: 'GBP' }),
        },
        {
          key: 'initialInvestment',
          type: 'amount',
          label: 'Starting amount',
          placeholder: 'e.g. 10000',
        },
        {
          key: 'monthlyContribution',
          type: 'amount',
          label: 'Monthly contribution',
          placeholder: 'Enter 0 if none',
          allowZero: true,
        },
      ] },
      { title: 'Financial circumstances', questions: [
        {
          key: 'birthYear',
          type: 'year',
          label: 'Year of birth',
          placeholder: 'YYYY',
        },
        {
          key: 'emergencyFund',
          type: 'select',
          label: 'Emergency fund',
          options: choices({ none: 'None', under_3: 'Under 3 months of expenses', '3_to_6': '3–6 months of expenses', '6_plus': '6+ months of expenses' }),
        },
        {
          key: 'incomeStability',
          type: 'select',
          label: 'Income stability',
          options: choices({ salaried: 'Salaried', variable: 'Variable or commission', self_employed: 'Self-employed', no_earned_income: 'No earned income' }),
        },
        {
          key: 'shareOfLiquidNetWorth',
          type: 'select',
          label: 'Starting amount as a share of your liquid net worth',
          options: choices({ under_10: 'Under 10%', '10_to_25': '10–25%', '25_to_50': '25–50%', over_50: 'Over 50%' }),
        },
        {
          key: 'withdrawalExpectation',
          type: 'radio',
          label: 'Do you expect to withdraw more than 25% of this investment within 3 years?',
          options: choices({ yes: 'Yes', no: 'No' }),
          wide: true,
        },
      ] },
    ],
  },
  {
    title: 'Your approach to risk',
    shortTitle: 'Risk',
    description: 'Tell us what you want to achieve and how you think you’d react to a loss.',
    groups: [
      { title: 'Goals and experience', questions: [
        {
          key: 'primaryGoal',
          type: 'select',
          label: 'Primary investment goal',
          options: choices({ capital_preservation: 'Capital preservation', income: 'Income', balanced_growth: 'Balanced growth', aggressive_growth: 'Aggressive growth' }),
        },
        {
          key: 'investmentExperience',
          type: 'select',
          label: 'Investment experience',
          options: choices({ none: 'None', funds_only: 'Funds only', stocks_and_etfs: 'Individual stocks and ETFs', derivatives_or_leverage: 'Derivatives or leverage' }),
        },
      ] },
      { title: 'Comfort with losses', questions: [
        {
          key: 'reactionToDrop',
          type: 'select',
          label: 'What would you do after a 20% drop over three months?',
          options: choices({ sell_everything: 'Sell everything', sell_some: 'Sell some', hold: 'Hold', buy_more: 'Buy more' }),
        },
        {
          key: 'maximumAcceptableLoss',
          type: 'select',
          label: 'Maximum loss you could accept in one year',
          options: choices({ zero: '0%', minus_5: '−5%', minus_15: '−15%', minus_30_or_more: '−30% or more' }),
        },
        {
          key: 'portfolioPreference',
          type: 'radio',
          label: 'Which portfolio would you prefer?',
          hint: 'Compare 10-year historical examples of stock-and-bond portfolios. The worst fall is the largest drop from a previous high. Past performance does not predict future results.',
          options: [
            { value: 'A', label: 'A — 5% a year', detail: 'Worst fall from peak −19%' },
            { value: 'B', label: 'B — 10% a year', detail: 'Worst fall from peak −22%' },
            { value: 'C', label: 'C — 15% a year', detail: 'Worst fall from peak −32%' },
          ],
          wide: true,
        },
      ] },
    ],
  },
  {
    title: 'Your preferences',
    shortTitle: 'Preferences',
    description: 'Tell us what your example portfolio should take into account.',
    groups: [
      { questions: [
        {
          key: 'exclusions',
          type: 'checkbox',
          label: 'Investment preferences',
          hint: 'Select all that apply.',
          options: [
            { value: 'none', label: 'No preferences' },
            { value: 'no_crypto', label: 'Exclude crypto' },
            { value: 'sharia_only', label: 'Sharia-compliant only' },
            { value: 'esg', label: 'ESG funds only', detail: 'Environmental, social and governance criteria' },
          ],
          wide: true,
        },
        {
          key: 'additionalCircumstances',
          type: 'textarea',
          label: 'Additional notes',
          optional: true,
          wide: true,
        },
      ] },
    ],
  },
]

export type Answer = string | string[]

export function validateAnswer(question: Question, answer: Answer | undefined): string | undefined {
  if (question.optional) return

  if (question.type === 'checkbox') {
    if (!answer?.length) return 'Select at least one option, or choose No preferences.'
    return
  }

  if (question.type === 'select' || question.type === 'radio') {
    if (!question.options.some(option => option.value === answer)) return 'Choose an option.'
    return
  }

  const value = typeof answer === 'string' ? answer : ''

  if (question.type === 'year') {
    if (!/^[1-9]\d{3}$/.test(value) || Number(value) > new Date().getFullYear()) {
      return 'Enter a valid four-digit birth year.'
    }
  }

  if (question.type === 'amount') {
    const amount = Number(value)
    if (!value || !Number.isFinite(amount) || amount < 0 || (!question.allowZero && amount === 0)) {
      return question.allowZero ? 'Enter an amount of 0 or more.' : 'Enter an amount greater than 0.'
    }
  }
}
