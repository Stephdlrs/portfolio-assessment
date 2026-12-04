export default defineEventHandler((event) => {
  const config = useRuntimeConfig(event)
  if (!config.public.localAssessmentHistory) {
    throw createError({ statusCode: 404, statusMessage: 'Assessment history is unavailable' })
  }

  return proxyRequest(event, new URL('/api/assessments/history/', config.backendUrl).href)
})
