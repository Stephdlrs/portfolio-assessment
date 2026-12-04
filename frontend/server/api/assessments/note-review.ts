export default defineEventHandler((event) => {
  const { backendUrl } = useRuntimeConfig(event)
  return proxyRequest(event, new URL('/api/assessments/note-review/', backendUrl).href)
})
