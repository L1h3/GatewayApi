import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import {
  channelCostLabel,
  editableChannelPricingMode,
  maxChannelCostReference,
} from './channel-model-costs.js'

test('渠道后台不再暴露 Azure 或价格同步入口', async () => {
  const [channelsSource, adaptersSource] = await Promise.all([
    readFile(new URL('../views/Channels.vue', import.meta.url), 'utf8'),
    readFile(new URL('./adapter-profiles.js', import.meta.url), 'utf8'),
  ])

  assert.doesNotMatch(channelsSource, /同步价格/)
  assert.doesNotMatch(channelsSource, /价格同步/)
  assert.doesNotMatch(adaptersSource, /Azure OpenAI/)
})

test('发布页只将渠道成本作为参考，不再把它称为可编辑的供应商成本', async () => {
  const source = await readFile(new URL('../views/PublishedModels.vue', import.meta.url), 'utf8')

  assert.match(source, /已绑定渠道实际结算成本/)
  assert.match(source, /人工已确认/)
  assert.match(source, /channelCostConfirmed\(channel\)/)
  assert.match(source, /await loadPublished\(\)/)
  assert.match(source, /editingChannelReferences\.value = providerChannels\(latestRow\)/)
  assert.match(source, /渠道计价单位与发布模型不一致/)
  assert.match(source, /channelCostReferenceText\(b\)/)
  assert.match(source, /channelCostConfirmed\(ch\)/)
  assert.match(source, /return channelCostConfirmed\(ch\)/)
  assert.match(source, /缓存创建平台售价/)
  assert.match(source, /缓存命中平台售价/)
  assert.match(source, /取最高成本做风险校验/)
  assert.match(source, /target\.sale_per_second = suggestedSale/)
  assert.doesNotMatch(source, /原厂公开参考价（价格上限）/)
  assert.doesNotMatch(source, /function cappedSuggestedSale/)
  assert.doesNotMatch(source, /不能高于原厂公开参考价/)
  assert.doesNotMatch(source, /target\.sale_cache_creation = cappedSuggestedSale/)
  assert.doesNotMatch(source, /target\.sale_cache_read = cappedSuggestedSale/)
  assert.doesNotMatch(source, /供应商成本/)
})

test('模型详情抽屉扩大展示区域并让价格与绑定信息可换行', async () => {
  const source = await readFile(new URL('../views/PublishedModels.vue', import.meta.url), 'utf8')

  assert.match(source, /class="published-model-detail-drawer"/)
  assert.match(source, /size="min\(720px, calc\(100vw - 32px\)\)"/)
  assert.match(source, /class="channel-cost-reference-list panel-channel-cost-list"/)
  assert.match(source, /v-for="part in detailPriceParts\(selectedModel, 'market'\)"/)
  assert.match(source, /v-for="part in detailPriceParts\(selectedModel, 'sale'\)"/)
  assert.match(source, /v-for="part in channelCostParts\(channel\)"/)
  assert.match(source, /function detailPriceParts\(row, type\)/)
  assert.match(source, /function channelCostParts\(channel\)/)
  assert.match(source, /\.pricing-rule-row \{[\s\S]*gap: 16px/)
  assert.match(source, /\.pr-value \{[\s\S]*overflow-wrap: anywhere/)
  assert.match(source, /\.pr-price-list \{[\s\S]*grid-template-columns: repeat\(2, minmax\(120px, 1fr\)\)/)
  assert.match(source, /\.channel-cost-price-parts \{[\s\S]*grid-template-columns: repeat\(2, minmax\(0, 1fr\)\)/)
  assert.match(source, /\.channel-cost-price-part \{[\s\S]*display: inline-flex/)
  assert.match(source, /\.channel-cost-price-part strong \{[\s\S]*grid-area: auto/)
  assert.match(source, /\.panel-channel-cost-list \.channel-cost-reference-row > strong \{/)
  assert.doesNotMatch(source, /\.panel-channel-cost-list \.channel-cost-reference-row strong \{/)
  assert.match(source, /\.panel-channel-cost-list \.channel-cost-reference-row \{[\s\S]*grid-template-areas:[\s\S]*"name model mode status"[\s\S]*"price price price price";/)
  assert.match(source, /class="panel-provider-actions"/)
  assert.match(source, /\.panel-provider-row \{[\s\S]*grid-template-areas:[\s\S]*"status main actions";/)
  assert.match(source, /\.panel-provider-row \{[\s\S]*display: grid/)
  assert.match(source, /\.panel-provider-actions \{[\s\S]*grid-area: actions/)
  assert.match(source, /\.panel-provider-upstream \{ max-width: 260px; \}/)
  assert.doesNotMatch(source, /<span class="pr-value pr-cap">\{\{ marketPriceText\(selectedModel\) \}\}<\/span>/)
})

test('发布弹窗火热标签靠近限时售价且渠道分成风控结构清晰', async () => {
  const source = await readFile(new URL('../views/PublishedModels.vue', import.meta.url), 'utf8')

  const riskIndex = source.indexOf(`<div class="sp-section commission-risk-box" :class="{ 'is-enabled': smartCommissionRiskEnabled }">`)
  const hotIndex = source.indexOf('<div class="hot-config-box compact">', riskIndex)
  const limitedSaleIndex = source.indexOf('<div class="sp-section limited-sale-box">', hotIndex)

  assert.ok(riskIndex > -1)
  assert.ok(hotIndex > riskIndex)
  assert.ok(limitedSaleIndex > hotIndex)
  assert.match(source, /const smartContractDetailsOpen = ref\(false\)/)
  assert.match(source, /const editingContractDetailsOpen = ref\(false\)/)
  assert.match(source, /const smartContractDetailsVisible = computed/)
  assert.match(source, /const editingContractDetailsVisible = computed/)
  assert.match(source, /v-if="smartContractDetailsVisible && smartContractRows\.length"/)
  assert.match(source, /v-if="editingContractDetailsVisible && editingContractRows\.length"/)
  assert.match(source, /smartContractDetailsOpen = !smartContractDetailsOpen/)
  assert.match(source, /editingContractDetailsOpen = !editingContractDetailsOpen/)
  assert.match(source, /const smartCommissionRiskEnabled = ref\(false\)/)
  assert.match(source, /const editingCommissionRiskEnabled = ref\(false\)/)
  assert.match(source, /const manualCommissionRiskEnabled = ref\(false\)/)
  assert.match(source, /<template v-if="smartCommissionRiskEnabled">/)
  assert.match(source, /<template v-if="editingCommissionRiskEnabled">/)
  assert.match(source, /<template v-if="manualCommissionRiskEnabled">/)
  assert.match(source, /@change="handleCommissionRiskToggle\(smartPublishForm, \$event\)"/)
  assert.match(source, /@change="handleCommissionRiskToggle\(form, \$event\)"/)
  assert.match(source, /@change="handleCommissionRiskToggle\(manualPublishForm, \$event\)"/)
  assert.match(source, /commissionCapPayloadRate\(smartPublishForm, smartCommissionRiskEnabled\.value\)/)
  assert.match(source, /commissionCapPayloadRate\(form, editingCommissionRiskEnabled\.value\)/)
  assert.match(source, /commissionCapPayloadRate\(manualPublishForm, manualCommissionRiskEnabled\.value\)/)
  assert.match(source, /class="commission-risk-grid"/)
  assert.match(source, /开启后配置渠道分成比例。/)
  assert.match(source, /按模型毛利限制渠道分成比例。/)
  assert.match(source, /保本上限/)
  assert.match(source, /实际结算比例/)
  assert.match(source, /取模型分成比例与保本上限的较低值/)
  assert.match(source, /\.commission-risk-grid \{/)
  assert.match(source, /grid-template-columns: minmax\(0, 1fr\) minmax\(0, 1fr\)/)
  assert.doesNotMatch(source, /价格展示与用户售价/)
  assert.doesNotMatch(source, /展示顺序为原厂参考价/)
})

test('模型管理列表操作收敛并使用双列智能发现卡片', async () => {
  const source = await readFile(new URL('../views/PublishedModels.vue', import.meta.url), 'utf8')

  assert.match(source, /class="data-table published-models-table"/)
  assert.match(source, /<col class="pm-col-type" \/>/)
  assert.match(source, /<col class="pm-col-actions" \/>/)
  assert.match(source, /\.published-models-table \.pm-col-provider \{ width: 14%; \}/)
  assert.match(source, /\.published-models-table \.pm-col-actions \{ width: 10%; \}/)
  assert.match(source, /class="center row-actions-cell"/)
  assert.match(source, /class="row-actions" aria-label="模型操作"/)
  assert.match(source, /:class="row\.category">\{\{ categoryLabel\(row\.category\) \}\}/)
  assert.match(source, /:class="selectedModel\.category">\{\{ categoryLabel\(selectedModel\.category\) \}\}/)
  assert.match(source, /:class="m\.category">\{\{ categoryLabel\(m\.category\) \}\}/)
  assert.match(source, /class="view-tab-list"/)
  assert.match(source, /v-if="viewMode === 'discover'" class="view-tab-actions"[\s\S]{0,320}class="toolbar-control toolbar-search-input"[\s\S]{0,320}v-model="discoverChannelFilter"/)
  assert.match(source, /class="toolbar-control toolbar-select toolbar-status-select"/)
  assert.match(source, /v-else class="view-tab-actions"[\s\S]{0,520}class="toolbar-button" @click="handleRecheck"/)
  assert.match(source, /class="toolbar-button" @click="handleExportPublished"/)
  assert.match(source, /\.toolbar-control,\n\.toolbar-button,\n\.toolbar-toggle \{\n  height: 34px;/)
  assert.match(source, /\.toolbar-search-input \{\n  width: 220px;/)
  assert.doesNotMatch(source, /<option value="multi">/)
  assert.doesNotMatch(source, /discoverFilter\.value === 'multi'/)
  assert.match(source, /批量安全检测/)
  assert.match(source, /class="recheck-result-strip"/)
  assert.match(source, /latestRecheckResult/)
  assert.match(source, /RECHECK_RESULT_STORAGE_KEY/)
  assert.match(source, /loadStoredRecheckResult/)
  assert.match(source, /setLatestRecheckResult\(\{\s*\.\.\.res,/)
  assert.match(source, /checked_at: new Date\(\)\.toISOString\(\)/)
  assert.match(source, /const derivedRecheckResult = computed/)
  assert.match(source, /Boolean\(currentRecheckResult\.value\)/)
  assert.match(source, /所有已检测模型可用/)
  assert.match(source, /const recheckOkCount = computed/)
  assert.match(source, /const model = findPublishedModel\(item\.model_id\)/)
  assert.match(source, /status === 'ok' \? null/)
  assert.match(source, /recheckUntestedResults/)
  assert.match(source, /只看未验证/)
  assert.match(source, /openRecheckModel\(item\)/)
  assert.match(source, /recheckResultHelp/)
  assert.match(source, /模型探测/)
  assert.match(source, /真实探测确认/)
  assert.match(source, /confirmRealMediaProbe/)
  assert.match(source, /modelStatusLabel\(row\.test_status\)/)
  assert.match(source, /justify-content: center/)
  assert.match(source, /width: max-content/)
  assert.match(source, /display: flex;\n  flex-wrap: wrap/)
  assert.match(source, /grid-template-columns: repeat\(2, minmax\(0, 1fr\)\)/)
  assert.match(source, /align-items: stretch/)
  assert.match(source, /display: flex; flex-direction: column/)
  assert.match(source, /<el-tooltip\s+v-if="chTestStatus\(ch\) === 'error'"/)
  assert.match(source, /:content="chTestTitle\(ch\)"/)
  assert.match(source, /popper-class="test-error-tooltip"/)
  assert.match(source, /class="test-btn error"/)
  assert.match(source, /:title="chTestTitle\(ch\)"/)
  assert.match(source, /已有发布模型 →/)
  assert.match(source, /不代表下方每个候选渠道都已绑定/)
  assert.match(source, /部分候选渠道未绑定/)
  assert.match(source, />当前绑定</)
  assert.match(source, />候选未绑定</)
  assert.match(source, /:title="supportChannelLine\(ch\)"/)
  assert.match(source, /function supportChannelLine\(ch = \{\}\)/)
  assert.match(source, /渠道 SKU \$\{ch\.channel_sku\}/)
  assert.match(source, /上游模型 \$\{ch\.upstream_model\}/)
  assert.doesNotMatch(source, /已发布 →/)
  assert.match(source, /function stripDiagnosticIds\(message\)/)
  assert.match(source, /function channelFailureReason\(ch\)/)
  assert.match(source, /request\\s\*id/)
  assert.match(source, /traceid/)
  assert.match(source, />\s*重测\s*<\/button>/)
  assert.doesNotMatch(source, /@click="showManualPublish"[\s\S]{0,160}手动聚合发布/)
  assert.doesNotMatch(source, /class="discover-channel-error"/)
  assert.doesNotMatch(source, /失败原因：{{ channelFailureReason\(ch\) }}/)
  assert.doesNotMatch(source, /showSmartTestConfigAction/)
  assert.doesNotMatch(source, /saveSmartTestConfig/)
  assert.doesNotMatch(source, /debug-config-btn/)
  assert.doesNotMatch(source, /调试参数/)
  assert.doesNotMatch(source, /调整参数/)
  assert.doesNotMatch(source, /联调配置/)
  assert.doesNotMatch(source, /批量检测/)
  assert.doesNotMatch(source, /这里仅显示刚才的连通性检测/)
})

test('智能发现卡片使用轻量面板视觉', async () => {
  const source = await readFile(new URL('../views/PublishedModels.vue', import.meta.url), 'utf8')

  assert.match(source, /\.discover-card \{[\s\S]*border: 1px solid #e5e7eb/)
  assert.match(source, /\.discover-card \{[\s\S]*border-radius: 8px/)
  assert.match(source, /\.discover-card \{[\s\S]*box-shadow: none/)
  assert.match(source, /\.discover-card\.multi-channel \{[\s\S]*border-color: #e5e7eb/)
  assert.match(source, /\.discover-card\.multi-channel \{[\s\S]*box-shadow: none/)
  assert.match(source, /\.discover-channel-row \{[\s\S]*border-bottom: 1px solid #f1f5f9/)
  assert.match(source, /\.discover-channel-row \{[\s\S]*background: transparent/)
  assert.match(source, /\.discover-card \.provider-tag \{[\s\S]*background: #fff !important/)
  assert.match(source, /\.upstream-hint \{[\s\S]*background: transparent/)
  assert.match(source, /\.discover-test-summary \{[\s\S]*background: #fff/)
  assert.doesNotMatch(source, /\.discover-card \{[\s\S]{0,220}border-radius: 12px/)
  assert.doesNotMatch(source, /\.discover-card\.multi-channel \{[\s\S]{0,160}rgba\(216, 205, 255/)
  assert.doesNotMatch(source, /\.discover-card \.provider-tag \{[\s\S]{0,160}#f4efff/)
  assert.doesNotMatch(source, /\.upstream-hint \{[\s\S]{0,160}#fff7ed/)
})

test('智能发现渠道行使用渠道 SKU ID 作为稳定 key', async () => {
  const source = await readFile(new URL('../views/PublishedModels.vue', import.meta.url), 'utf8')

  assert.match(source, /:key="ch\.channel_model_id \|\| ch\.id \|\| `\$\{ch\.channel_id\}:\$\{ch\.upstream_model \|\| ch\.model_name\}`"/)
  assert.doesNotMatch(source, /:key="ch\.channel_id \+ ch\.upstream_model"/)
})

test('智能发布按模型调用规范锁定平台入口，长耗时图片走异步任务', async () => {
  const source = await readFile(new URL('../views/PublishedModels.vue', import.meta.url), 'utf8')

  assert.match(source, /endpointTypeForProtocolProfile/)
  assert.match(source, /const smartContractEndpointType = computed/)
  assert.match(source, /const smartSelectedEndpointType = computed/)
  assert.match(source, /const smartEffectiveEndpointType = computed/)
  assert.match(source, /const smartEndpointTypeOptions = computed/)
  assert.match(source, /:options="smartEndpointTypeOptions"/)
  assert.match(source, /:disabled="smartEndpointLocked"/)
  assert.match(source, /const selectedContractProfile = contractProfileFromChannels\(selectedChannels\)/)
  assert.match(source, /const contractEndpointType = endpointTypeForProtocolProfile\(selectedContractProfile\)/)
  assert.match(source, /endpoint_type: contractEndpointType \|\| published\?\.endpoint_type/)
  assert.match(source, /const effectiveEndpointType = smartEffectiveEndpointType\.value \|\| smartPublishForm\.endpoint_type/)
  assert.match(source, /endpoint_type: effectiveEndpointType/)
  assert.match(source, /endpoint_type: ch\.endpoint_type \|\| effectiveEndpointType/)
})

test('渠道模型列表明确区分同步参考成本与人工已确认成本', async () => {
  const source = await readFile(new URL('../views/Channels.vue', import.meta.url), 'utf8')

  assert.match(source, /同步参考 · 待确认/)
  assert.match(source, /人工已确认/)
  assert.match(source, /channelCostSourceHint/)
  assert.match(source, /保存即标记为“人工已确认”/)
  assert.match(source, /缓存创建价格 \(¥\/1M\)/)
  assert.match(source, /缓存命中价格 \(¥\/1M\)/)
})

test('渠道模型列表仅以显式发布展示名称为优先，默认同名发布 ID 时仍以渠道 SKU 作为默认对外名称', async () => {
  const source = await readFile(new URL('../views/Channels.vue', import.meta.url), 'utf8')

  assert.match(source, /对外展示名称/)
  assert.match(source, /const hasCustomDisplayName = displayName && displayName !== publishedModelId/)
  assert.match(source, /model\?\.model_name \|\| publishedModelId \|\| model\?\.upstream_model/)
  assert.match(source, /对外调用名（API Model ID）：\$\{model\.bound_to\}/)
  assert.match(source, /上游真实模型名：\$\{model\.upstream_model\}/)
  assert.match(source, /渠道 SKU：\$\{model\.model_name\}/)
  assert.match(source, /渠道 SKU（默认对外模型名称）/)
  assert.match(source, /建议聚合名（可选）/)
  assert.match(source, /建议聚合名：\$\{model\.public_model_key\}/)
})

test('实际渠道结算成本按保存的计费单位展示，并以最高实际成本给出保守定价参考', () => {
  assert.equal(channelCostLabel({ pricing_mode: 'request', price_per_request: 0.2 }), '¥0.2000/次')
  assert.equal(channelCostLabel({ pricing_mode: 'second', price_per_second: 0.12 }), '¥0.1200/秒')
  assert.equal(
    channelCostLabel({ pricing_mode: 'token', input_price: 1.2, output_price: 2.4 }),
    '输入 ¥1.2000/1M · 输出 ¥2.4000/1M',
  )
  assert.equal(
    channelCostLabel({
      pricing_mode: 'token', input_price: 1.2, output_price: 2.4,
      cache_creation_price: 1.5, cache_read_price: 0.12,
    }),
    '输入 ¥1.2000/1M · 输出 ¥2.4000/1M · 写入 ¥1.5000/1M · 命中 ¥0.1200/1M',
  )

  assert.deepEqual(
    maxChannelCostReference([
      { pricing_mode: 'request', price_per_request: 0.1 },
      { pricing_mode: 'request', price_per_request: 0.2 },
    ], 'request'),
    { pricing_mode: 'request', price_per_request: 0.2 },
  )

  assert.deepEqual(
    maxChannelCostReference([
      { pricing_mode: 'token', input_price: 1, output_price: 2, cache_creation_price: 1.25, cache_read_price: 0.1 },
      { pricing_mode: 'token', input_price: 1.2, output_price: 1.5, cache_creation_price: 1.5, cache_read_price: 0.08 },
    ], 'token'),
    { pricing_mode: 'token', input_price: 1.2, output_price: 2, cache_creation_price: 1.5, cache_read_price: 0.1 },
  )
})

test('旧的原生媒体模型在尚未录入成本时，编辑页按调用档案给出正确计费单位', () => {
  assert.equal(
    editableChannelPricingMode({ pricing_mode: 'token', protocol_profile: 'vidu_text2video' }),
    'second',
  )
  assert.equal(
    editableChannelPricingMode({ pricing_mode: 'token', protocol_profile: 'vidu_text2image' }),
    'request',
  )
  assert.equal(
    editableChannelPricingMode({ pricing_mode: 'token', input_price: 1.2, protocol_profile: 'vidu_text2video' }),
    'token',
  )
})

test('新增渠道模型重置表单时使用已计算的能力入口，避免中断保存后的关闭和列表刷新', async () => {
  const source = await readFile(new URL('../views/Channels.vue', import.meta.url), 'utf8')

  assert.match(source, /const endpointType = getEndpointOptions\(currentAdapter\.value\)\[0\]\?\.value/)
  assert.match(source, /endpoint_type: endpointType/)
  assert.doesNotMatch(source, /endpoint_type, protocol_profile/)
})

test('供应商模型仅在列表操作入口维护，编辑表单不重复展示模型概览', async () => {
  const source = await readFile(new URL('../views/Channels.vue', import.meta.url), 'utf8')

  assert.match(source, /<button class="btn-action" @click="showModels\(row\)">模型<\/button>/)
  assert.match(source, /grid-template-columns: repeat\(4, minmax\(0, 1fr\)\)/)
  assert.match(source, /grid-template-columns: repeat\(2, minmax\(0, 1fr\)\)/)
  assert.doesNotMatch(source, /保存后添加模型/)
  assert.doesNotMatch(source, /openModelManagerFromEdit/)
  assert.doesNotMatch(source, /<el-divider content-position="left">模型配置<\/el-divider>/)
  assert.doesNotMatch(source, /<el-form-item label="输入价" style="flex:1; margin-bottom:0">/)
})

test('供应商和渠道模型列表均按每页十条显示，渠道模型可筛选发布状态并按上游 ID 搜索', async () => {
  const source = await readFile(new URL('../views/Channels.vue', import.meta.url), 'utf8')

  assert.match(source, /const channelPageSize = 10/)
  assert.match(source, /const channelModelPageSize = 10/)
  assert.match(source, /const channelModelSearch = ref\(''\)/)
  assert.match(source, /const channelModelPublishFilter = ref\(''\)/)
  assert.match(source, /channelModelPublishFilterOptions/)
  assert.match(source, /const filteredChannelModels = computed/)
  assert.match(source, /placeholder="搜索上游模型 ID"/)
  assert.match(source, /全部发布状态/)
  assert.doesNotMatch(source, /定时校验已录入模型/)
  assert.doesNotMatch(source, /<el-switch v-model="currentChannel\.auto_sync_enabled"/)
  assert.match(source, /立即校验/)
  assert.match(source, /用于校验已纳入目录管理的模型是否仍存在；不会自动导入上游新模型。/)
  assert.match(source, /浏览上游目录/)
  assert.match(source, /该模型接入仅适用于提供标准 <code>GET \/v1\/models<\/code> 的兼容渠道。仅浏览上游目录，不会自动导入。/)
  assert.match(source, /importChannelModelsFromCatalog/)
  assert.doesNotMatch(source, /用于新增、恢复和核对当前渠道模型目录/)
  assert.match(source, /<th v-if="supportsModelAutoSync\(currentChannel\?\.provider, currentChannel\?\.model_catalog_enabled\)" class="center" style="width:14%">/)
  assert.match(source, /:colspan="supportsModelAutoSync\(currentChannel\?\.provider, currentChannel\?\.model_catalog_enabled\) \? 6 : 5"/)
  assert.doesNotMatch(source, /ch-catalog-capability/)
  assert.doesNotMatch(source, /v-model="form\.model_catalog_enabled"/)
  assert.match(source, /v-for="row in pagedChannels"/)
  assert.match(source, /v-for="m in pagedChannelModels"/)
  assert.match(source, /v-if="channels\.length > channelPageSize"/)
  assert.match(source, /v-if="filteredChannelModels\.length > channelModelPageSize"/)
  assert.match(source, /layout="total, prev, pager, next"/)
})

test('供应商渠道 SKU 列表提供轻量调用测试入口和状态', async () => {
  const source = await readFile(new URL('../views/Channels.vue', import.meta.url), 'utf8')

  assert.match(source, /smartTest/)
  assert.match(source, /调用测试/)
  assert.match(source, /skuTestStatusMeta\(m\)/)
  assert.match(source, /handleTestChannelModel\(m\)/)
  assert.match(source, /testingModelSkuId === m\.id/)
  assert.match(source, /channel_model_id: model\.id/)
  assert.match(source, /test_status/)
  assert.match(source, /测试通过/)
  assert.match(source, /待测试/)
})

test('供应商表单只暴露实际生效的余额和故障配置，不保留重复手工余额或无效高级字段', async () => {
  const source = await readFile(new URL('../views/Channels.vue', import.meta.url), 'utf8')

  assert.match(source, /故障隔离与自动切换/)
  assert.match(source, /连续失败次数（立即隔离）/)
  assert.match(source, /单次请求失败时，会按已发布模型的绑定优先级尝试下一个渠道/)
  assert.doesNotMatch(source, /供应商余额 \(手动维护\)/)
  assert.doesNotMatch(source, /额外配置 \(JSON\)/)
  assert.doesNotMatch(source, /RPM 限制 \(0=无限\)/)
})

test('编辑自动同步渠道时，普通保存与立即同步余额必须是两个独立动作，凭证留空不清空', async () => {
  const source = await readFile(new URL('../views/Channels.vue', import.meta.url), 'utf8')

  assert.match(source, /<el-button type="primary" @click="handleSave" :loading="saving">保存<\/el-button>/)
  assert.match(source, /@click="handleEditingBalanceRefresh"/)
  assert.match(source, /保存并立即同步官方余额/)
  assert.match(source, /已保存；留空保持不变/)
  assert.match(source, /if \(Object\.keys\(dmxCredentialPatch\)\.length\) data\.extra_config = dmxCredentialPatch/)
  assert.doesNotMatch(source, /else delete extraConfig\.dmx_system_token/)
})

test('连接类型使用可聚焦提示图标且与普通输入框统一高度', async () => {
  const source = await readFile(new URL('../views/Channels.vue', import.meta.url), 'utf8')

  assert.match(source, /连接类型说明/)
  assert.match(source, /连接类型不是模型用途/)
  assert.match(source, /先看供应商接口文档/)
  assert.match(source, /popper-class="ch-connection-type-tooltip"/)
  assert.match(source, /ch-connection-type-help/)
  assert.match(source, /max-width: 420px/)
  assert.match(source, /white-space: normal/)
  assert.doesNotMatch(source, /DMX 这类聚合网关请选择 OpenAI 兼容/)
  assert.match(source, /\.ch-adapter-select :deep\(\.ds-trigger\)/)
  assert.match(source, /height: 36px/)
})
