import { ref } from 'vue'

/**
 * 后端分页：每次只向接口要当前这一页的数据。
 *
 * @param load  请求函数，收到 { page, page_size }，要返回 { items, total }
 * @param size  每页几条
 */
export function usePagedList(load, size) {
  const items = ref([]) // 当前这一页的数据
  const total = ref(0) // 总条数（接口返回的，不是本页的）
  const page = ref(1)
  const loading = ref(false)

  /** 取第 target 页；不传就是重新取当前页 */
  async function fetchPage(target = page.value) {
    loading.value = true
    try {
      const data = await load({ page: target, page_size: size })
      page.value = target
      items.value = data.items
      total.value = data.total
    } catch {
      // 错误提示已在拦截器里弹出
    } finally {
      loading.value = false
    }
  }

  /** 数据变了之后重新取当前页；如果这一页已经被删空了，就退回上一页 */
  async function reload() {
    await fetchPage()
    if (!items.value.length && page.value > 1) await fetchPage(page.value - 1)
  }

  // 点分页条：取那一页，然后回到页面顶部
  function go(next) {
    return fetchPage(next).then(() => window.scrollTo({ top: 0 }))
  }

  return { items, total, page, loading, fetchPage, reload, go }
}
