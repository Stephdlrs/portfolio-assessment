export default defineEventHandler((event) => {
  const id = getRouterParam(event, 'id') ?? ''
  if (!/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/.test(id)) {
    throw createError({ statusCode: 404, statusMessage: 'Assessment not found' })
  }

  const { backendUrl } = useRuntimeConfig(event)
  return proxyRequest(event, new URL(`/api/assessments/${id}/`, backendUrl).href)
})
