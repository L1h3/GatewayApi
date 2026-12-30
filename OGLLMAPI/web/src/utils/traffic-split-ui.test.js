import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'

test('发布模型支持绑定级分流比例，详情面板和发布弹窗均提供入口', async () => {
  const source = await readFile(new URL('../views/PublishedModels.vue', import.meta.url), 'utf8')

  assert.match(source, /class="panel-split-bar"/)
  assert.match(source, /class="panel-provider-split"/)
  assert.match(source, /class="panel-split-input"/)
  assert.match(source, /handleTogglePanelSplit/)
  assert.match(source, /handlePanelShareChange/)
  assert.match(source, /panelSplitMode/)
  assert.match(source, /panelProviderShares/)
  assert.match(source, /class="sp-split-row"/)
  assert.match(source, /class="sp-split-input"/)
  assert.match(source, /class="mp-split-select"/)
  assert.match(source, /class="mp-binding-split"/)
  assert.match(source, /trafficModeOptions/)
  assert.match(source, /weight: splitShares\[smartProviderKey\(ch\)\]/)
  assert.match(source, /weight: splitShares\[manualBindingKey\(b\)\]/)
  assert.match(source, /function panelProviderShareHint/)
})

test('绑定权重接口带出 weight/effective_weight 并支持更新', async () => {
  const source = await readFile(
    new URL('../../../app/api/admin/published_models.py', import.meta.url),
    'utf8',
  )

  assert.match(source, /def _normalize_binding_weight\(value\)/)
  assert.match(source, /def _binding_weight_value\(mp: ModelProvider, channel: Channel \| None\)/)
  assert.match(source, /"weight": mp\.weight/)
  assert.match(source, /"effective_weight": _binding_weight_value\(mp, channel\)/)
  assert.match(source, /weight=_normalize_binding_weight\(ch_info\.get\("weight"\)\)/)
  assert.match(source, /if "weight" in item:\s*\n\s*mp\.weight = _normalize_binding_weight/)
})
