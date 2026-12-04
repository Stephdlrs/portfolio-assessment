<script setup lang="ts">
const { refreshHistory } = useAssessmentHistory()
const { hasDraft } = useAssessmentDraft()
const route = useRoute()
const { localAssessmentHistory } = useRuntimeConfig().public

function onStorage(event: StorageEvent) {
  if (event.key === null || event.key.includes(':assessment:')) refreshHistory()
}

onMounted(() => {
  if (localAssessmentHistory) return
  refreshHistory()
  window.addEventListener('storage', onStorage)
})
onUnmounted(() => window.removeEventListener('storage', onStorage))

useHead({
  title: 'Portfolio Assessment',
  htmlAttrs: { lang: 'en' },
})
</script>

<template>
  <a href="#main-content" class="sr-only focus:not-sr-only focus:absolute focus:z-10 focus:rounded-md focus:bg-surface focus:p-3">Skip to content</a>
  <header class="border-b border-line bg-surface">
    <div class="mx-auto flex min-h-17 max-w-5xl items-center justify-between gap-3 px-4 sm:px-8">
      <NuxtLink to="/" class="font-serif text-[1.55rem] tracking-tight text-primary-hover sm:text-[1.8rem]">Portfolio Assessment</NuxtLink>
      <nav aria-label="Main navigation" class="flex items-center gap-2 text-sm font-semibold sm:gap-4">
        <NuxtLink to="/" class="rounded-md px-2 py-2 text-muted hover:text-primary sm:px-3" :class="{ 'bg-primary-soft text-primary': route.path === '/' }">History</NuxtLink>
        <NuxtLink to="/assessments/new" class="rounded-md border border-line px-2.5 py-2 text-primary hover:bg-primary-soft sm:px-3.5" :class="{ 'border-primary/35 bg-primary-soft': route.path === '/assessments/new' }" :aria-label="hasDraft ? 'Continue assessment' : 'New assessment'">
          <template v-if="hasDraft">Continue<span class="hidden min-[25rem]:inline"> assessment</span></template>
          <template v-else>New assessment</template>
        </NuxtLink>
      </nav>
    </div>
  </header>

  <NuxtPage />
</template>
