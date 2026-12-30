/**
 * 移动一个模型渠道绑定，并将路由优先级连续编号。
 * priority 越小越优先，返回全新数组，不修改调用方的列表。
 */
export function moveProviderBinding(bindings, providerId, direction) {
  const currentIndex = bindings.findIndex(item => item.id === providerId)
  const targetIndex = currentIndex + direction

  if (currentIndex < 0 || targetIndex < 0 || targetIndex >= bindings.length) {
    return bindings
  }

  const reordered = bindings.map(item => ({ ...item }))
  const [provider] = reordered.splice(currentIndex, 1)
  reordered.splice(targetIndex, 0, provider)

  return reordered.map((item, priority) => ({ ...item, priority }))
}
