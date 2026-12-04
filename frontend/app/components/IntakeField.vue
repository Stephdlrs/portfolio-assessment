<script setup lang="ts">
import type { Answer, Question } from '~/intake'

const props = defineProps<{
  question: Question
  modelValue?: Answer
  error?: string
  currency?: string
}>()

const emit = defineEmits<{ 'update:modelValue': [value: Answer] }>()

const choiceLayouts: Record<string, string> = {
  withdrawalExpectation: 'max-w-xs grid-cols-2',
  portfolioPreference: 'sm:grid-cols-3',
  baseCurrency: 'grid-cols-4',
  exclusions: 'min-[24rem]:grid-cols-2',
}

const id = computed(() => `intake-${props.question.key}`)
const isCurrencyPicker = computed(() => props.question.key === 'baseCurrency')
const isPortfolioPicker = computed(() => props.question.key === 'portfolioPreference')
const amountCurrency = computed(() => props.question.type === 'amount' ? props.currency : undefined)
const describedBy = computed(() => [
  props.question.hint && `${id.value}-hint`,
  props.error && `${id.value}-error`,
].filter(Boolean).join(' ') || undefined)

function isSelected(value: string) {
  const answer = props.modelValue
  return Array.isArray(answer) ? answer.includes(value) : answer === value
}

function updateChoice(value: string, checked: boolean) {
  if (props.question.type === 'radio') {
    emit('update:modelValue', value)
    return
  }

  const selected = Array.isArray(props.modelValue) ? props.modelValue : []
  if (value === 'none') {
    emit('update:modelValue', checked ? ['none'] : [])
  } else {
    const otherChoices = selected.filter(choice => choice !== 'none' && choice !== value)
    emit('update:modelValue', checked ? [...otherChoices, value] : otherChoices)
  }
}
</script>

<template>
  <fieldset
    v-if="question.type === 'radio' || question.type === 'checkbox'"
    class="grid min-w-0 content-start gap-1.5"
    :aria-describedby="describedBy"
  >
    <legend class="mb-1.5 text-[0.9375rem] leading-snug font-semibold">{{ question.label }}</legend>
    <p v-if="question.hint" :id="`${id}-hint`" class="text-sm text-muted">{{ question.hint }}</p>

    <div class="grid" :class="[choiceLayouts[question.key], isCurrencyPicker ? 'gap-1.5' : 'gap-2.5']">
      <label
        v-for="option in question.options"
        :key="option.value"
        class="flex min-h-11 min-w-0 cursor-pointer gap-2.5 rounded-lg border border-control bg-surface py-2.5 transition-colors hover:border-primary hover:bg-primary-soft/35 has-checked:border-primary has-checked:bg-primary-soft has-checked:text-primary-hover has-aria-invalid:border-error"
        :class="[isCurrencyPicker ? 'justify-center px-1 has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-primary' : 'px-3', option.detail ? 'items-start' : 'items-center']"
      >
        <input
          :type="question.type"
          :name="question.key"
          :value="option.value"
          :checked="isSelected(option.value)"
          :required="question.type === 'radio'"
          :aria-invalid="error ? true : undefined"
          :aria-describedby="describedBy"
          class="size-4 shrink-0 cursor-pointer accent-primary"
          :class="{ 'mt-1': option.detail, 'sr-only': isCurrencyPicker }"
          @change="updateChoice(option.value, ($event.target as HTMLInputElement).checked)"
        >
        <span>
          <span class="font-semibold" :class="isPortfolioPicker ? 'text-base tabular-nums' : 'text-sm'">{{ option.label }}</span>
          <span v-if="option.detail" class="mt-0.5 block text-xs leading-relaxed text-muted sm:text-sm">{{ option.detail }}</span>
        </span>
      </label>
    </div>

    <p v-if="error" :id="`${id}-error`" class="text-sm font-semibold text-error">{{ error }}</p>
  </fieldset>

  <div v-else class="grid min-w-0 content-start gap-1.5">
    <div class="grid gap-1.5">
      <label :for="id" class="text-[0.9375rem] leading-snug font-semibold">
        {{ question.label }} <span v-if="question.optional" class="ms-1 text-xs font-normal text-muted">Optional</span>
        <span v-if="amountCurrency" class="sr-only"> in {{ amountCurrency }}</span>
      </label>
      <p v-if="question.hint" :id="`${id}-hint`" class="text-sm text-muted">{{ question.hint }}</p>
    </div>

    <div>
      <div v-if="question.type === 'select'" class="relative">
        <select
          :id="id"
          :name="question.key"
          :value="modelValue ?? ''"
          :aria-invalid="error ? true : undefined"
          :aria-describedby="describedBy"
          class="field-control appearance-none pe-8 forced-colors:appearance-auto"
          :class="{ 'text-muted': !modelValue }"
          required
          @change="emit('update:modelValue', ($event.target as HTMLSelectElement).value)"
        >
          <option value="" disabled>Choose an option</option>
          <option v-for="option in question.options" :key="option.value" :value="option.value" class="text-foreground">
            {{ option.label }}
          </option>
        </select>
        <span class="pointer-events-none absolute end-3.5 top-1/2 size-1.5 -translate-y-2/3 rotate-45 border-e-2 border-b-2 border-muted forced-colors:hidden" aria-hidden="true"></span>
      </div>

      <textarea
        v-else-if="question.type === 'textarea'"
        :id="id"
        :name="question.key"
        :value="modelValue ?? ''"
        :aria-invalid="error ? true : undefined"
        :aria-describedby="describedBy"
        class="field-control resize-y"
        rows="3"
        @input="emit('update:modelValue', ($event.target as HTMLTextAreaElement).value)"
      />

      <div v-else class="relative">
        <input
          :id="id"
          :name="question.key"
          :value="modelValue ?? ''"
          :type="question.type === 'year' ? 'text' : 'number'"
          :inputmode="question.type === 'year' ? 'numeric' : 'decimal'"
          :maxlength="question.type === 'year' ? 4 : undefined"
          :step="question.type === 'amount' ? 'any' : undefined"
          :placeholder="question.placeholder"
          :aria-invalid="error ? true : undefined"
          :aria-describedby="describedBy"
          class="field-control"
          :class="{ 'amount-input': question.type === 'amount', 'pe-16': amountCurrency }"
          required
          @input="emit('update:modelValue', ($event.target as HTMLInputElement).value)"
        >
        <span v-if="amountCurrency" aria-hidden="true" class="pointer-events-none absolute inset-y-0 end-3 flex items-center text-xs font-semibold text-muted">{{ amountCurrency }}</span>
      </div>

      <p v-if="error" :id="`${id}-error`" class="mt-1.5 text-sm font-semibold text-error">{{ error }}</p>
    </div>
  </div>
</template>
