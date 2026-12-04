import tailwindcss from '@tailwindcss/vite'

export default defineNuxtConfig({
  compatibilityDate: '2026-12-01',
  devtools: { enabled: false },
  css: ['~/assets/main.css'],
  vite: {
    plugins: [tailwindcss()],
  },
  routeRules: {
    '/assessments/**': {
      headers: {
        'cache-control': 'private, no-store',
        'referrer-policy': 'no-referrer',
        'x-robots-tag': 'noindex, nofollow',
      },
    },
  },
  runtimeConfig: {
    backendUrl: 'http://127.0.0.1:8000',
    public: { localAssessmentHistory: false },
  },
})
