export default defineEventHandler((event) => {
  const { backendUrl } = useRuntimeConfig(event)
  return $fetch<{ status: string }>('/api/health/', { baseURL: backendUrl })
})
