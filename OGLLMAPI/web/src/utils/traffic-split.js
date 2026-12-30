/**
 * 发布模型内的渠道分流比例计算。
 *
 * 权重优先级：绑定级 weight > 渠道 channel_weight > 1。
 * 界面按百分比展示；写回时直接使用百分比作为整数权重，路由侧会再归一化。
 */

export function effectiveBindingWeight(row) {
  const explicit = Number(row?.weight)
  if (Number.isFinite(explicit) && explicit > 0) return explicit
  const channel = Number(row?.channel_weight)
  return Number.isFinite(channel) && channel > 0 ? channel : 1
}

function distributeRemainder(raw, total) {
  const floors = raw.map(value => Math.floor(value))
  let remainder = total - floors.reduce((sum, value) => sum + value, 0)
  const order = raw
    .map((value, index) => ({ index, fraction: value - Math.floor(value) }))
    .sort((a, b) => b.fraction - a.fraction || a.index - b.index)
  for (let i = 0; i < order.length && remainder > 0; i += 1) {
    floors[order[i].index] += 1
    remainder -= 1
  }
  return floors
}

export function splitPercentages(rows, weightOf = effectiveBindingWeight) {
  if (!rows.length) return {}
  const weights = rows.map(row => Math.max(0, Number(weightOf(row)) || 0))
  const total = weights.reduce((sum, value) => sum + value, 0)
  const values = total > 0
    ? distributeRemainder(weights.map(weight => weight / total * 100), 100)
    : distributeRemainder(weights.map(() => 100 / rows.length), 100)
  return rows.reduce((result, row, index) => {
    result[row.id] = values[index]
    return result
  }, {})
}

export function rebalancePercentages(rows, changedId, nextValue, weightOf = effectiveBindingWeight) {
  if (!rows.length) return {}
  if (rows.length === 1) return { [rows[0].id]: 100 }

  const weights = rows.map(row => Math.max(1, Number(weightOf(row)) || 1))
  const changed = Math.max(1, Math.min(100 - (rows.length - 1), Math.round(Number(nextValue) || 1)))
  const remaining = 100 - changed

  const otherIndexes = rows.map((row, index) => index).filter(index => rows[index].id !== changedId)
  const otherTotal = otherIndexes.reduce((sum, index) => sum + weights[index], 0)
  const otherRaw = otherIndexes.map(index => (
    otherTotal > 0 ? remaining * weights[index] / otherTotal : remaining / otherIndexes.length
  ))
  const otherValues = distributeRemainder(otherRaw, remaining)

  // 每个剩余渠道至少保留 1%，从占比最大的渠道里扣减，保证总和仍是 100。
  let deficit = 0
  otherValues.forEach((value, position) => {
    if (value < 1) {
      deficit += 1 - value
      otherValues[position] = 1
    }
  })
  while (deficit > 0) {
    let largest = 0
    for (let i = 1; i < otherValues.length; i += 1) {
      if (otherValues[i] > otherValues[largest]) largest = i
    }
    if (otherValues[largest] <= 1) break
    otherValues[largest] -= 1
    deficit -= 1
  }

  const result = { [changedId]: changed }
  otherIndexes.forEach((index, position) => {
    result[rows[index].id] = otherValues[position]
  })
  return result
}
