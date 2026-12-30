<template>
  <div class="page">
    <div class="page-header">
      <div>
        <h2>模型管理</h2>
        <p class="page-desc">智能发现供应商模型，确认后发布上架
          <el-tooltip placement="right">
            <template #content>
              <div style="max-width:280px; line-height:1.6">
                已发布模型是三层架构的最终层：<br/>
                <b>供应商</b>（上游连接）→ <b>模型绑定</b>（供应商↔模型关联）→ <b>已发布模型</b>（对外名称和售价）<br/><br/>
                此处设置的价格为客户实际支付价格，渠道成本仅为上游成本参考。
              </div>
            </template>
            <span style="cursor:help; color:var(--color-primary); margin-left:4px">ⓘ</span>
          </el-tooltip>
        </p>
      </div>
    </div>

    <!-- View Tabs -->
    <div class="view-tabs">
      <div class="view-tab-list">
        <button class="view-tab" :class="{ active: viewMode === 'discover' }" @click="viewMode = 'discover'">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/></svg>
          智能发现
          <span v-if="discoverUnpublished > 0" class="tab-badge">{{ discoverUnpublished }}</span>
        </button>
        <button class="view-tab" :class="{ active: viewMode === 'published' }" @click="viewMode = 'published'">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/></svg>
          已发布模型
          <span class="tab-count">{{ models.length }}</span>
        </button>
      </div>
      <div v-if="viewMode === 'discover'" class="view-tab-actions">
        <input v-model="search" class="toolbar-control toolbar-search-input" placeholder="搜索模型..." />
        <select v-model="discoverChannelFilter" class="toolbar-control toolbar-select">
          <option value="">全部供应商</option>
          <option v-for="name in discoverChannelNames" :key="name" :value="name">{{ name }}</option>
        </select>
        <select v-model="discoverFilter" class="toolbar-control toolbar-select toolbar-status-select">
          <option value="">全部状态</option>
          <option value="unpublished">未发布</option>
          <option value="published">已发布</option>
        </select>
      </div>
      <div v-else class="view-tab-actions">
        <input v-model="search" class="toolbar-control toolbar-search-input" placeholder="搜索模型..." />
        <label v-if="unavailableCount > 0" class="toolbar-toggle">
          <input type="checkbox" v-model="showUnavailable" />
          显示不可用 ({{ unavailableCount }})
        </label>
        <button class="toolbar-button" @click="handleRecheck" :disabled="rechecking">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="23 4 23 10 17 10"/><path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10"/></svg>
          {{ rechecking ? '检测中...' : '批量安全检测' }}
        </button>
        <button class="toolbar-button" @click="handleExportPublished" :disabled="exporting">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>
          {{ exporting ? '导出中...' : '导出' }}
        </button>
      </div>
    </div>

    <!-- ================ Smart Discover View ================ -->
    <div v-if="viewMode === 'discover'">
      <!-- Category filter -->
      <div class="filter-bar">
        <div class="category-tabs">
          <button v-for="tab in ['all','chat','embedding','image','video','audio','rerank']" :key="tab"
            class="tab-btn" :class="{ active: discoverTab === tab }" @click="discoverTab = tab">
            {{ {all:'全部',chat:'对话',embedding:'向量',image:'图像',video:'视频',audio:'音频',rerank:'重排序'}[tab] }}
            <span class="tab-count">{{ discoverCategoryCounts[tab] || 0 }}</span>
          </button>
        </div>
      </div>
      <!-- Vendor filter -->
      <div v-if="discoverVendorTabs.length > 1" class="vendor-filter-bar">
        <button class="vendor-tag" :class="{ active: !discoverVendorFilter }" @click="discoverVendorFilter = ''">
          全部厂家
        </button>
        <button v-for="v in discoverVendorTabs" :key="v.key" class="vendor-tag"
          :class="{ active: discoverVendorFilter === v.key }" @click="discoverVendorFilter = discoverVendorFilter === v.key ? '' : v.key">
          {{ v.label }}
          <span class="vendor-count">{{ v.count }}</span>
        </button>
      </div>

      <!-- Loading skeleton -->
      <div v-if="discoverLoading && !filteredDiscover.length" class="pm-loading-wrap" aria-busy="true" aria-label="正在加载模型">
        <el-skeleton :rows="6" animated />
      </div>

      <!-- Discover cards -->
      <div v-else class="discover-list">
        <div v-for="m in filteredDiscover" :key="m.normalized_name" class="discover-card"
          :class="{ published: m.is_published, 'multi-channel': m.channel_count > 1 }">
          <div class="discover-card-header">
            <div class="discover-card-left">
              <span class="discover-model-name">{{ m.suggested_name }}</span>
              <span class="category-tag" :class="m.category">{{ categoryLabel(m.category) }}</span>
              <el-tooltip v-if="m.public_model_key" content="管理员已指定此分组的建议发布模型名；它只影响智能发现，不改变渠道 SKU 或上游请求。" placement="top" :show-after="200">
                <span class="variant-badge">已指定分组</span>
              </el-tooltip>
              <span v-if="m.channel_count > 1" class="multi-badge">{{ m.channel_count }} 供应商</span>
              <span v-if="m.variants.length > 1" class="variant-badge" :title="'变体: ' + m.variants.join(', ')">
                {{ m.variants.length }} 变体
              </span>
              <span
                v-if="m.is_published"
                class="published-badge"
                title="该智能发现分组已有同名发布模型，不代表下方每个候选渠道都已绑定。"
              >
                已有发布模型 → {{ m.published_as }}
              </span>
            </div>
            <div class="discover-card-right">
              <button class="test-all-btn" @click.stop="handleTestAllInCard(m)" :disabled="m._testingAll">
                {{ m._testingAll ? '检测中...' : discoverCardTestButtonText(m) }}
              </button>
              <button v-if="!m.is_published && m._testSummary && m._testSummary.ok > 0"
                class="pm-primary-btn" style="height:30px; padding:0 14px; font-size:12px; margin-left:8px"
                @click="showSmartPublish(m)">
                确认发布
              </button>
              <span v-else-if="!m.is_published" class="publish-disabled-hint" style="margin-left:8px">
                {{ !m._testSummary ? '请先检测' : '检测未通过' }}
              </span>
              <template v-if="m.is_published">
                <button class="btn-action" style="height:30px; padding:0 12px; font-size:12px; margin-left:8px"
                  @click="showSmartPublish(m, 'update')">
                  更新发布
                </button>
                <span v-if="!m.all_bound" class="partially-bound-hint">部分候选渠道未绑定</span>
                <span v-else class="published-check">
                  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#34d399" stroke-width="2.5"><polyline points="20 6 9 17 4 12"/></svg>
                </span>
              </template>
            </div>
          </div>

          <!-- Variants hint -->
          <div v-if="m.variants.length > 1" class="discover-variants">
            <span class="discover-variants-label">聚合变体:</span>
            <code v-for="v in m.variants" :key="v" class="variant-code">{{ v }}</code>
          </div>

          <div class="discover-channels">
            <div
              v-for="ch in m.channels"
              :key="ch.channel_model_id || ch.id || `${ch.channel_id}:${ch.upstream_model || ch.model_name}`"
              class="discover-channel-row"
            >
              <div class="discover-channel-main">
                <div class="discover-channel-info">
                  <span class="discover-channel-name">{{ ch.channel_name }}</span>
                  <span class="provider-tag" :style="{ background: providerColor(ch.provider) + '18', color: providerColor(ch.provider) }">{{ ch.provider }}</span>
                  <code class="upstream-hint">{{ ch.upstream_model || ch.model_name }}</code>
                  <span v-if="ch.channel_priority !== undefined" class="channel-priority-badge">P{{ ch.channel_priority }}</span>
                  <span class="channel-status-dot" :class="chTestStatus(ch) === 'error' ? 'tested-fail' : ch.channel_status"></span>
                </div>
                <div class="discover-channel-actions">
                  <el-tooltip
                    v-if="chTestStatus(ch) === 'error'"
                    :content="chTestTitle(ch)"
                    placement="top"
                    :show-after="120"
                    popper-class="test-error-tooltip"
                  >
                    <button class="test-btn error"
                      @click.stop="handleSmartTest(ch, { category: m.category })" :disabled="ch._testing">
                      重测
                    </button>
                  </el-tooltip>
                  <button v-else class="test-btn" :class="chTestStatus(ch)"
                    @click.stop="handleSmartTest(ch, { category: m.category })" :disabled="ch._testing"
                    :title="chTestTitle(ch)">
                    <template v-if="ch._testing">{{ smartTestButtonText(ch) }}</template>
                    <template v-else-if="chTestStatus(ch) === 'ok'">{{ chTestLatency(ch) }}ms</template>
                    <template v-else>{{ channelTestActionLabel(ch, m.category) }}</template>
                  </button>
                  <div v-if="ch.is_bound" class="bound-tag">当前绑定</div>
                  <div v-else-if="m.is_published" class="unbound-tag">候选未绑定</div>
                </div>
              </div>
            </div>
          </div>
          <!-- Test summary -->
          <div v-if="m._testSummary" class="discover-test-summary">
            <span class="summary-ok">{{ m._testSummary.ok }} 供应商可用</span>
            <span class="summary-sep">/</span>
            <span class="summary-total">{{ m._testSummary.total }} 供应商总计</span>
            <span v-if="m._testSummary.fail" class="summary-fail">· {{ m._testSummary.fail }} 不可用</span>
          </div>
        </div>

        <div v-if="!filteredDiscover.length && !discoverLoading" class="table-empty" style="padding:60px 0">
          {{ search ? '没有匹配的模型' : '所有供应商模型已发布' }}
        </div>
      </div>
    </div>

    <!-- ================ Published Models View ================ -->
    <div v-if="viewMode === 'published'">
      <!-- Category filter -->
      <div class="filter-bar">
        <div class="category-tabs">
          <button v-for="tab in publishedCategoryTabs" :key="tab.key"
            class="tab-btn" :class="{ active: activeTab === tab.key }" @click="activeTab = tab.key">
            {{ tab.label }}
            <span class="tab-count">{{ categoryCounts[tab.key] || 0 }}</span>
          </button>
        </div>
      </div>
      <!-- Vendor filter -->
      <div v-if="publishedVendorTabs.length > 1" class="vendor-filter-bar">
        <button class="vendor-tag" :class="{ active: !publishedVendorFilter }" @click="publishedVendorFilter = ''">
          全部厂家
        </button>
        <button v-for="v in publishedVendorTabs" :key="v.key" class="vendor-tag"
          :class="{ active: publishedVendorFilter === v.key }" @click="publishedVendorFilter = publishedVendorFilter === v.key ? '' : v.key">
          {{ v.label }}
          <span class="vendor-count">{{ v.count }}</span>
        </button>
      </div>

      <div v-if="recheckNoticeVisible" class="recheck-result-strip">
        <div class="recheck-result-main">
          <span class="recheck-result-title">安全检测结果</span>
          <span class="recheck-result-count ok">{{ recheckOkCount }} 可用</span>
          <button
            v-if="recheckUntestedResults.length"
            class="recheck-result-count untested"
            :class="{ active: recheckResultFilter === 'untested' }"
            @click="focusRecheckResults('untested')"
          >
            {{ recheckUntestedResults.length }} 未验证
          </button>
          <button
            v-if="recheckFailedResults.length"
            class="recheck-result-count failed"
            :class="{ active: recheckResultFilter === 'failed' }"
            @click="focusRecheckResults('failed')"
          >
            {{ recheckFailedResults.length }} 不可用
          </button>
          <span class="recheck-result-help">{{ recheckResultHelp }}</span>
        </div>
        <div class="recheck-result-groups">
          <div v-if="recheckUntestedResults.length" class="recheck-result-group">
            <span class="recheck-group-label">待探测</span>
            <button
              v-for="item in recheckUntestedPreview"
              :key="'untested-' + item.model_id"
              class="recheck-model-chip"
              :title="recheckReasonText(item)"
              @click="openRecheckModel(item)"
            >
              {{ recheckModelName(item) }}
            </button>
            <span v-if="recheckUntestedResults.length > recheckUntestedPreview.length" class="recheck-model-more">
              +{{ recheckUntestedResults.length - recheckUntestedPreview.length }}
            </span>
          </div>
          <div v-if="recheckFailedResults.length" class="recheck-result-group">
            <span class="recheck-group-label failed">不可用</span>
            <button
              v-for="item in recheckFailedPreview"
              :key="'failed-' + item.model_id"
              class="recheck-model-chip failed"
              :title="recheckReasonText(item)"
              @click="openRecheckModel(item)"
            >
              {{ recheckModelName(item) }}
            </button>
            <span v-if="recheckFailedResults.length > recheckFailedPreview.length" class="recheck-model-more">
              +{{ recheckFailedResults.length - recheckFailedPreview.length }}
            </span>
          </div>
        </div>
        <div class="recheck-result-actions">
          <button v-if="recheckUntestedResults.length" class="result-link-btn" @click="focusRecheckResults('untested')">只看未验证</button>
          <button v-if="recheckFailedResults.length" class="result-link-btn" @click="focusRecheckResults('failed')">只看不可用</button>
          <button class="result-link-btn muted" @click="clearRecheckResult">清除</button>
        </div>
      </div>

      <!-- Full-width table -->
      <div class="table-card" v-loading="loading && filteredModels.length > 0" element-loading-background="rgba(10,12,18,0.85)">
        <div v-if="loading && !filteredModels.length" class="pm-loading-wrap" aria-busy="true" aria-label="正在加载模型">
          <el-skeleton :rows="7" animated />
        </div>
        <table v-else class="data-table published-models-table">
          <colgroup>
            <col class="pm-col-name" />
            <col class="pm-col-type" />
            <col class="pm-col-provider" />
            <col class="pm-col-price" />
            <col class="pm-col-status" />
            <col class="pm-col-actions" />
          </colgroup>
          <thead>
            <tr>
              <th>模型名</th>
              <th>类型</th>
              <th>支撑供应商</th>
              <th>价格信息</th>
              <th class="center">状态</th>
              <th class="center">操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in filteredModels" :key="row.model_id"
              class="data-row" :class="{ 'row-selected': selectedModel && selectedModel.model_id === row.model_id }"
              @click="selectedModel = row; drawerVisible = true">
              <td>
                <div class="cell-name-line">
                  <span class="cell-name">{{ row.display_name || row.model_id }}</span>
                  <span v-if="row.is_hot" class="hot-model-badge">火热</span>
                </div>
                <div v-if="row.display_name && row.display_name !== row.model_id" class="cell-sub">{{ row.model_id }}</div>
              </td>
              <td><span class="category-tag" :class="row.category">{{ categoryLabel(row.category) }}</span></td>
              <td>
                <div v-if="providerChannels(row).length" class="support-channel-list" :title="supportChannelSummary(row)">
                  <span v-for="ch in providerChannels(row).slice(0, 3)" :key="ch.id || `${ch.channel_id}:${ch.upstream_model}`"
                    class="support-channel-chip" :class="{ unavailable: !providerChannelAvailable(ch) }" :title="supportChannelLine(ch)">
                    <span class="support-channel-dot" :class="providerChannelStatusClass(ch)"></span>
                    <span class="support-channel-name">{{ ch.channel_name || '未命名供应商' }}</span>
                  </span>
                  <span v-if="providerChannels(row).length > 3" class="support-channel-more">
                    +{{ providerChannels(row).length - 3 }}
                  </span>
                </div>
                <span v-else class="cell-muted">未绑定供应商</span>
              </td>
              <td>
                <div class="price-dual public-price">
                  <div class="price-row price-row-market">
                    <span class="price-key">原厂公开参考价</span>
                    <span class="price-value">{{ marketPriceText(row) }}</span>
                  </div>
                  <div class="price-row price-row-cost">
                    <span class="price-key">实际渠道结算成本</span>
                    <span class="price-value">{{ providerChannelCostSummary(row) }}</span>
                  </div>
                  <div class="price-row price-row-charge" :class="{ 'is-highlight': platformPriceHighlighted(row) }">
                    <span class="price-key">{{ publicPriceLabel(row) }}</span>
                    <span class="price-value">
                      {{ publicPriceText(row) }}
                      <span v-if="row.limited_sale_enabled" class="limited-sale-badge" :class="row.limited_sale_status">
                        {{ limitedSaleStatusText(row) }}
                      </span>
                    </span>
                  </div>
                </div>
              </td>
              <td class="center">
                <span class="status-badge" :class="row.test_status">
                  <span class="dot"></span>
                  {{ modelStatusLabel(row.test_status) }}
                  <el-tooltip v-if="showUntestedHint(row)" placement="top">
                    <template #content>批量安全检测不会创建媒体任务；需要时可在详情里做模型探测</template>
                    <span class="status-hint-icon" @click.stop>?</span>
                  </el-tooltip>
                </span>
              </td>
              <td class="center row-actions-cell" @click.stop>
                <div class="row-actions" aria-label="模型操作">
                  <el-tooltip :content="row.is_published ? '下架模型' : '上架模型'" placement="top" :show-after="200">
                    <el-switch v-model="row.is_published" size="small" @change="handleToggle(row)" />
                  </el-tooltip>
                  <el-tooltip content="删除模型" placement="top" :show-after="200">
                    <button class="del-btn" @click="handleDelete(row)" aria-label="删除模型">
                      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                        <path d="M3 6h18"/>
                        <path d="M8 6V4h8v2"/>
                        <path d="M19 6l-1 14H6L5 6"/>
                        <path d="M10 11v5"/>
                        <path d="M14 11v5"/>
                      </svg>
                    </button>
                  </el-tooltip>
                </div>
              </td>
            </tr>
            <tr v-if="!filteredModels.length && !loading">
              <td colspan="6"><div class="table-empty">暂无已发布模型，请先在「智能发现」中发布</div></td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- Detail Drawer -->
    <el-drawer
      v-model="drawerVisible"
      :title="null"
      size="min(720px, calc(100vw - 32px))"
      :with-header="false"
      destroy-on-close
      class="published-model-detail-drawer"
    >
      <div v-if="selectedModel" class="detail-panel">
        <div class="panel-header">
          <div class="panel-header-info">
            <div class="panel-model-name">{{ selectedModel.display_name || selectedModel.model_id }}</div>
            <div class="panel-model-id">{{ selectedModel.model_id }}</div>
            <div class="panel-header-tags">
              <span class="category-tag" :class="selectedModel.category">{{ categoryLabel(selectedModel.category) }}</span>
              <span v-if="selectedModel.is_hot" class="hot-model-badge">火热</span>
              <span class="status-badge" :class="selectedModel.test_status">
                <span class="dot"></span>
                {{ modelStatusLabel(selectedModel.test_status) }}
                <el-tooltip v-if="showUntestedHint(selectedModel)" placement="top">
                  <template #content>批量安全检测不会创建媒体任务；需要时可在详情里做模型探测</template>
                  <span class="status-hint-icon" @click.stop>?</span>
                </el-tooltip>
              </span>
            </div>
          </div>
          <div class="panel-header-actions">
            <button class="btn-action" @click="showEdit(selectedModel)">编辑</button>
            <button class="btn-action danger" @click="handleDelete(selectedModel)">删除</button>
          </div>
        </div>

        <div class="panel-section">
          <div class="panel-section-title">模型信息</div>
          <div class="panel-info-grid">
            <div class="panel-info-item">
              <span class="panel-info-label">模型类型</span>
              <span class="panel-info-value">{{ categoryLabel(selectedModel.category) }}</span>
            </div>
            <div class="panel-info-item">
              <span class="panel-info-label">计价模式</span>
              <span class="panel-info-value">{{ pricingModeLabel(selectedModel.pricing_mode) }}</span>
            </div>
            <div class="panel-info-item">
              <span class="panel-info-label">检测延迟</span>
              <span class="panel-info-value" v-if="selectedModel.test_latency_ms && selectedModel.test_status === 'ok'"
                :class="selectedModel.test_latency_ms < 200 ? 'latency-fast' : selectedModel.test_latency_ms < 500 ? 'latency-medium' : 'latency-slow'">
                {{ selectedModel.test_latency_ms }}ms
              </span>
              <span class="panel-info-value panel-info-muted" v-else>--</span>
            </div>
            <div class="panel-info-item">
              <span class="panel-info-label">价格更新时间</span>
              <span class="panel-info-value">{{ formatDateTime(selectedModel.price_updated_at) }}</span>
            </div>
          </div>
          <div v-if="selectedModel.description" class="panel-description">
            <div class="panel-info-label">模型说明</div>
            <div class="panel-description-text">{{ selectedModel.description }}</div>
          </div>
          <div class="panel-error" v-if="selectedModel.test_status === 'failed' && selectedModel.test_error">
            {{ selectedModel.test_error }}
          </div>
        </div>

        <!-- 定价详情 -->
        <div class="panel-section">
          <div class="panel-section-header">
            <div>
              <div class="panel-section-title">价格详情</div>
              <div class="panel-section-desc">渠道实际成本在供应商模型中维护；这里仅设置统一的用户售价。</div>
            </div>
          </div>
          <div class="pricing-rule-card">
            <div class="pricing-rule-row">
              <span class="pr-label">计费方式</span>
              <span class="pr-value">{{ pricingModeLabel(selectedModel.pricing_mode) }}</span>
            </div>
            <div class="pricing-rule-row">
              <span class="pr-label">原厂公开参考价</span>
              <span class="pr-value pr-price-list pr-cap">
                <span v-for="part in detailPriceParts(selectedModel, 'market')" :key="part.label" class="pr-price-part">
                  <span class="pr-price-label">{{ part.label }}</span>
                  <span class="pr-price-amount">{{ part.value }}</span>
                </span>
              </span>
            </div>
            <div class="pricing-rule-row">
              <span class="pr-label">成本口径</span>
              <span class="pr-value">以各渠道实际成本为准</span>
            </div>
            <div class="pricing-rule-divider"></div>
            <div class="pricing-rule-row pricing-rule-result">
              <span class="pr-label">{{ publicPriceLabel(selectedModel) }}</span>
              <span class="pr-value pr-price-list pr-charge" :class="{ 'is-highlight': platformPriceHighlighted(selectedModel) }">
                <span v-for="part in detailPriceParts(selectedModel, 'sale')" :key="part.label" class="pr-price-part">
                  <span class="pr-price-label">{{ part.label }}</span>
                  <span class="pr-price-amount">{{ part.value }}</span>
                </span>
              </span>
            </div>
            <div class="pricing-rule-row">
              <span class="pr-label">渠道分成比例</span>
              <span class="pr-value">{{ publishedCommissionRateText(selectedModel) }}</span>
            </div>
            <div v-if="selectedModel.limited_sale_enabled" class="pricing-rule-row">
              <span class="pr-label">限时周期</span>
              <span class="pr-value pr-period-range">
                <span>{{ formatDateTime(selectedModel.limited_sale_starts_at) }}</span>
                <span>至</span>
                <span>{{ formatDateTime(selectedModel.limited_sale_ends_at) }}</span>
              </span>
            </div>
          </div>
          <div class="channel-cost-reference-list panel-channel-cost-list">
            <div class="channel-cost-reference-title">已绑定渠道实际结算成本</div>
            <div class="channel-cost-reference-hint">各渠道成本价按已绑定渠道逐条展示；模型售价仍在发布模型中统一设置。</div>
            <div v-for="channel in providerChannels(selectedModel)" :key="channel.id" class="channel-cost-reference-row">
              <span class="channel-cost-reference-name">{{ channel.channel_name || '未命名供应商' }}</span>
              <code>{{ channel.upstream_model }}</code>
              <span>{{ pricingModeLabel(channel.pricing_mode) }}</span>
              <div class="channel-cost-price-parts">
                <span v-for="part in channelCostParts(channel)" :key="part.label" class="channel-cost-price-part">
                  <span class="channel-cost-price-label">{{ part.label }}</span>
                  <strong>{{ part.value }}</strong>
                </span>
              </div>
              <span v-if="channelCostConfirmed(channel)" class="channel-cost-confirmed">人工已确认</span>
              <span v-else class="channel-cost-unconfirmed">待确认</span>
            </div>
            <div v-if="!providerChannels(selectedModel).length" class="channel-cost-reference-empty">暂无已绑定渠道</div>
          </div>
        </div>

        <div class="panel-section">
          <div class="panel-section-header">
            <div>
              <div class="panel-section-title">供应商绑定</div>
              <div class="panel-section-desc">开启分流后，同层渠道按比例分摊流量；未开启时按 P0、P1… 主备降级。</div>
            </div>
            <div class="panel-section-actions">
              <button class="btn-action" @click="handlePanelTestAll" :disabled="panelTesting || panelProvidersLoading || !panelProviders.length">
                {{ panelTesting ? '探测中...' : '模型探测' }}
              </button>
              <button class="pm-primary-btn panel-add-provider-btn" @click="handlePanelAddProvider">
                添加
              </button>
            </div>
          </div>

          <div v-if="panelProviders.length > 1" class="panel-split-bar">
            <div class="panel-split-copy">
              <span class="panel-split-title">渠道分流</span>
              <small v-if="panelSplitMode">同一层内按比例分流；渠道不可用时，它的份额会自动分配给其余渠道。</small>
              <small v-else>按路由顺序主备降级，只有上一层不可用才切换到下一层。</small>
            </div>
            <el-switch
              :model-value="panelSplitMode"
              :loading="panelSplitSaving"
              @change="handleTogglePanelSplit"
            />
          </div>

          <div v-if="panelProvidersLoading" class="panel-provider-empty">正在加载供应商绑定...</div>
          <div v-else-if="panelProviders.length" class="panel-provider-list">
            <div v-for="provider in panelProviders" :key="provider.id"
              class="panel-provider-row"
              :class="{ unavailable: !panelProviderAvailable(provider) }">
              <div class="panel-provider-status" :class="panelProviderStatusClass(provider)">
                <span class="status-indicator"></span>
              </div>
              <div class="panel-provider-main">
                <div class="panel-provider-topline">
                  <span class="panel-provider-name">{{ provider.channel_name || '未命名供应商' }}</span>
                  <span class="provider-tag" :style="{ background: providerColor(provider.channel_provider) + '18', color: providerColor(provider.channel_provider) }">
                    {{ provider.channel_provider || 'custom' }}
                  </span>
                  <span class="panel-provider-state">{{ panelProviderStatusLabel(provider) }}</span>
                </div>
                <div class="panel-provider-meta">
                  <span class="code-inline panel-provider-upstream">{{ provider.upstream_model || selectedModel.model_id }}</span>
                  <span>{{ endpointTypeLabel(provider.endpoint_type) }}</span>
                  <span v-if="!panelSplitMode">P{{ provider.priority ?? 0 }}</span>
                  <span
                    v-else
                    class="panel-provider-share"
                    :class="{ 'is-inactive': !panelProviderAvailable(provider) }"
                    :title="panelProviderShareHint(provider)"
                  >
                    分流 {{ panelProviderShares[provider.id] ?? 0 }}%<template v-if="!panelProviderAvailable(provider)"> · 不参与</template>
                  </span>
                </div>
              </div>
              <div class="panel-provider-actions">
                <div v-if="panelSplitMode" class="panel-provider-split">
                  <span class="panel-provider-split-label">比例</span>
                  <input
                    class="panel-split-input"
                    type="number"
                    min="1"
                    max="99"
                    step="1"
                    :value="panelProviderShares[provider.id] ?? 0"
                    :disabled="panelSplitSaving"
                    :title="panelProviderShareHint(provider)"
                    @change="handlePanelShareChange(provider, $event.target.value)"
                    @click.stop
                  />
                  <span class="panel-provider-split-unit">%</span>
                </div>
                <div v-else class="panel-provider-order" aria-label="路由优先级">
                  <span class="panel-provider-order-label">路由顺序</span>
                  <button
                    class="panel-provider-order-btn"
                    title="上移：提高路由优先级"
                    :disabled="!canMovePanelProvider(provider, -1)"
                    @click.stop="handleMovePanelProvider(provider, -1)"
                  >↑</button>
                  <button
                    class="panel-provider-order-btn"
                    title="下移：降低路由优先级"
                    :disabled="!canMovePanelProvider(provider, 1)"
                    @click.stop="handleMovePanelProvider(provider, 1)"
                  >↓</button>
                </div>
                <button class="link-btn danger panel-provider-remove" @click.stop="handlePanelRemoveProvider(provider)">
                  移除
                </button>
              </div>
            </div>
          </div>
          <div v-else class="panel-provider-empty">
            当前模型还没有绑定供应商。
            <button class="link-btn" @click="handlePanelAddProvider">添加供应商</button>
          </div>

          <div v-if="panelTestResults.length" class="panel-test-result-block">
            <div class="panel-test-result-header">
              <span class="panel-test-result-title">本次探测结果</span>
              <span class="panel-test-result-summary">{{ panelTestOkCount }} / {{ panelTestResults.length }} 可用</span>
            </div>
            <div class="panel-test-result-desc">只更新可用性状态，不会新增供应商绑定。</div>
            <div class="panel-test-result-list">
              <div v-for="result in panelTestResults" :key="result.channel_name + ':' + result.upstream_model"
                class="test-result-row">
                <span class="status-indicator" :class="result.status === 'ok' ? 'active' : 'down'"></span>
                <span class="result-name">{{ result.channel_name }}</span>
                <span class="result-upstream">{{ result.upstream_model }}</span>
                <span class="result-latency">{{ result.status === 'ok' ? result.latency_ms + 'ms' : result.error || '失败' }}</span>
              </div>
            </div>
          </div>
        </div>

        <div class="panel-section panel-actions">
          <div class="panel-publish-switch">
            <span class="panel-info-label" style="margin:0">上架状态</span>
            <el-switch v-model="selectedModel.is_published" size="small" @change="handleToggle(selectedModel)" />
          </div>
        </div>
      </div>
    </el-drawer>

    <!-- ========== Smart Publish Dialog ========== -->
    <el-dialog v-model="smartPublishVisible" :title="smartPublishMode === 'update' ? '更新发布模型' : '确认发布模型'" width="640px" destroy-on-close>
      <div v-if="smartPublishTarget" class="sp-dialog">
        <div class="sp-section">
          <div class="sp-label">对外模型名</div>
          <el-input v-model="smartPublishForm.model_id" :placeholder="smartPublishTarget.model_name" :disabled="smartPublishMode === 'update'" />
          <div class="sp-hint">
            {{ smartPublishMode === 'update' ? '更新发布不会改模型调用 ID；如需改名请新建发布模型。' : '用户调用时使用的模型名，可自定义（如 gpt-4o-2024 发布为 gpt-4o）' }}
          </div>
        </div>

        <div class="sp-section">
          <div class="sp-label">模型说明</div>
          <el-input
            v-model="smartPublishForm.description"
            type="textarea"
            :rows="3"
            maxlength="1000"
            show-word-limit
            placeholder="填写该模型的对外介绍，模型市场点击“模型说明”时展示"
          />
        </div>

        <div class="hot-config-box">
          <div class="hot-config-header">
            <span>模型市场火热标签</span>
            <el-switch v-model="smartPublishForm.is_hot" size="small" />
          </div>
          <div class="hot-config-hint">开启后，用户会在模型市场卡片上看到“火热”标识。</div>
        </div>

        <div class="sp-row">
          <div class="sp-section" style="flex:1">
            <div class="sp-label">分类</div>
            <DarkSelect v-model="smartPublishForm.category" :options="categoryOptions" :filterable="false" />
          </div>
          <div class="sp-section" style="flex:1">
            <div class="sp-label">上下文长度</div>
            <el-input-number v-model="smartPublishForm.context_length" :min="0" style="width:100%" />
          </div>
        </div>

        <div class="sp-section">
          <div class="sp-row">
            <div style="flex:1">
              <div class="sp-label">计价模式</div>
              <DarkSelect v-model="smartPublishForm.pricing_mode" :options="pricingModeOptions" :filterable="false" />
            </div>
            <div style="flex:1">
              <div class="sp-label">平台调用入口</div>
              <DarkSelect v-model="smartPublishForm.endpoint_type" :options="smartEndpointTypeOptions" :filterable="false" :disabled="smartEndpointLocked" />
            </div>
          </div>
          <div class="sp-hint">已选 {{ smartSelectedChannelCount }} / {{ smartPublishForm.channels.length }} 个供应商</div>
        </div>

        <div class="sp-contract-summary" :class="{ 'is-warning': smartContractConflict }">
          <div>
            <span>用户调用规范</span>
            <strong>{{ smartPublicContractLabel }}</strong>
          </div>
          <small v-if="smartContractConflict">{{ smartContractConflictText }}</small>
          <small v-else>{{ smartSelectedChannelCount }} 个供应商已归一</small>
          <button
            v-if="smartContractRows.length && !smartContractConflict"
            class="link-btn contract-toggle-btn"
            type="button"
            @click="smartContractDetailsOpen = !smartContractDetailsOpen"
          >
            {{ smartContractDetailsOpen ? '收起' : '查看详情' }}
          </button>
        </div>
        <div v-if="smartContractDetailsVisible && smartContractRows.length" class="contract-channel-list smart-contract-list">
          <div v-for="row in smartContractRows" :key="row.key" class="contract-channel-row">
            <span>{{ row.name }}</span>
            <code>{{ row.adapterLabel }}</code>
            <strong>{{ row.publicLabel }}</strong>
          </div>
        </div>

        <div class="sp-section">
          <div class="sp-label">供应商绑定</div>
          <div v-if="smartSelectedChannelCount >= 2" class="sp-split-row">
            <div class="sp-split-copy">
              <span class="sp-split-title">渠道分流</span>
              <small v-if="smartSplitMode === 'split'">同层内按比例分流；渠道不可用时，它的份额会自动分配给其余渠道。</small>
              <small v-else>按选择顺序主备降级，只有上层渠道不可用才切换到下一层。</small>
            </div>
            <DarkSelect v-model="smartSplitMode" :options="trafficModeOptions" :filterable="false" class="sp-split-select" />
          </div>
          <div class="sp-channels">
            <div v-for="(ch, index) in smartPublishForm.channels" :key="ch.channel_id + ':' + (ch.upstream_model || ch.model_name)"
              class="sp-channel-row"
              :class="{ 'sp-channel-selected': ch.selected, disabled: !smartChannelSelectable(ch) }">
              <input type="checkbox" v-model="ch.selected" :disabled="!smartChannelSelectable(ch)" style="accent-color:var(--color-primary); flex-shrink:0" />
              <div class="sp-channel-main">
                <div class="sp-channel-top">
                  <span class="sp-channel-name">{{ ch.channel_name }}</span>
                  <span class="provider-tag" :style="{ background: providerColor(ch.provider) + '18', color: providerColor(ch.provider) }">{{ ch.provider }}</span>
                  <code class="upstream-hint">{{ ch.upstream_model || ch.model_name }}</code>
                  <span v-if="ch.is_bound" class="bound-tag">当前绑定</span>
                  <span v-else-if="smartPublishMode === 'update'" class="unbound-tag">候选未绑定</span>
                </div>
                <div class="sp-channel-bottom">
                  <span class="sp-price-tag" :class="{ empty: !smartChannelHasPrice(ch) }">{{ smartChannelPriceText(ch) }}</span>
                  <span v-if="channelCostConfirmed(ch)" class="channel-cost-confirmed">已确认</span>
                  <span v-else class="channel-cost-unconfirmed">待确认</span>
                </div>
              </div>
              <div v-if="smartSplitMode === 'split' && ch.selected" class="sp-channel-split" @click.stop>
                <input
                  class="sp-split-input"
                  type="number"
                  min="1"
                  max="99"
                  :value="smartSplitShares[smartProviderKey(ch)] ?? 0"
                  @change="handleSmartChannelShareChange(ch, $event.target.value)"
                />
                <span class="sp-split-unit">%</span>
              </div>
            </div>
          </div>
        </div>

        <div class="sp-section">
          <div class="sp-label">价格与用户售价</div>

          <template v-if="smartPublishForm.pricing_mode === 'request'">
            <div class="pricing-step-label">1. 原厂公开参考价</div>
            <div class="sp-row">
              <div style="flex:1">
                <div class="sp-sub-label">原厂公开参考价 (¥/次)</div>
                <el-input-number v-model="smartPublishForm.cap_per_request" :min="0" :precision="4" :step="0.01" style="width:100%" />
              </div>
            </div>
            <div class="channel-cost-reference-box pricing-step-box">
              <div class="channel-cost-reference-title">2. 各渠道成本价</div>
              <div class="channel-cost-reference-hint">来自已选供应商模型的实际结算成本；成本只用于风控和保本校验，不改变用户售价。</div>
              <div v-for="channel in smartSelectedChannels" :key="channel.channel_id + ':' + (channel.upstream_model || channel.model_name)" class="channel-cost-reference-row">
                <span class="channel-cost-reference-name">{{ channel.channel_name || '未命名供应商' }}</span>
                <code>{{ channel.upstream_model || channel.model_name }}</code>
                <span>{{ pricingModeLabel(channel.pricing_mode) }}</span>
                <strong>{{ channelCostReferenceText(channel) }}</strong>
                <span v-if="channelCostConfirmed(channel)" class="channel-cost-confirmed">已确认</span>
                <span v-else class="channel-cost-unconfirmed">待确认</span>
              </div>
              <div v-if="!smartSelectedChannels.length" class="channel-cost-reference-empty">暂无已选供应商</div>
            </div>
            <div class="pricing-step-label is-sale">3. 用户售价</div>
            <div class="sp-row">
              <div style="flex:1">
                <div class="sp-sub-label">售价建议倍率</div>
                <el-input-number v-model="smartPublishForm.markup_ratio" :min="1" :max="5" :precision="2" :step="0.1" style="width:100%" />
              </div>
              <div style="flex:1">
                <div class="sp-sub-label">用户售价 (¥/次)</div>
                <el-input-number v-model="smartPublishForm.sale_per_request" :min="0" :precision="4" :step="0.01" style="width:100%" />
              </div>
            </div>
          </template>

          <template v-else-if="smartPublishForm.pricing_mode === 'second'">
            <div class="pricing-step-label">1. 原厂公开参考价</div>
            <div class="sp-row">
              <div style="flex:1">
                <div class="sp-sub-label">原厂公开参考价 (¥/秒)</div>
                <el-input-number v-model="smartPublishForm.cap_per_second" :min="0" :precision="4" :step="0.01" style="width:100%" />
              </div>
            </div>
            <div class="channel-cost-reference-box pricing-step-box">
              <div class="channel-cost-reference-title">2. 各渠道成本价</div>
              <div class="channel-cost-reference-hint">来自已选供应商模型的实际结算成本；成本只用于风控和保本校验，不改变用户售价。</div>
              <div v-for="channel in smartSelectedChannels" :key="channel.channel_id + ':' + (channel.upstream_model || channel.model_name)" class="channel-cost-reference-row">
                <span class="channel-cost-reference-name">{{ channel.channel_name || '未命名供应商' }}</span>
                <code>{{ channel.upstream_model || channel.model_name }}</code>
                <span>{{ pricingModeLabel(channel.pricing_mode) }}</span>
                <strong>{{ channelCostReferenceText(channel) }}</strong>
                <span v-if="channelCostConfirmed(channel)" class="channel-cost-confirmed">已确认</span>
                <span v-else class="channel-cost-unconfirmed">待确认</span>
              </div>
              <div v-if="!smartSelectedChannels.length" class="channel-cost-reference-empty">暂无已选供应商</div>
            </div>
            <div class="pricing-step-label is-sale">3. 用户售价</div>
            <div class="sp-row">
              <div style="flex:1">
                <div class="sp-sub-label">售价建议倍率</div>
                <el-input-number v-model="smartPublishForm.markup_ratio" :min="1" :max="5" :precision="2" :step="0.1" style="width:100%" />
              </div>
              <div style="flex:1">
                <div class="sp-sub-label">用户售价 (¥/秒)</div>
                <el-input-number v-model="smartPublishForm.sale_per_second" :min="0" :precision="4" :step="0.01" style="width:100%" />
              </div>
            </div>
          </template>

          <template v-else-if="smartPublishForm.pricing_mode === 'tiered_second'">
            <div class="pricing-step-label">1. 原厂公开参考价</div>
            <div class="sp-row">
              <div style="flex:1">
                <div class="sp-sub-label">原厂公开参考价 (¥/秒)</div>
                <el-input-number v-model="smartPublishForm.cap_per_second" :min="0" :precision="4" :step="0.01" style="width:100%" />
              </div>
            </div>
            <div class="channel-cost-reference-box pricing-step-box">
              <div class="channel-cost-reference-title">2. 各渠道成本价</div>
              <div class="channel-cost-reference-hint">来自已选供应商模型的实际结算成本；阶梯秒价仍按下方 JSON 规则保存。</div>
              <div v-for="channel in smartSelectedChannels" :key="channel.channel_id + ':' + (channel.upstream_model || channel.model_name)" class="channel-cost-reference-row">
                <span class="channel-cost-reference-name">{{ channel.channel_name || '未命名供应商' }}</span>
                <code>{{ channel.upstream_model || channel.model_name }}</code>
                <span>{{ pricingModeLabel(channel.pricing_mode) }}</span>
                <strong>{{ channelCostReferenceText(channel) }}</strong>
                <span v-if="channelCostConfirmed(channel)" class="channel-cost-confirmed">已确认</span>
                <span v-else class="channel-cost-unconfirmed">待确认</span>
              </div>
              <div v-if="!smartSelectedChannels.length" class="channel-cost-reference-empty">暂无已选供应商</div>
            </div>
            <div class="pricing-step-label is-sale">3. 用户售价规则</div>
            <div class="sp-sub-label">阶梯规则 (JSON)</div>
            <el-input v-model="smartPublishForm.pricing_rules_text" type="textarea" :rows="6" placeholder='{"unit":"second","tiers":[{"from":1,"to":5,"price":0.5}]}' />
          </template>

          <template v-else>
            <div class="pricing-step-label">1. 原厂公开参考价</div>
            <div class="sp-row">
              <div style="flex:1">
                <div class="sp-sub-label">输入原厂公开参考价 (¥/1M)</div>
                <el-input-number v-model="smartPublishForm.cap_input" :min="0" :precision="4" :step="0.1" style="width:100%" />
              </div>
              <div style="flex:1">
                <div class="sp-sub-label">输出原厂公开参考价 (¥/1M)</div>
                <el-input-number v-model="smartPublishForm.cap_output" :min="0" :precision="4" :step="0.1" style="width:100%" />
              </div>
            </div>
            <div class="sp-row" style="margin-top:8px">
              <div style="flex:1">
                <div class="sp-sub-label">缓存创建原厂公开参考价 (¥/1M)</div>
                <el-input-number v-model="smartPublishForm.cap_cache_creation" :min="0" :precision="4" :step="0.1" style="width:100%" />
              </div>
              <div style="flex:1">
                <div class="sp-sub-label">缓存命中原厂公开参考价 (¥/1M)</div>
                <el-input-number v-model="smartPublishForm.cap_cache_read" :min="0" :precision="4" :step="0.1" style="width:100%" />
              </div>
            </div>
            <div class="channel-cost-reference-box pricing-step-box">
              <div class="channel-cost-reference-title">2. 各渠道成本价</div>
              <div class="channel-cost-reference-hint">来自已选供应商模型的实际结算成本；成本只用于风控和保本校验，不改变用户售价。</div>
              <div v-for="channel in smartSelectedChannels" :key="channel.channel_id + ':' + (channel.upstream_model || channel.model_name)" class="channel-cost-reference-row">
                <span class="channel-cost-reference-name">{{ channel.channel_name || '未命名供应商' }}</span>
                <code>{{ channel.upstream_model || channel.model_name }}</code>
                <span>{{ pricingModeLabel(channel.pricing_mode) }}</span>
                <strong>{{ channelCostReferenceText(channel) }}</strong>
                <span v-if="channelCostConfirmed(channel)" class="channel-cost-confirmed">已确认</span>
                <span v-else class="channel-cost-unconfirmed">待确认</span>
              </div>
              <div v-if="!smartSelectedChannels.length" class="channel-cost-reference-empty">暂无已选供应商</div>
            </div>
            <div class="pricing-step-label is-sale">3. 用户售价</div>
            <div class="sp-row">
              <div style="flex:1">
                <div class="sp-sub-label">售价建议倍率</div>
                <el-input-number v-model="smartPublishForm.markup_ratio" :min="1" :max="5" :precision="2" :step="0.1" style="width:100%" />
              </div>
            </div>
            <div class="sp-row">
              <div style="flex:1">
                <div class="sp-sub-label">输入平台售价 (¥/1M)</div>
                <el-input-number v-model="smartPublishForm.sale_input" :min="0" :precision="4" :step="0.1" style="width:100%" />
              </div>
              <div style="flex:1">
                <div class="sp-sub-label">输出平台售价 (¥/1M)</div>
                <el-input-number v-model="smartPublishForm.sale_output" :min="0" :precision="4" :step="0.1" style="width:100%" />
              </div>
            </div>
            <div class="sp-row" style="margin-top:8px">
              <div style="flex:1">
                <div class="sp-sub-label">缓存创建平台售价 (¥/1M)</div>
                <el-input-number v-model="smartPublishForm.sale_cache_creation" :min="0" :precision="4" :step="0.1" style="width:100%" />
              </div>
              <div style="flex:1">
                <div class="sp-sub-label">缓存命中平台售价 (¥/1M)</div>
                <el-input-number v-model="smartPublishForm.sale_cache_read" :min="0" :precision="4" :step="0.1" style="width:100%" />
              </div>
            </div>
            <div class="sp-hint">缓存创建、缓存命中是独立计费项，需按上游价格分别填写，不会按输入价格或模型倍率自动换算。</div>
          </template>
        </div>

        <div class="sp-section commission-risk-box" :class="{ 'is-enabled': smartCommissionRiskEnabled }">
          <div class="commission-risk-header">
            <div>
              <span>渠道分成风控</span>
              <small>{{ smartCommissionRiskEnabled ? '按模型毛利限制渠道分成比例。' : '开启后配置渠道分成比例。' }}</small>
            </div>
            <div class="commission-risk-actions">
              <b v-if="smartCommissionRiskEnabled">保本上限 {{ percentRateText(modelCommissionCapMax(smartPublishForm)) }}</b>
              <el-switch
                v-model="smartCommissionRiskEnabled"
                size="small"
                @change="handleCommissionRiskToggle(smartPublishForm, $event)"
              />
            </div>
          </div>
          <template v-if="smartCommissionRiskEnabled">
            <div class="commission-risk-grid">
              <div class="commission-risk-control">
                <div class="sp-sub-label">模型分成比例</div>
                <div class="percent-input-wrap">
                  <el-input-number
                    :model-value="commissionCapPercentValue(smartPublishForm)"
                    :min="0"
                    :max="commissionCapPercentMax(smartPublishForm)"
                    :precision="2"
                    :step="1"
                    class="percent-input-number"
                    @update:model-value="setCommissionCapPercentValue(smartPublishForm, $event)"
                  />
                </div>
                <small>留空或 0 表示该模型暂不产生渠道分成。</small>
              </div>
              <div class="commission-risk-formula">
                <span>实际结算比例</span>
                <strong>取模型分成比例与保本上限的较低值</strong>
                <small>赠送抵扣后仍按保本规则保护毛利。</small>
              </div>
            </div>
            <div class="commission-risk-message" :class="commissionCapMessageType(smartPublishForm)">
              {{ commissionCapMessage(smartPublishForm) }}
            </div>
          </template>
        </div>

        <div class="hot-config-box compact">
          <div class="hot-config-header">
            <span>模型市场火热标签</span>
            <el-switch v-model="smartPublishForm.is_hot" size="small" />
          </div>
          <div class="hot-config-hint">开启后，用户会在模型市场卡片上看到“火热”标识。</div>
        </div>

        <div class="sp-section limited-sale-box">
          <div class="limited-sale-header">
            <span>限时售价</span>
            <el-switch v-model="smartPublishForm.limited_sale_enabled" size="small" />
          </div>
          <template v-if="smartPublishForm.limited_sale_enabled">
            <div class="limited-sale-hint">限时售价允许低于成本或官方价；填 0 表示活动期间免费，到结束时间后自动恢复平台售价。</div>
            <div class="sp-row">
              <div style="flex:1">
                <div class="sp-sub-label">开始时间</div>
                <el-date-picker
                  v-model="smartPublishForm.limited_sale_starts_at"
                  type="datetime"
                  value-format="YYYY-MM-DD HH:mm:ss"
                  format="YYYY-MM-DD HH:mm"
                  placeholder="默认立即生效"
                  style="width:100%"
                />
              </div>
              <div style="flex:1">
                <div class="sp-sub-label">结束时间</div>
                <el-date-picker
                  v-model="smartPublishForm.limited_sale_ends_at"
                  type="datetime"
                  value-format="YYYY-MM-DD HH:mm:ss"
                  format="YYYY-MM-DD HH:mm"
                  placeholder="选择结束时间"
                  style="width:100%"
                />
              </div>
            </div>
            <div class="sp-row" v-if="smartPublishForm.pricing_mode === 'request'">
              <div style="flex:1">
                <div class="sp-sub-label">限时按次售价 (¥/次)</div>
                <el-input-number v-model="smartPublishForm.limited_sale_per_request" :min="0" :precision="4" :step="0.01" style="width:100%" />
              </div>
            </div>
            <div class="sp-row" v-else-if="smartPublishForm.pricing_mode === 'second' || smartPublishForm.pricing_mode === 'tiered_second'">
              <div style="flex:1">
                <div class="sp-sub-label">限时按秒售价 (¥/秒)</div>
                <el-input-number v-model="smartPublishForm.limited_sale_per_second" :min="0" :precision="4" :step="0.01" style="width:100%" />
              </div>
            </div>
            <div class="sp-row" v-else>
              <div style="flex:1">
                <div class="sp-sub-label">限时输入售价 (¥/1M)</div>
                <el-input-number v-model="smartPublishForm.limited_sale_input" :min="0" :precision="4" :step="0.1" style="width:100%" />
              </div>
              <div style="flex:1">
                <div class="sp-sub-label">限时输出售价 (¥/1M)</div>
                <el-input-number v-model="smartPublishForm.limited_sale_output" :min="0" :precision="4" :step="0.1" style="width:100%" />
              </div>
            </div>
            <div class="sp-row" v-if="smartPublishForm.pricing_mode === 'token'" style="margin-top:8px">
              <div style="flex:1">
                <div class="sp-sub-label">限时缓存创建售价 (¥/1M)</div>
                <el-input-number v-model="smartPublishForm.limited_sale_cache_creation" :min="0" :precision="4" :step="0.1" style="width:100%" />
              </div>
              <div style="flex:1">
                <div class="sp-sub-label">限时缓存命中售价 (¥/1M)</div>
                <el-input-number v-model="smartPublishForm.limited_sale_cache_read" :min="0" :precision="4" :step="0.1" style="width:100%" />
              </div>
            </div>
          </template>
        </div>

        <div class="sp-section commission-risk-box">
          <div class="commission-risk-header">
            <span>渠道分成风控</span>
            <b>当前毛利率上限 {{ percentRateText(modelCommissionCapMax(smartPublishForm)) }}</b>
          </div>
          <div class="sp-row">
            <div style="flex:1">
              <div class="sp-sub-label">模型分成比例</div>
              <div class="percent-input-wrap">
                <el-input-number
                  :model-value="commissionCapPercentValue(smartPublishForm)"
                  :min="0"
                  :max="commissionCapPercentMax(smartPublishForm)"
                  :precision="2"
                  :step="1"
                  class="percent-input-number"
                  @update:model-value="setCommissionCapPercentValue(smartPublishForm, $event)"
                />
              </div>
            </div>
            <div class="commission-risk-formula">
              <span>最终比例</span>
              <strong>模型分成比例、本次保本上限取较低值</strong>
            </div>
          </div>
          <div class="commission-risk-message" :class="commissionCapMessageType(smartPublishForm)">
            {{ commissionCapMessage(smartPublishForm) }}
          </div>
        </div>

        <div class="sp-section limited-sale-box">
          <div class="limited-sale-header">
            <span>限时售价</span>
            <el-switch v-model="smartPublishForm.limited_sale_enabled" size="small" />
          </div>
          <template v-if="smartPublishForm.limited_sale_enabled">
            <div class="limited-sale-hint">限时售价允许低于成本或官方价；填 0 表示活动期间免费，到结束时间后自动恢复平台售价。</div>
            <div class="sp-row">
              <div style="flex:1">
                <div class="sp-sub-label">开始时间</div>
                <el-date-picker
                  v-model="smartPublishForm.limited_sale_starts_at"
                  type="datetime"
                  value-format="YYYY-MM-DD HH:mm:ss"
                  format="YYYY-MM-DD HH:mm"
                  placeholder="默认立即生效"
                  style="width:100%"
                />
              </div>
              <div style="flex:1">
                <div class="sp-sub-label">结束时间</div>
                <el-date-picker
                  v-model="smartPublishForm.limited_sale_ends_at"
                  type="datetime"
                  value-format="YYYY-MM-DD HH:mm:ss"
                  format="YYYY-MM-DD HH:mm"
                  placeholder="选择结束时间"
                  style="width:100%"
                />
              </div>
            </div>
            <div class="sp-row" v-if="smartPublishForm.pricing_mode === 'request'">
              <div style="flex:1">
                <div class="sp-sub-label">限时按次售价 (¥/次)</div>
                <el-input-number v-model="smartPublishForm.limited_sale_per_request" :min="0" :precision="4" :step="0.01" style="width:100%" />
              </div>
            </div>
            <div class="sp-row" v-else-if="smartPublishForm.pricing_mode === 'second' || smartPublishForm.pricing_mode === 'tiered_second'">
              <div style="flex:1">
                <div class="sp-sub-label">限时按秒售价 (¥/秒)</div>
                <el-input-number v-model="smartPublishForm.limited_sale_per_second" :min="0" :precision="4" :step="0.01" style="width:100%" />
              </div>
            </div>
            <div class="sp-row" v-else>
              <div style="flex:1">
                <div class="sp-sub-label">限时输入售价 (¥/1M)</div>
                <el-input-number v-model="smartPublishForm.limited_sale_input" :min="0" :precision="4" :step="0.1" style="width:100%" />
              </div>
              <div style="flex:1">
                <div class="sp-sub-label">限时输出售价 (¥/1M)</div>
                <el-input-number v-model="smartPublishForm.limited_sale_output" :min="0" :precision="4" :step="0.1" style="width:100%" />
              </div>
            </div>
          </template>
        </div>
      </div>

      <template #footer>
        <div class="sp-footer">
          <div class="sp-footer-info" v-if="smartPublishWaitHint">
            {{ smartPublishWaitHint }}
          </div>
          <div class="sp-footer-actions">
            <button class="btn-action" @click="smartPublishVisible = false">取消</button>
            <button class="pm-primary-btn" style="padding:7px 18px" @click="handleSmartPublish" :disabled="publishing">
              <span v-if="publishing" style="display:flex; align-items:center; gap:6px">
                <span class="video-spinner" />{{ smartPublishLoadingText }}
              </span>
              <span v-else>{{ smartPublishMode === 'update' ? '保存更新' : '确认发布' }}</span>
            </button>
          </div>
        </div>
      </template>
    </el-dialog>

    <!-- Edit Model Dialog -->
    <el-dialog v-model="dialogVisible" :title="'编辑模型'" width="520px" destroy-on-close>
      <el-form :model="form" label-position="top">
        <el-form-item label="模型 ID">
          <el-input v-model="form.model_id" disabled />
        </el-form-item>
        <div style="display:grid; grid-template-columns:1fr 1fr; gap:0 16px">
          <el-form-item label="分类">
            <DarkSelect v-model="form.category" :options="categoryOptions" :filterable="false" />
          </el-form-item>
          <el-form-item label="计价模式">
            <DarkSelect v-model="form.pricing_mode" :options="pricingModeOptions" :filterable="false" />
          </el-form-item>
        </div>
        <div style="display:grid; grid-template-columns:1fr 1fr; gap:0 16px">
          <el-form-item label="上下文长度">
            <el-input-number v-model="form.context_length" :min="0" style="width:100%" />
          </el-form-item>
          <el-form-item label="平台调用入口">
            <DarkSelect v-model="form.endpoint_type" :options="endpointTypeOptions" :filterable="false" />
          </el-form-item>
        </div>

        <el-form-item label="模型调用规范">
          <div class="contract-resolution-box" :class="{ 'is-warning': editingContractConflict }">
            <div class="contract-resolution-header">
              <div>
                <span>用户调用规范</span>
                <strong>{{ editingPublicContractLabel }}</strong>
              </div>
              <small v-if="editingContractConflict">{{ editingContractConflictText }}</small>
              <small v-else>{{ editingContractRows.length }} 个已绑定渠道已归一</small>
              <button
                v-if="editingContractRows.length && !editingContractConflict"
                class="link-btn contract-toggle-btn"
                type="button"
                @click="editingContractDetailsOpen = !editingContractDetailsOpen"
              >
                {{ editingContractDetailsOpen ? '收起' : '查看详情' }}
              </button>
            </div>
            <div v-if="editingContractDetailsVisible && editingContractRows.length" class="contract-channel-list">
              <div v-for="row in editingContractRows" :key="row.key" class="contract-channel-row">
                <span>{{ row.name }}</span>
                <code>{{ row.adapterLabel }}</code>
                <strong>{{ row.publicLabel }}</strong>
              </div>
            </div>
          </div>
        </el-form-item>

        <div class="hot-config-box compact">
          <div class="hot-config-header">
            <span>模型市场火热标签</span>
            <el-switch v-model="form.is_hot" size="small" />
          </div>
          <div class="hot-config-hint">开启后，模型市场卡片会展示“火热”标识。</div>
        </div>

        <template v-if="form.pricing_mode === 'request'">
          <div class="form-sub-title">按次计费</div>
          <div class="pricing-step-label">1. 原厂公开参考价</div>
          <div style="display:grid; grid-template-columns:1fr; gap:0 16px">
            <el-form-item label="原厂公开参考价">
              <el-input-number v-model="form.cap_per_request" :min="0" :precision="4" :step="0.01" style="width:100%" placeholder="选填，0=未填写" />
            </el-form-item>
          </div>
          <div class="channel-cost-reference-box pricing-step-box">
            <div class="channel-cost-reference-title">2. 各渠道成本价</div>
            <div class="channel-cost-reference-hint">成本在「供应商管理」维护；多个渠道时取最高成本做风险校验，不会自动生成或改写用户售价。</div>
            <div v-for="channel in editingChannelCostReferences" :key="channel.id" class="channel-cost-reference-row">
              <span class="channel-cost-reference-name">{{ channel.channel_name || '未命名供应商' }}</span>
              <code>{{ channel.upstream_model }}</code>
              <span>{{ pricingModeLabel(channel.pricing_mode) }}</span>
              <strong>{{ channelCostReferenceText(channel) }}</strong>
              <span v-if="channelCostConfirmed(channel)" class="channel-cost-confirmed">人工已确认</span>
              <span v-else class="channel-cost-unconfirmed">待确认</span>
            </div>
            <div v-if="!editingChannelCostReferences.length" class="channel-cost-reference-empty">暂无已绑定渠道</div>
            <div v-if="editingPricingModeWarning" class="channel-cost-mode-warning">
              {{ editingPricingModeWarning }} 请在上方将发布模型的计价模式调整为对应单位后再保存。
            </div>
          </div>
          <div class="pricing-step-label is-sale">3. 用户售价</div>
          <div style="display:grid; grid-template-columns:1fr 1fr; gap:0 16px">
            <el-form-item label="售价建议倍率">
              <el-input-number v-model="form.markup_ratio" :min="1" :max="5" :precision="2" :step="0.1" style="width:100%" />
            </el-form-item>
            <el-form-item label="用户售价">
              <el-input-number v-model="form.sale_per_request" :min="0" :precision="4" :step="0.01" style="width:100%" />
            </el-form-item>
          </div>
        </template>

        <template v-else-if="form.pricing_mode === 'second'">
          <div class="form-sub-title">按秒计费</div>
          <div class="pricing-step-label">1. 原厂公开参考价</div>
          <div style="display:grid; grid-template-columns:1fr; gap:0 16px">
            <el-form-item label="原厂公开参考价">
              <el-input-number v-model="form.cap_per_second" :min="0" :precision="4" :step="0.01" style="width:100%" placeholder="选填，0=未填写" />
            </el-form-item>
          </div>
          <div class="channel-cost-reference-box pricing-step-box">
            <div class="channel-cost-reference-title">2. 各渠道成本价</div>
            <div class="channel-cost-reference-hint">成本在「供应商管理」维护；多个渠道时取最高成本做风险校验，不会自动生成或改写用户售价。</div>
            <div v-for="channel in editingChannelCostReferences" :key="channel.id" class="channel-cost-reference-row">
              <span class="channel-cost-reference-name">{{ channel.channel_name || '未命名供应商' }}</span>
              <code>{{ channel.upstream_model }}</code>
              <span>{{ pricingModeLabel(channel.pricing_mode) }}</span>
              <strong>{{ channelCostReferenceText(channel) }}</strong>
              <span v-if="channelCostConfirmed(channel)" class="channel-cost-confirmed">人工已确认</span>
              <span v-else class="channel-cost-unconfirmed">待确认</span>
            </div>
            <div v-if="!editingChannelCostReferences.length" class="channel-cost-reference-empty">暂无已绑定渠道</div>
            <div v-if="editingPricingModeWarning" class="channel-cost-mode-warning">
              {{ editingPricingModeWarning }} 请在上方将发布模型的计价模式调整为对应单位后再保存。
            </div>
          </div>
          <div class="pricing-step-label is-sale">3. 用户售价</div>
          <div style="display:grid; grid-template-columns:1fr 1fr; gap:0 16px">
            <el-form-item label="售价建议倍率">
              <el-input-number v-model="form.markup_ratio" :min="1" :max="5" :precision="2" :step="0.1" style="width:100%" />
            </el-form-item>
            <el-form-item label="用户售价">
              <el-input-number v-model="form.sale_per_second" :min="0" :precision="4" :step="0.01" style="width:100%" />
            </el-form-item>
          </div>
        </template>

        <template v-else-if="form.pricing_mode === 'tiered_second'">
          <div class="form-sub-title">阶梯秒价规则</div>
          <div class="pricing-step-label">1. 原厂公开参考价</div>
          <div style="display:grid; grid-template-columns:1fr; gap:0 16px">
            <el-form-item label="原厂公开参考价">
              <el-input-number v-model="form.cap_per_second" :min="0" :precision="4" :step="0.01" style="width:100%" placeholder="选填，0=未填写" />
            </el-form-item>
          </div>
          <div class="channel-cost-reference-box pricing-step-box">
            <div class="channel-cost-reference-title">2. 各渠道成本价</div>
            <div class="channel-cost-reference-hint">成本在「供应商管理」维护；阶梯秒价仍按下方 JSON 规则保存。</div>
            <div v-for="channel in editingChannelCostReferences" :key="channel.id" class="channel-cost-reference-row">
              <span class="channel-cost-reference-name">{{ channel.channel_name || '未命名供应商' }}</span>
              <code>{{ channel.upstream_model }}</code>
              <span>{{ pricingModeLabel(channel.pricing_mode) }}</span>
              <strong>{{ channelCostReferenceText(channel) }}</strong>
              <span v-if="channelCostConfirmed(channel)" class="channel-cost-confirmed">人工已确认</span>
              <span v-else class="channel-cost-unconfirmed">待确认</span>
            </div>
            <div v-if="!editingChannelCostReferences.length" class="channel-cost-reference-empty">暂无已绑定渠道</div>
            <div v-if="editingPricingModeWarning" class="channel-cost-mode-warning">
              {{ editingPricingModeWarning }} 请在上方将发布模型的计价模式调整为对应单位后再保存。
            </div>
          </div>
          <div class="pricing-step-label is-sale">3. 用户售价规则</div>
          <el-form-item label="规则 JSON">
            <el-input v-model="form.pricing_rules_text" type="textarea" :rows="6" />
          </el-form-item>
        </template>

        <template v-else>
          <div class="form-sub-title">按 Token 计费</div>
          <div class="pricing-step-label">1. 原厂公开参考价</div>
          <div style="display:grid; grid-template-columns:1fr 1fr; gap:0 16px">
            <el-form-item label="输入原厂公开参考价">
              <el-input-number v-model="form.cap_input" :min="0" :precision="4" :step="0.1" style="width:100%" placeholder="选填，0=未填写" />
            </el-form-item>
            <el-form-item label="输出原厂公开参考价">
              <el-input-number v-model="form.cap_output" :min="0" :precision="4" :step="0.1" style="width:100%" placeholder="选填，0=未填写" />
            </el-form-item>
          </div>
          <div style="display:grid; grid-template-columns:1fr 1fr; gap:0 16px">
            <el-form-item label="缓存创建原厂公开参考价">
              <el-input-number v-model="form.cap_cache_creation" :min="0" :precision="4" :step="0.1" style="width:100%" placeholder="选填，0=未填写" />
            </el-form-item>
            <el-form-item label="缓存命中原厂公开参考价">
              <el-input-number v-model="form.cap_cache_read" :min="0" :precision="4" :step="0.1" style="width:100%" placeholder="选填，0=未填写" />
            </el-form-item>
          </div>
          <div class="channel-cost-reference-box pricing-step-box">
            <div class="channel-cost-reference-title">2. 各渠道成本价</div>
            <div class="channel-cost-reference-hint">成本在「供应商管理」维护；多个渠道时取最高成本做风险校验，不会自动生成或改写输入、输出、缓存创建、缓存命中的用户售价。</div>
            <div v-for="channel in editingChannelCostReferences" :key="channel.id" class="channel-cost-reference-row">
              <span class="channel-cost-reference-name">{{ channel.channel_name || '未命名供应商' }}</span>
              <code>{{ channel.upstream_model }}</code>
              <span>{{ pricingModeLabel(channel.pricing_mode) }}</span>
              <strong>{{ channelCostReferenceText(channel) }}</strong>
              <span v-if="channelCostConfirmed(channel)" class="channel-cost-confirmed">人工已确认</span>
              <span v-else class="channel-cost-unconfirmed">待确认</span>
            </div>
            <div v-if="!editingChannelCostReferences.length" class="channel-cost-reference-empty">暂无已绑定渠道</div>
            <div v-if="editingPricingModeWarning" class="channel-cost-mode-warning">
              {{ editingPricingModeWarning }} 请在上方将发布模型的计价模式调整为对应单位后再保存。
            </div>
          </div>
          <div class="pricing-step-label is-sale">3. 用户售价</div>
          <div style="display:grid; grid-template-columns:1fr 1fr; gap:0 16px">
            <el-form-item label="售价建议倍率">
              <el-input-number v-model="form.markup_ratio" :min="1" :max="5" :precision="2" :step="0.1" style="width:100%" />
            </el-form-item>
          </div>
          <div style="display:grid; grid-template-columns:1fr 1fr; gap:0 16px">
            <el-form-item label="输入平台售价">
              <el-input-number v-model="form.sale_input" :min="0" :precision="4" :step="0.1" style="width:100%" />
            </el-form-item>
            <el-form-item label="输出平台售价">
              <el-input-number v-model="form.sale_output" :min="0" :precision="4" :step="0.1" style="width:100%" />
            </el-form-item>
          </div>
          <div style="display:grid; grid-template-columns:1fr 1fr; gap:0 16px">
            <el-form-item label="缓存创建平台售价">
              <el-input-number v-model="form.sale_cache_creation" :min="0" :precision="4" :step="0.1" style="width:100%" />
            </el-form-item>
            <el-form-item label="缓存命中平台售价">
              <el-input-number v-model="form.sale_cache_read" :min="0" :precision="4" :step="0.1" style="width:100%" />
            </el-form-item>
          </div>
          <div class="sp-hint">缓存创建、缓存命中价格独立填写，不随输入价格或模型倍率自动生成。</div>
        </template>

        <div class="commission-risk-box edit-risk-box" :class="{ 'is-enabled': editingCommissionRiskEnabled }">
          <div class="commission-risk-header">
            <div>
              <span>渠道分成风控</span>
              <small>{{ editingCommissionRiskEnabled ? '按模型毛利限制渠道分成比例。' : '开启后配置渠道分成比例。' }}</small>
            </div>
            <div class="commission-risk-actions">
              <b v-if="editingCommissionRiskEnabled">保本上限 {{ percentRateText(modelCommissionCapMax(form)) }}</b>
              <el-switch
                v-model="editingCommissionRiskEnabled"
                size="small"
                @change="handleCommissionRiskToggle(form, $event)"
              />
            </div>
          </div>
          <template v-if="editingCommissionRiskEnabled">
            <div class="commission-risk-grid">
              <div class="commission-risk-control">
                <div class="sp-sub-label">模型分成比例</div>
                <div class="percent-input-wrap">
                  <el-input-number
                    :model-value="commissionCapPercentValue(form)"
                    :min="0"
                    :max="commissionCapPercentMax(form)"
                    :precision="2"
                    :step="1"
                    class="percent-input-number"
                    @update:model-value="setCommissionCapPercentValue(form, $event)"
                  />
                </div>
                <small>留空或 0 表示该模型暂不产生渠道分成。</small>
              </div>
              <div class="commission-risk-formula">
                <span>实际结算比例</span>
                <strong>取模型分成比例与保本上限的较低值</strong>
                <small>赠送抵扣后仍按保本规则保护毛利。</small>
              </div>
            </div>
            <div class="commission-risk-message" :class="commissionCapMessageType(form)">
              {{ commissionCapMessage(form) }}
            </div>
          </template>
        </div>

        <div class="hot-config-box compact">
          <div class="hot-config-header">
            <span>模型市场火热标签</span>
            <el-switch v-model="form.is_hot" size="small" />
          </div>
          <div class="hot-config-hint">开启后，模型市场卡片会展示“火热”标识。</div>
        </div>

        <div class="limited-sale-box">
          <div class="limited-sale-header">
            <span>限时售价</span>
            <el-switch v-model="form.limited_sale_enabled" size="small" />
          </div>
          <template v-if="form.limited_sale_enabled">
            <div class="limited-sale-hint">限时售价允许低于成本或官方价；填 0 表示活动期间免费，到结束时间后自动恢复平台售价。</div>
            <div style="display:grid; grid-template-columns:1fr 1fr; gap:0 16px">
              <el-form-item label="开始时间">
                <el-date-picker
                  v-model="form.limited_sale_starts_at"
                  type="datetime"
                  value-format="YYYY-MM-DD HH:mm:ss"
                  format="YYYY-MM-DD HH:mm"
                  placeholder="默认立即生效"
                  style="width:100%"
                />
              </el-form-item>
              <el-form-item label="结束时间">
                <el-date-picker
                  v-model="form.limited_sale_ends_at"
                  type="datetime"
                  value-format="YYYY-MM-DD HH:mm:ss"
                  format="YYYY-MM-DD HH:mm"
                  placeholder="选择结束时间"
                  style="width:100%"
                />
              </el-form-item>
            </div>
            <div v-if="form.pricing_mode === 'request'" style="display:grid; grid-template-columns:1fr; gap:0 16px">
              <el-form-item label="限时按次售价">
                <el-input-number v-model="form.limited_sale_per_request" :min="0" :precision="4" :step="0.01" style="width:100%" />
              </el-form-item>
            </div>
            <div v-else-if="form.pricing_mode === 'second' || form.pricing_mode === 'tiered_second'" style="display:grid; grid-template-columns:1fr; gap:0 16px">
              <el-form-item label="限时按秒售价">
                <el-input-number v-model="form.limited_sale_per_second" :min="0" :precision="4" :step="0.01" style="width:100%" />
              </el-form-item>
            </div>
            <div v-else style="display:grid; grid-template-columns:1fr 1fr; gap:0 16px">
              <el-form-item label="限时输入售价">
                <el-input-number v-model="form.limited_sale_input" :min="0" :precision="4" :step="0.1" style="width:100%" />
              </el-form-item>
              <el-form-item label="限时输出售价">
                <el-input-number v-model="form.limited_sale_output" :min="0" :precision="4" :step="0.1" style="width:100%" />
              </el-form-item>
            </div>
            <div v-if="form.pricing_mode === 'token'" style="display:grid; grid-template-columns:1fr 1fr; gap:0 16px">
              <el-form-item label="限时缓存创建售价">
                <el-input-number v-model="form.limited_sale_cache_creation" :min="0" :precision="4" :step="0.1" style="width:100%" />
              </el-form-item>
              <el-form-item label="限时缓存命中售价">
                <el-input-number v-model="form.limited_sale_cache_read" :min="0" :precision="4" :step="0.1" style="width:100%" />
              </el-form-item>
            </div>
          </template>
        </div>

        <el-form-item label="展示名称">
          <el-input v-model="form.display_name" placeholder="默认同模型 ID" />
        </el-form-item>
        <el-form-item label="模型说明">
          <el-input
            v-model="form.description"
            type="textarea"
            :rows="3"
            maxlength="1000"
            show-word-limit
            placeholder="模型市场对外展示的介绍文案"
          />
        </el-form-item>
        <template v-if="modelExamplesEnabled && ['image', 'video'].includes(form.category)">
          <el-form-item label="示例提示词">
            <el-input
              v-model="form.example_prompt"
              type="textarea"
              :rows="3"
              maxlength="2000"
              show-word-limit
              placeholder="填写测试广场展示用的示例提示词，用户可直接看到效果参考"
            />
          </el-form-item>
          <el-form-item label="示例素材 JSON">
            <el-input
              v-model="form.example_assets_text"
              type="textarea"
              :rows="8"
              placeholder='[{"type":"image","url":"https://example.com/demo.png","title":"示例 1"}]
[{"type":"video","url":"https://example.com/demo.mp4","cover_url":"https://example.com/demo.jpg","title":"视频示例"}]'
            />
            <div class="sp-hint">支持字段：type、url、cover_url、title、description。图像模型可配置多条，视频模型通常配置 1 条。</div>
          </el-form-item>
        </template>
      </el-form>
      <template #footer>
        <button class="btn-action" @click="dialogVisible = false">取消</button>
        <button class="pm-primary-btn" @click="handleSave" :disabled="saving">{{ saving ? '保存中...' : '保存' }}</button>
      </template>
    </el-dialog>

    <!-- Add Provider Dialog (Enhanced) -->
    <el-dialog v-model="addProviderVisible" :title="'为 ' + (selectedModel?.model_id || '') + ' 添加供应商'" width="680px" destroy-on-close>
      <div class="ap-dialog">
        <!-- Step 1: Select channel -->
        <div class="ap-section">
          <div class="sp-label">选择供应商</div>
          <DarkSelect v-model="providerForm.channel_id" :options="channelOptions"
            placeholder="搜索供应商..." @change="onProviderChannelChange" />
        </div>

        <!-- Step 2: Select models from channel -->
        <div v-if="providerForm.channel_id && providerChannelModels.length" class="ap-section">
          <div class="sp-label">
            选择要绑定的模型
            <span style="font-weight:400; color:#475569; margin-left:8px">
              已选 {{ selectedProviderModelCount }} / {{ providerChannelModels.length }}
              <template v-if="providerModelSearch.trim()"> · 显示 {{ filteredProviderChannelModels.length }}</template>
            </span>
            <button class="link-btn" style="margin-left:8px; padding:2px 6px; font-size:11px"
              @click="selectFilteredProviderModels">全选结果</button>
            <button class="link-btn" style="padding:2px 6px; font-size:11px"
              @click="clearProviderModelSelection">全不选</button>
          </div>
          <div class="ap-model-toolbar">
            <el-input
              v-model="providerModelSearch"
              clearable
              placeholder="搜索模型名，例如 qwen3.6、35b、claude"
            />
          </div>
          <div v-if="filteredProviderChannelModels.length" class="ap-model-list">
            <div v-for="m in filteredProviderChannelModels" :key="m.id" class="ap-model-row"
              :class="{ disabled: m._alreadyBound, selected: m._selected }">
              <input type="checkbox" v-model="m._selected" :disabled="m._alreadyBound"
                style="accent-color:var(--color-primary); flex-shrink:0" />
              <div class="ap-model-info">
                <span class="ap-model-name">{{ m.model_name || m.upstream_model }}</span>
                <span v-if="m.model_name && m.model_name !== m.upstream_model" class="ap-model-upstream">上游：{{ m.upstream_model }}</span>
                <span v-if="m._alreadyBound" class="bound-tag">已绑定</span>
              </div>
              <div class="ap-model-price">
                ¥{{ m.input_price }} / ¥{{ m.output_price }}
                <span class="price-unit">/1M</span>
              </div>
              <div class="ap-model-test" v-if="m.test_status">
                <span class="test-btn" :class="m.test_status" style="cursor:default; min-width:auto">
                  {{ m.test_status === 'ok' ? m.test_latency_ms + 'ms' : '失败' }}
                </span>
              </div>
            </div>
          </div>
          <div v-else class="ap-empty ap-empty-compact">没有匹配的模型</div>
        </div>

        <div v-if="providerForm.channel_id && !providerChannelModels.length" class="ap-empty">
          该供应商没有配置模型
        </div>
      </div>

      <template #footer>
        <button class="btn-action" @click="addProviderVisible = false">取消</button>
        <button class="pm-primary-btn" @click="handleAddProviderBatch" :disabled="addingProvider">
          {{ addingProvider ? '绑定中...' : '绑定选中模型' }}
        </button>
      </template>
    </el-dialog>

    <!-- Manual Publish Dialog (Redesigned) -->
    <el-dialog v-model="manualPublishVisible" width="860px" destroy-on-close :show-close="false" class="mp-dialog-wrapper">
      <template #header>
        <div class="mp-header">
          <div class="mp-header-left">
            <div class="mp-title">手动聚合发布</div>
            <div class="mp-subtitle">从多个供应商挑选模型，聚合为一个对外模型发布</div>
          </div>
          <button class="mp-close" @click="manualPublishVisible = false">&times;</button>
        </div>
      </template>

      <div class="mp-body">
        <!-- Left: Model Config -->
        <div class="mp-left">
          <div class="mp-panel">
            <div class="mp-panel-title">
              <span class="mp-step">1</span> 模型配置
            </div>
            <div class="mp-field">
              <label>对外模型名</label>
              <el-input v-model="manualPublishForm.model_id" placeholder="如 gpt-4o" />
            </div>
            <div class="mp-field">
              <label>模型说明</label>
              <el-input
                v-model="manualPublishForm.description"
                type="textarea"
                :rows="3"
                maxlength="1000"
                show-word-limit
                placeholder="填写模型市场展示用的介绍文案"
              />
            </div>
            <div class="mp-field-row">
              <div class="mp-field">
                <label>分类</label>
                <DarkSelect v-model="manualPublishForm.category" :options="categoryOptions" :filterable="false" />
              </div>
              <div class="mp-field">
                <label>上下文</label>
                <el-input-number v-model="manualPublishForm.context_length" :min="0" style="width:100%" />
              </div>
            </div>
            <div class="mp-field-row">
              <div class="mp-field">
                <label>计价模式</label>
                <DarkSelect v-model="manualPublishForm.pricing_mode" :options="pricingModeOptions" :filterable="false" />
              </div>
              <div class="mp-field">
                <label>平台调用入口</label>
                <DarkSelect v-model="manualPublishForm.endpoint_type" :options="endpointTypeOptions" :filterable="false" />
              </div>
            </div>
            <div class="pricing-step-label is-sale">用户售价</div>
            <div class="mp-field-row">
              <div class="mp-field">
                <label>售价建议倍率</label>
                <el-input-number v-model="manualPublishForm.markup_ratio" :min="1" :max="5" :precision="2" :step="0.1" style="width:100%" />
              </div>
            </div>
            <div class="hot-config-box compact manual-hot-box">
              <div class="hot-config-header">
                <span>模型市场火热标签</span>
                <el-switch v-model="manualPublishForm.is_hot" size="small" />
              </div>
              <div class="hot-config-hint">开启后，用户会在模型市场卡片上看到“火热”标识。</div>
            </div>
            <div class="mp-field-row" v-if="manualPublishForm.pricing_mode === 'request'">
              <div class="mp-field">
                <label>用户售价 (¥/次)</label>
                <el-input-number v-model="manualPublishForm.sale_per_request" :min="0" :precision="4" :step="0.01" style="width:100%" />
              </div>
            </div>
            <div class="mp-field-row" v-else-if="manualPublishForm.pricing_mode === 'second'">
              <div class="mp-field">
                <label>用户售价 (¥/秒)</label>
                <el-input-number v-model="manualPublishForm.sale_per_second" :min="0" :precision="4" :step="0.01" style="width:100%" />
              </div>
            </div>
            <div class="mp-field-row" v-else>
              <div class="mp-field">
                <label>输入售价 (¥/1M)</label>
                <el-input-number v-model="manualPublishForm.sale_input" :min="0" :precision="4" :step="0.1" style="width:100%" />
              </div>
              <div class="mp-field">
                <label>输出售价 (¥/1M)</label>
                <el-input-number v-model="manualPublishForm.sale_output" :min="0" :precision="4" :step="0.1" style="width:100%" />
              </div>
            </div>
            <div class="mp-field-row" v-if="manualPublishForm.pricing_mode === 'token'">
              <div class="mp-field">
                <label>缓存创建售价 (¥/1M)</label>
                <el-input-number v-model="manualPublishForm.sale_cache_creation" :min="0" :precision="4" :step="0.1" style="width:100%" />
              </div>
              <div class="mp-field">
                <label>缓存命中售价 (¥/1M)</label>
                <el-input-number v-model="manualPublishForm.sale_cache_read" :min="0" :precision="4" :step="0.1" style="width:100%" />
              </div>
            </div>
            <div v-if="manualPublishForm.pricing_mode === 'token'" class="sp-hint">缓存创建、缓存命中是独立价格，请按渠道报价手动填写。</div>
            <div class="commission-risk-box manual-risk-box" :class="{ 'is-enabled': manualCommissionRiskEnabled }">
              <div class="commission-risk-header">
                <div>
                  <span>渠道分成风控</span>
                  <small>{{ manualCommissionRiskEnabled ? '按模型毛利限制渠道分成比例。' : '开启后配置渠道分成比例。' }}</small>
                </div>
                <div class="commission-risk-actions">
                  <b v-if="manualCommissionRiskEnabled">保本上限 {{ percentRateText(modelCommissionCapMax(manualPublishForm)) }}</b>
                  <el-switch
                    v-model="manualCommissionRiskEnabled"
                    size="small"
                    @change="handleCommissionRiskToggle(manualPublishForm, $event)"
                  />
                </div>
              </div>
              <template v-if="manualCommissionRiskEnabled">
                <div class="commission-risk-grid">
                  <div class="commission-risk-control">
                    <div class="sp-sub-label">模型分成比例</div>
                    <div class="percent-input-wrap">
                      <el-input-number
                        :model-value="commissionCapPercentValue(manualPublishForm)"
                        :min="0"
                        :max="commissionCapPercentMax(manualPublishForm)"
                        :precision="2"
                        :step="1"
                        class="percent-input-number"
                        @update:model-value="setCommissionCapPercentValue(manualPublishForm, $event)"
                      />
                    </div>
                    <small>留空或 0 表示该模型暂不产生渠道分成。</small>
                  </div>
                  <div class="commission-risk-formula">
                    <span>实际结算比例</span>
                    <strong>取模型分成比例与保本上限的较低值</strong>
                    <small>赠送抵扣后仍按保本规则保护毛利。</small>
                  </div>
                </div>
                <div class="commission-risk-message" :class="commissionCapMessageType(manualPublishForm)">
                  {{ commissionCapMessage(manualPublishForm) }}
                </div>
              </template>
            </div>
            <div class="hot-config-box compact manual-hot-box">
              <div class="hot-config-header">
                <span>模型市场火热标签</span>
                <el-switch v-model="manualPublishForm.is_hot" size="small" />
              </div>
              <div class="hot-config-hint">开启后，用户会在模型市场卡片上看到“火热”标识。</div>
            </div>
            <div class="limited-sale-box manual-limited-sale">
              <div class="limited-sale-header">
                <span>限时售价</span>
                <el-switch v-model="manualPublishForm.limited_sale_enabled" size="small" />
              </div>
              <template v-if="manualPublishForm.limited_sale_enabled">
                <div class="limited-sale-hint">限时售价允许低于成本或官方价；填 0 表示活动期间免费，到结束时间后自动恢复用户售价。</div>
                <div class="mp-field-row">
                  <div class="mp-field">
                    <label>开始时间</label>
                    <el-date-picker
                      v-model="manualPublishForm.limited_sale_starts_at"
                      type="datetime"
                      value-format="YYYY-MM-DD HH:mm:ss"
                      format="YYYY-MM-DD HH:mm"
                      placeholder="默认立即生效"
                      style="width:100%"
                    />
                  </div>
                  <div class="mp-field">
                    <label>结束时间</label>
                    <el-date-picker
                      v-model="manualPublishForm.limited_sale_ends_at"
                      type="datetime"
                      value-format="YYYY-MM-DD HH:mm:ss"
                      format="YYYY-MM-DD HH:mm"
                      placeholder="选择结束时间"
                      style="width:100%"
                    />
                  </div>
                </div>
                <div class="mp-field-row" v-if="manualPublishForm.pricing_mode === 'request'">
                  <div class="mp-field">
                    <label>限时售价 (¥/次)</label>
                    <el-input-number v-model="manualPublishForm.limited_sale_per_request" :min="0" :precision="4" :step="0.01" style="width:100%" />
                  </div>
                </div>
                <div class="mp-field-row" v-else-if="manualPublishForm.pricing_mode === 'second' || manualPublishForm.pricing_mode === 'tiered_second'">
                  <div class="mp-field">
                    <label>限时售价 (¥/秒)</label>
                    <el-input-number v-model="manualPublishForm.limited_sale_per_second" :min="0" :precision="4" :step="0.01" style="width:100%" />
                  </div>
                </div>
                <div class="mp-field-row" v-else>
                  <div class="mp-field">
                    <label>限时输入售价</label>
                    <el-input-number v-model="manualPublishForm.limited_sale_input" :min="0" :precision="4" :step="0.1" style="width:100%" />
                  </div>
                  <div class="mp-field">
                    <label>限时输出售价</label>
                    <el-input-number v-model="manualPublishForm.limited_sale_output" :min="0" :precision="4" :step="0.1" style="width:100%" />
                  </div>
                </div>
                <div class="mp-field-row" v-if="manualPublishForm.pricing_mode === 'token'">
                  <div class="mp-field">
                    <label>限时缓存创建售价</label>
                    <el-input-number v-model="manualPublishForm.limited_sale_cache_creation" :min="0" :precision="4" :step="0.1" style="width:100%" />
                  </div>
                  <div class="mp-field">
                    <label>限时缓存命中售价</label>
                    <el-input-number v-model="manualPublishForm.limited_sale_cache_read" :min="0" :precision="4" :step="0.1" style="width:100%" />
                  </div>
                </div>
              </template>
            </div>
          </div>

          <!-- Binding list -->
          <div class="mp-panel">
            <div class="mp-panel-title">
              <span class="mp-step">3</span> 已绑定
              <span class="mp-count">{{ manualPublishForm.bindings.length }}</span>
              <DarkSelect
                v-if="manualPublishForm.bindings.length >= 2"
                v-model="manualSplitMode"
                :options="trafficModeOptions"
                :filterable="false"
                class="mp-split-select"
              />
            </div>
            <div v-if="manualPublishForm.bindings.length" class="mp-binding-list">
              <div v-for="(b, i) in manualPublishForm.bindings" :key="i" class="mp-binding-item">
                <div class="mp-binding-main">
                  <span class="mp-binding-model">{{ b.upstream_model }}</span>
                  <span class="mp-binding-channel">
                    <span class="provider-tag" :style="{ background: providerColor(b.provider) + '18', color: providerColor(b.provider) }">{{ b.provider }}</span>
                    {{ b.channel_name }}
                  </span>
                </div>
                <span class="mp-binding-price">{{ channelCostReferenceText(b) }}</span>
                <span v-if="!smartChannelHasPrice(b)" class="channel-cost-unconfirmed">待确认</span>
                <div v-if="manualSplitMode === 'split'" class="mp-binding-split" @click.stop>
                  <input
                    class="sp-split-input"
                    type="number"
                    min="1"
                    max="99"
                    :value="manualSplitShares[manualBindingKey(b)] ?? 0"
                    @change="handleManualShareChange(b, $event.target.value)"
                  />
                  <span class="sp-split-unit">%</span>
                </div>
                <button class="mp-remove-btn" @click="manualPublishForm.bindings.splice(i, 1)" title="移除">&times;</button>
              </div>
            </div>
            <div v-else class="mp-binding-empty">
              从右侧选择供应商和模型添加到这里
            </div>
          </div>
        </div>

        <!-- Right: supplier selector -->
        <div class="mp-right">
          <div class="mp-panel" style="flex:1; display:flex; flex-direction:column">
            <div class="mp-panel-title">
              <span class="mp-step">2</span> 选择供应商模型
            </div>
            <div class="mp-field" style="margin-bottom:12px">
              <DarkSelect v-model="manualPublishForm.channel_id" :options="channelOptions"
                placeholder="选择供应商..." @change="onManualChannelChange" />
            </div>

            <div v-if="manualChannelModels.length" class="mp-model-picker">
              <div class="mp-picker-toolbar">
                <span class="mp-picker-info">{{ manualChannelModels.filter(m => m._selected).length }} / {{ manualChannelModels.length }} 已选</span>
                <div style="display:flex; gap:6px">
                  <button class="mp-mini-btn" @click="manualChannelModels.forEach(m => m._selected = true)">全选</button>
                  <button class="mp-mini-btn" @click="manualChannelModels.forEach(m => m._selected = false)">清空</button>
                </div>
              </div>
              <div class="mp-model-scroll">
                <div v-for="m in manualChannelModels" :key="m.id" class="mp-model-card"
                  :class="{ selected: m._selected }" @click="m._selected = !m._selected">
                  <div class="mp-model-card-check">
                    <input type="checkbox" v-model="m._selected" style="accent-color:var(--color-primary)" @click.stop />
                  </div>
                  <div class="mp-model-card-body">
                    <div class="mp-model-card-name">{{ m.model_name || m.upstream_model }}</div>
                    <div v-if="m.model_name && m.model_name !== m.upstream_model" class="mp-model-card-upstream">上游：{{ m.upstream_model }}</div>
                    <div class="mp-model-card-meta">
                      <span class="mp-meta-price">输入 ¥{{ m.input_price }} · 输出 ¥{{ m.output_price }}</span>
                      <span v-if="m.test_status === 'ok'" class="mp-meta-test ok">{{ m.test_latency_ms }}ms</span>
                      <span v-else-if="m.test_status === 'error'" class="mp-meta-test fail">失败</span>
                    </div>
                  </div>
                </div>
              </div>
              <button class="mp-add-btn" @click="addManualSelectedToList"
                :disabled="!manualChannelModels.some(m => m._selected)">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/></svg>
                添加选中到绑定列表
              </button>
            </div>

            <div v-else-if="manualPublishForm.channel_id" class="mp-binding-empty" style="flex:1; display:flex; align-items:center; justify-content:center">
              该供应商没有配置模型
            </div>
            <div v-else class="mp-binding-empty" style="flex:1; display:flex; align-items:center; justify-content:center">
              请先选择一个供应商
            </div>
          </div>
        </div>
      </div>

      <template #footer>
        <div class="mp-footer">
          <div class="mp-footer-info" v-if="manualPublishForm.bindings.length">
            将发布为 <b>{{ manualPublishForm.model_id || '...' }}</b>，绑定 {{ manualPublishForm.bindings.length }} 个供应商模型
            <span v-if="manualPublishWaitHint"> · {{ manualPublishWaitHint }}</span>
          </div>
          <div class="mp-footer-actions">
            <button class="btn-action" @click="manualPublishVisible = false">取消</button>
            <button class="pm-primary-btn" @click="handleManualPublish" :disabled="publishing || !manualPublishForm.model_id || !manualPublishForm.bindings.length">
              <span v-if="publishing" style="display:flex; align-items:center; gap:6px">
                <span class="video-spinner" />{{ manualPublishLoadingText }}
              </span>
              <span v-else>确认发布</span>
            </button>
          </div>
        </div>
      </template>
    </el-dialog>

  </div>
</template>

<script setup>
import { ref, reactive, computed, nextTick, onMounted, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import DarkSelect from '../components/DarkSelect.vue'
import {
  getPublishedModels, updatePublishedModel, deletePublishedModel,
  togglePublishedModel, getModelProviders, addModelProvider, removeModelProvider,
  updateProviderOrder,
  testModelProviders, recheckAllModels, getChannels,
  smartDiscover, smartPublish, smartTest,
  exportPublishedModels,
} from '../api'
import { formatServerDateTime } from '../utils/datetime'
import { moveProviderBinding } from '../utils/provider-priority'
import { rebalancePercentages, splitPercentages } from '../utils/traffic-split'
import {
  universalEndpointOptions,
  endpointTypeForProtocolProfile,
  endpointLabel,
  publicContractLabel,
  publicContractProfileForUpstreamAdapter,
  protocolProfileLabel,
} from '../utils/adapter-profiles'
import { channelCostLabel, maxChannelCostReference, normalizeChannelPricingMode } from '../utils/channel-model-costs'
import { buildModelVendorTabs, getModelVendor } from '../utils/model-vendors'

// ── View mode ──
const viewMode = ref('discover')

// ── Discover state ──
const discoverModels = ref([])
const discoverLoading = ref(false)
const discoverTab = ref('all')
const discoverFilter = ref('')
const discoverChannelFilter = ref('')
const discoverVendorFilter = ref('')

// ── Published models state ──
const models = ref([])
const loading = ref(false)
const rechecking = ref(false)
const exporting = ref(false)
const search = ref('')
const activeTab = ref('all')
const publishedVendorFilter = ref('')
const latestRecheckResult = ref(null)
const recheckResultFilter = ref('')
const recheckResultDismissed = ref(false)

const RECHECK_RESULT_STORAGE_KEY = 'ogllmapi.publishedModels.recheckResult.v1'

const UNTESTED_HINT_CATEGORIES = new Set(['image', 'video', 'transcribe', 'transcription'])
const MEDIA_PROBE_CATEGORIES = new Set(['image', 'video'])
const SAFE_MEDIA_PROTOCOLS = new Set(['vidu_text2video', 'vidu_img2video', 'vidu_text2image', 'kling_text2image'])
function showUntestedHint(model) {
  return model?.test_status === 'untested' && UNTESTED_HINT_CATEGORIES.has(model?.category)
}
function modelStatusLabel(status) {
  return { ok: '可用', failed: '不可用', untested: '未验证' }[status] || '未知'
}
function normalizeRecheckResult(result) {
  if (!result || typeof result !== 'object') return null
  const results = Array.isArray(result.results)
    ? result.results.filter(item => item && item.model_id).map(item => ({
      ...item,
      status: item.status || 'untested',
    }))
    : []
  if (!results.length) return null
  const ok = results.filter(item => item.status === 'ok').length
  const failed = results.filter(item => item.status === 'failed').length
  const skipped = results.filter(item => item.status === 'untested').length
  return {
    ...result,
    results,
    total: Number(result.total ?? results.length),
    ok: Number(result.ok ?? ok),
    failed: Number(result.failed ?? failed),
    skipped: Number(result.skipped ?? skipped),
    checked_at: result.checked_at || null,
  }
}
function loadStoredRecheckResult() {
  try {
    return normalizeRecheckResult(JSON.parse(localStorage.getItem(RECHECK_RESULT_STORAGE_KEY) || 'null'))
  } catch {
    return null
  }
}
function persistRecheckResult(result) {
  try {
    if (result) localStorage.setItem(RECHECK_RESULT_STORAGE_KEY, JSON.stringify(result))
    else localStorage.removeItem(RECHECK_RESULT_STORAGE_KEY)
  } catch {
    // 浏览器禁用本地存储时，页面内状态仍然可用。
  }
}
function setLatestRecheckResult(result, { persist = true } = {}) {
  const normalized = normalizeRecheckResult(result)
  latestRecheckResult.value = normalized
  recheckResultDismissed.value = false
  if (persist) persistRecheckResult(normalized)
}
function findPublishedModel(modelId) {
  return models.value.find(m => m.model_id === modelId)
}
function recheckModelName(result) {
  const model = findPublishedModel(result?.model_id)
  return model?.display_name || result?.display_name || result?.model_id || '未知模型'
}
function recheckReasonText(result) {
  if (result?.error) return result.error
  if (result?.status === 'untested') return '批量安全检测已跳过真实媒体探测'
  if (result?.status === 'failed') return '所有已测渠道均不可用'
  return '检测完成'
}
function openRecheckModel(result) {
  const model = findPublishedModel(result?.model_id)
  if (!model) {
    ElMessage.warning('模型已不在当前发布列表')
    return
  }
  selectedModel.value = model
  drawerVisible.value = true
}
function isMediaCategory(category) {
  return MEDIA_PROBE_CATEGORIES.has(String(category || '').toLowerCase())
}
function isSafeMediaProbeChannel(channel = {}) {
  const profile = String(channel.protocol_profile || '').trim()
  const provider = String(channel.provider || channel.channel_provider || '').trim().toLowerCase()
  const endpoint = String(channel.endpoint_type || '').trim()
  return (
    SAFE_MEDIA_PROTOCOLS.has(profile) ||
    (profile === 'kling_text2image') ||
    (provider === 'kling' && ['responses', 'images_generations'].includes(endpoint))
  )
}
function channelMayCreateMediaTask(channel = {}, category = '') {
  return isMediaCategory(channel.category || category) && !isSafeMediaProbeChannel(channel)
}
function channelsNeedingRealMediaProbe(channels = [], category = '') {
  return channels.filter(channel => channelMayCreateMediaTask(channel, category))
}
function channelTestActionLabel(channel, category = '') {
  return channelMayCreateMediaTask(channel, category) ? '联调探测' : '检测'
}
function discoverCardTestButtonText(model) {
  return channelsNeedingRealMediaProbe(model?.channels || [], model?.category).length ? '全部探测' : '全部检测'
}
async function confirmRealMediaProbe(channels, category = '') {
  const risky = channelsNeedingRealMediaProbe(channels, category)
  if (!risky.length) return true
  try {
    await ElMessageBox.confirm(
      `将对 ${risky.length} 个图片/视频供应商发起真实探测，可能产生上游费用。`,
      '真实探测确认',
      {
        type: 'warning',
        confirmButtonText: '继续探测',
        cancelButtonText: '取消',
      },
    )
    return true
  } catch {
    return false
  }
}

// ── Detail panel state ──
const selectedModel = ref(null)
const panelProviders = ref([])
const panelProvidersLoading = ref(false)
const panelTesting = ref(false)
const panelOrdering = ref(false)
const panelSplitSaving = ref(false)
const panelTestResults = ref([])
const panelTestOkCount = computed(() => panelTestResults.value.filter(r => r.status === 'ok').length)

// 所有绑定处于同一路由层即视为分流模式；分层主备时保持原有交互。
const panelSplitMode = computed(() => {
  const providers = panelProviders.value
  if (providers.length < 2) return false
  return new Set(providers.map(provider => Number(provider.priority ?? 0))).size === 1
})
const panelProviderShares = computed(() => splitPercentages(panelProviders.value))

// ── Drawer ──
const drawerVisible = ref(false)

// ── Dialogs ──
const dialogVisible = ref(false)
const saving = ref(false)
const addProviderVisible = ref(false)
const addingProvider = ref(false)
const allChannels = ref([])
const smartPublishVisible = ref(false)
const smartPublishMode = ref('create')
const smartPublishTarget = ref(null)
const publishing = ref(false)
const smartPublishInitializing = ref(false)

const categoryOptions = [
  { value: 'chat', label: '对话' },
  { value: 'embedding', label: '向量' },
  { value: 'image', label: '图像' },
  { value: 'video', label: '视频' },
  { value: 'audio', label: '音频' },
  { value: 'rerank', label: '重排序' },
]
const pricingModeOptions = [
  { value: 'token', label: '按 Token' },
  { value: 'request', label: '按次' },
  { value: 'second', label: '按秒' },
  { value: 'tiered_second', label: '阶梯秒价' },
]
const trafficModeOptions = [
  { value: 'failover', label: '主备降级' },
  { value: 'split', label: '按比例分流' },
]
const endpointTypeOptions = universalEndpointOptions
const channelOptions = computed(() =>
  allChannels.value.map(ch => ({
    value: ch.id,
    label: ch.name,
    desc: `${ch.provider} · ${ch.models?.length || 0} 个模型`,
  }))
)

// TODO: Re-enable after the model example flow is finalized.
const modelExamplesEnabled = false

const defaultForm = () => ({
  model_id: '', display_name: '', description: '', example_prompt: '', example_assets_text: '', category: 'chat',
  is_hot: false,
  input_price: 0, output_price: 0, price_per_request: 0, context_length: 8000,
  price_cap_input: 0, price_cap_output: 0, price_cap_request: 0,
  cost_input: 0, cost_output: 0, cost_cache_creation: 0, cost_cache_read: 0, cost_per_request: 0, cost_per_second: 0,
  cap_input: 0, cap_output: 0, cap_cache_creation: 0, cap_cache_read: 0, cap_per_request: 0, cap_per_second: 0,
  sale_input: 0, sale_output: 0, sale_cache_creation: 0, sale_cache_read: 0, sale_per_request: 0, sale_per_second: 0,
  distribution_commission_cap_rate: 0,
  _commissionCapTouched: false,
  limited_sale_enabled: false, limited_sale_starts_at: '', limited_sale_ends_at: '',
  limited_sale_input: 0, limited_sale_output: 0, limited_sale_cache_creation: 0, limited_sale_cache_read: 0,
  limited_sale_per_request: 0, limited_sale_per_second: 0,
  pricing_mode: 'token', pricing_rules_text: '', markup_ratio: 1.3,
  price_source_cost: '', price_source_cap: '',
  endpoint_type: 'chat_completions',
  contract_profile: '',
  contract_fixed_parameters: null,
  contract_allowed_parameters: null,
})
const form = reactive(defaultForm())
// 编辑发布模型时单独保存最新的渠道成本引用。不能只读列表初次加载的
// 快照，否则用户刚在“供应商管理”确认成本，发布弹窗仍可能显示旧状态。
const editingChannelReferences = ref([])
const providerForm = reactive({ channel_id: '', upstream_model: '', priority: 0, endpoint_type: 'chat_completions' })
const providerChannelModels = ref([])  // models in selected channel for add-provider dialog
const providerModelSearch = ref('')
const selectedProviderModelCount = computed(() => providerChannelModels.value.filter(m => m._selected).length)
const filteredProviderChannelModels = computed(() => {
  const terms = providerModelSearch.value.trim().toLowerCase().split(/\s+/).filter(Boolean)
  if (!terms.length) return providerChannelModels.value
  return providerChannelModels.value.filter(m => {
    const haystack = [
      m.upstream_model,
      m.model_name,
      m.display_name,
      m.name,
      m.endpoint_type,
      m.category,
      m.test_status,
    ].filter(Boolean).join(' ').toLowerCase()
    return terms.every(term => haystack.includes(term))
  })
})

// Manual publish state
const manualPublishVisible = ref(false)
const manualChannelModels = ref([])
const manualPublishForm = reactive({
  model_id: '', description: '', category: 'chat', context_length: 8000,
  is_hot: false,
  input_price: 0, output_price: 0, price_per_request: 0, channel_id: '', bindings: [],
  cost_input: 0, cost_output: 0, cost_cache_creation: 0, cost_cache_read: 0, cost_per_request: 0, cost_per_second: 0,
  sale_input: 0, sale_output: 0, sale_cache_creation: 0, sale_cache_read: 0, sale_per_request: 0, sale_per_second: 0,
  distribution_commission_cap_rate: 0,
  _commissionCapTouched: false,
  limited_sale_enabled: false, limited_sale_starts_at: '', limited_sale_ends_at: '',
  limited_sale_input: 0, limited_sale_output: 0, limited_sale_cache_creation: 0, limited_sale_cache_read: 0,
  limited_sale_per_request: 0, limited_sale_per_second: 0,
  markup_ratio: 1.3, pricing_mode: 'token', endpoint_type: 'chat_completions',
})
const smartPublishForm = reactive({
  model_id: '', description: '', category: 'chat', context_length: 8000,
  is_hot: false,
  input_price: 0, output_price: 0, price_per_request: 0, channels: [],
  markup: 1.3, // 兼容旧状态
  markup_ratio: 1.3,
  pricing_mode: 'token',
  cost_input: 0, cost_output: 0, cost_cache_creation: 0, cost_cache_read: 0, cost_per_request: 0, cost_per_second: 0,
  cap_input: 0, cap_output: 0, cap_cache_creation: 0, cap_cache_read: 0, cap_per_request: 0, cap_per_second: 0,
  sale_input: 0, sale_output: 0, sale_cache_creation: 0, sale_cache_read: 0, sale_per_request: 0, sale_per_second: 0,
  distribution_commission_cap_rate: 0,
  _commissionCapTouched: false,
  limited_sale_enabled: false, limited_sale_starts_at: '', limited_sale_ends_at: '',
  limited_sale_input: 0, limited_sale_output: 0, limited_sale_cache_creation: 0, limited_sale_cache_read: 0,
  limited_sale_per_request: 0, limited_sale_per_second: 0,
  pricing_rules_text: '',
  endpoint_type: 'chat_completions',
  // 厂商原价（限额参考）
  price_cap_input: 0,
  price_cap_output: 0,
  price_cap_request: 0,
})
const smartContractDetailsOpen = ref(false)
const editingContractDetailsOpen = ref(false)
const smartCommissionRiskEnabled = ref(false)
const editingCommissionRiskEnabled = ref(false)
const manualCommissionRiskEnabled = ref(false)
const smartSelectedChannelCount = computed(() => smartPublishForm.channels.filter(ch => ch.selected).length)
const smartSelectedChannels = computed(() => smartPublishForm.channels.filter(ch => ch.selected))
const smartSplitMode = ref('failover')
const smartSplitShares = computed(() => {
  const rows = smartSelectedChannels.value
  const fallback = Math.max(1, Math.round(100 / Math.max(1, rows.length)))
  return splitPercentages(rows.map(channel => ({
    id: smartProviderKey(channel),
    weight: Number(channel.split_percent) || fallback,
  })))
})
const manualSplitMode = ref('failover')
const manualBindingKey = binding => `${binding.channel_id}:${binding.channel_model_id || binding.upstream_model || ''}`
const manualSplitShares = computed(() => {
  const rows = manualPublishForm.bindings
  const fallback = Math.max(1, Math.round(100 / Math.max(1, rows.length)))
  return splitPercentages(rows.map(binding => ({
    id: manualBindingKey(binding),
    weight: Number(binding.split_percent) || fallback,
  })))
})
watch(smartSplitMode, (mode) => {
  if (mode !== 'split') return
  const rows = smartSelectedChannels.value
  if (!rows.length) return
  const base = Math.floor(100 / rows.length)
  rows.forEach((row, index) => {
    row.split_percent = base + (index === rows.length - 1 ? 100 - base * rows.length : 0)
  })
})
watch(smartSelectedChannelCount, (count) => {
  if (count < 2 && smartSplitMode.value === 'split') smartSplitMode.value = 'failover'
})
watch(manualSplitMode, (mode) => {
  if (mode !== 'split') return
  const rows = manualPublishForm.bindings
  if (!rows.length) return
  const base = Math.floor(100 / rows.length)
  rows.forEach((row, index) => {
    row.split_percent = base + (index === rows.length - 1 ? 100 - base * rows.length : 0)
  })
})
watch(() => manualPublishForm.bindings.length, (count) => {
  if (count < 2 && manualSplitMode.value === 'split') manualSplitMode.value = 'failover'
})
const smartPublicContractProfile = computed(() => contractProfileFromChannels(smartSelectedChannels.value))
const smartContractSource = computed(() => contractSourceFromChannels(
  smartSelectedChannels.value,
  smartPublicContractProfile.value,
))
const smartPublicContractLabel = computed(() => publicContractLabel(smartPublicContractProfile.value))
const smartContractRows = computed(() => contractRowsForChannels(smartSelectedChannels.value))
const smartContractConflictText = computed(() => contractConflictText(smartSelectedChannels.value))
const smartContractEndpointType = computed(() => endpointTypeForProtocolProfile(smartPublicContractProfile.value))
const smartSelectedEndpointType = computed(() => {
  const endpoints = [...new Set(smartSelectedChannels.value.map(channel => channel.endpoint_type).filter(Boolean))]
  return endpoints.length === 1 ? endpoints[0] : ''
})
const smartEndpointLocked = computed(() => !!(smartContractEndpointType.value || smartSelectedEndpointType.value))
const smartEffectiveEndpointType = computed(() => {
  if (smartContractEndpointType.value) return smartContractEndpointType.value
  return smartSelectedEndpointType.value || smartPublishForm.endpoint_type
})
const smartEndpointTypeOptions = computed(() => {
  if (!smartEndpointLocked.value) return endpointTypeOptions
  const endpointType = smartEffectiveEndpointType.value
  const option = endpointTypeOptions.find(item => item.value === endpointType)
  return option ? [option] : [{ value: endpointType, label: endpointLabel(endpointType) }]
})
// 渠道规格来自 JSON/JSONB；不能因为对象键的序列化顺序不同而误判为两套规格。
function stableJson(value) {
  if (Array.isArray(value)) return `[${value.map(stableJson).join(',')}]`
  if (value && typeof value === 'object') {
    return `{${Object.keys(value).sort().map(key => `${JSON.stringify(key)}:${stableJson(value[key])}`).join(',')}}`
  }
  return JSON.stringify(value)
}
function channelPublicContractProfile(channel) {
  return publicContractProfileForUpstreamAdapter(channel?.protocol_profile || '')
}

function contractProfileFromChannels(channels, fallback = '') {
  const profiles = [...new Set(channels.map(channelPublicContractProfile))]
  if (profiles.length === 1 && profiles[0]) return profiles[0]
  return fallback || ''
}

function contractSourceFromChannels(channels, profile = '') {
  return channels.find(channel => channelPublicContractProfile(channel) === profile) || channels[0] || null
}

function contractRowsForChannels(channels) {
  return channels.map(channel => {
    const publicProfile = channelPublicContractProfile(channel)
    return {
      key: `${channel.channel_id || channel.id}:${channel.channel_model_id || channel.upstream_model || channel.model_name || ''}`,
      name: channel.channel_name || '未命名供应商',
      adapterLabel: protocolProfileLabel(channel.protocol_profile || ''),
      publicLabel: publicContractLabel(publicProfile),
    }
  })
}

function contractConflictText(channels) {
  if (!channels.length) return ''
  const profiles = [...new Set(channels.map(channelPublicContractProfile))]
  if (profiles.length > 1) return `已选渠道对应不同用户调用规范：${profiles.map(publicContractLabel).join('、')}`
  const fixed = new Set(channels.map(channel => stableJson(channel.fixed_parameters || {})))
  const allowed = new Set(channels.map(channel => stableJson(channel.allowed_parameters || {})))
  if (fixed.size > 1 || allowed.size > 1) return '已选渠道的固定规格或用户可调参数不一致，不能作为同一个对外模型发布。'
  return ''
}

const smartContractConflict = computed(() => !!contractConflictText(smartSelectedChannels.value))
const smartContractDetailsVisible = computed(() => smartContractConflict.value || smartContractDetailsOpen.value)
const editingChannelCostReferences = computed(() => {
  return editingChannelReferences.value
})
const editingResolvedContractProfile = computed(() => contractProfileFromChannels(
  editingChannelCostReferences.value,
  form.contract_profile || '',
))
const editingContractSource = computed(() => contractSourceFromChannels(
  editingChannelCostReferences.value,
  editingResolvedContractProfile.value,
))
const editingPublicContractLabel = computed(() => publicContractLabel(editingResolvedContractProfile.value))
const editingContractRows = computed(() => contractRowsForChannels(editingChannelCostReferences.value))
const editingContractConflictText = computed(() => contractConflictText(editingChannelCostReferences.value))
const editingContractConflict = computed(() => !!editingContractConflictText.value)
const editingContractDetailsVisible = computed(() => editingContractConflict.value || editingContractDetailsOpen.value)

const editingPricingModeWarning = computed(() => {
  const modes = [...new Set(
    editingChannelCostReferences.value
      .filter(channelCostConfirmed)
      .map(channel => comparablePricingMode(channel.pricing_mode)),
  )]
  if (!modes.length) return ''
  if (modes.length > 1) return '已绑定渠道的实际计费单位不一致，不能用一个统一售价安全覆盖。'

  const channelMode = modes[0]
  const publishedMode = comparablePricingMode(form.pricing_mode)
  if (channelMode !== publishedMode) {
    return `渠道计价单位与发布模型不一致：已确认渠道均为“${pricingModeLabel(channelMode)}”，当前发布模型为“${pricingModeLabel(form.pricing_mode)}”。`
  }
  return ''
})

function isSlowImageModelName(modelName = '') {
  const name = String(modelName || '').toLowerCase()
  return name.includes('gemini') && name.includes('image')
}

function isSlowImageChannel(ch = {}) {
  return isSlowImageModelName(ch?.upstream_model || ch?.model_name || '')
}

function smartTestButtonText(ch) {
  return isSlowImageChannel(ch) ? '检测中 1-2 分钟...' : '检测中...'
}

const smartPublishWaitHint = computed(() => {
  const target = smartPublishTarget.value
  if (!target) return ''
  if ((smartPublishForm.category || target.category) === 'image' || isSlowImageModelName(target.suggested_name || target.model_name)) {
    return '图片模型联调检测较慢，发布时可能需要 1-2 分钟，请不要重复提交。'
  }
  return ''
})

const smartPublishLoadingText = computed(() => {
  const action = smartPublishMode.value === 'update' ? '更新中' : '发布中'
  return smartPublishWaitHint.value ? `${action}，预计 1-2 分钟...` : `${action}...`
})
const manualPublishWaitHint = computed(() => manualPublishForm.category === 'image' ? '图片模型发布可能需要 1-2 分钟，请不要重复提交。' : '')
const manualPublishLoadingText = computed(() => manualPublishWaitHint.value ? '发布中，预计 1-2 分钟...' : '发布中...')

// ── Discover computed ──
const discoverUnpublished = computed(() => discoverModels.value.filter(m => !m.is_published).length)

const discoverChannelNames = computed(() => {
  const names = new Set()
  discoverModels.value.forEach(m => m.channels?.forEach(ch => { if (ch.channel_name) names.add(ch.channel_name) }))
  return [...names].sort()
})

const discoverCategoryCounts = computed(() => {
  const counts = { all: discoverModels.value.length, chat: 0, embedding: 0, image: 0, video: 0, audio: 0, rerank: 0 }
  discoverModels.value.forEach(m => { if (counts[m.category] !== undefined) counts[m.category]++ })
  return counts
})

const discoverVendorTabs = computed(() => {
  return buildModelVendorTabs(discoverModels.value)
})

const filteredDiscover = computed(() => {
  let list = discoverModels.value
  if (discoverTab.value !== 'all') list = list.filter(m => m.category === discoverTab.value)
  if (discoverVendorFilter.value) list = list.filter(m => getModelVendor(m) === discoverVendorFilter.value)
  if (discoverFilter.value === 'unpublished') list = list.filter(m => !m.is_published)
  if (discoverFilter.value === 'published') list = list.filter(m => m.is_published)
  if (discoverChannelFilter.value) list = list.filter(m => m.channels?.some(ch => ch.channel_name === discoverChannelFilter.value))
  if (search.value) {
    const q = search.value.toLowerCase()
    list = list.filter(m =>
      m.suggested_name.toLowerCase().includes(q) ||
      m.variants.some(v => v.toLowerCase().includes(q))
    )
  }
  return list
})

// ── Published computed ──
const knownCategoryLabels = {
  chat: '对话',
  embedding: '向量',
  image: '图像',
  video: '视频',
  audio: '音频',
  tts: '语音',
  transcribe: '转写',
  transcription: '转写',
  rerank: '重排序',
}

const categoryCounts = computed(() => {
  const list = showUnavailable.value ? models.value : models.value.filter(m => m.test_status !== 'failed')
  const counts = { all: list.length }
  list.forEach(m => {
    const cat = m.category || 'other'
    counts[cat] = (counts[cat] || 0) + 1
  })
  return counts
})

const publishedCategoryTabs = computed(() => {
  const tabs = [{ key: 'all', label: '全部' }]
  // Add known categories that have models
  for (const [key, label] of Object.entries(knownCategoryLabels)) {
    if (categoryCounts.value[key]) tabs.push({ key, label })
  }
  // Add any unknown categories dynamically (only if they have visible models)
  models.value.forEach(m => {
    if (m.category && !knownCategoryLabels[m.category] && !tabs.find(t => t.key === m.category)) {
      if (categoryCounts.value[m.category]) tabs.push({ key: m.category, label: m.category })
    }
  })
  return tabs
})

const publishedVendorTabs = computed(() => {
  return buildModelVendorTabs(models.value)
})

const showUnavailable = ref(true)

const derivedRecheckResult = computed(() => {
  if (latestRecheckResult.value || recheckResultDismissed.value) return null
  const results = models.value
    .filter(model => ['untested', 'failed'].includes(model.test_status))
    .map(model => ({
      model_id: model.model_id,
      display_name: model.display_name,
      status: model.test_status,
      error: model.test_error,
      latency_ms: model.test_latency_ms,
      source: 'model_status',
    }))
  if (!results.length) return null
  return normalizeRecheckResult({
    source: 'model_status',
    total: models.value.length,
    ok: models.value.filter(model => model.test_status === 'ok').length,
    failed: results.filter(item => item.status === 'failed').length,
    skipped: results.filter(item => item.status === 'untested').length,
    results,
  })
})

const currentRecheckResult = computed(() => latestRecheckResult.value || derivedRecheckResult.value)

const latestRecheckResults = computed(() => {
  const results = currentRecheckResult.value?.results
  if (!Array.isArray(results)) return []
  return results.map(item => {
    const model = findPublishedModel(item.model_id)
    if (!model) return item
    const status = model.test_status || item.status
    return {
      ...item,
      status,
      error: status === 'ok' ? null : (model.test_error || item.error),
      latency_ms: model.test_latency_ms ?? item.latency_ms,
    }
  })
})

const recheckOkCount = computed(() => latestRecheckResults.value.filter(item => item.status === 'ok').length)
const recheckUntestedResults = computed(() => latestRecheckResults.value.filter(item => item.status === 'untested'))
const recheckFailedResults = computed(() => latestRecheckResults.value.filter(item => item.status === 'failed'))
const recheckUntestedPreview = computed(() => recheckUntestedResults.value.slice(0, 6))
const recheckFailedPreview = computed(() => recheckFailedResults.value.slice(0, 4))
const recheckNoticeVisible = computed(() => (
  Boolean(currentRecheckResult.value)
  && latestRecheckResults.value.length > 0
))
const recheckResultHelp = computed(() => {
  if (recheckUntestedResults.value.length) return '媒体模型未做真实生成探测，点模型名进详情处理'
  if (recheckFailedResults.value.length) return '点模型名查看失败原因或调整渠道配置'
  return '所有已检测模型可用'
})

function focusRecheckResults(status) {
  recheckResultFilter.value = status
  showUnavailable.value = true
  activeTab.value = 'all'
  publishedVendorFilter.value = ''
  search.value = ''
}

function clearRecheckResult() {
  latestRecheckResult.value = null
  recheckResultFilter.value = ''
  recheckResultDismissed.value = true
  persistRecheckResult(null)
}

watch(latestRecheckResults, (results) => {
  if (recheckResultFilter.value && !results.some(item => item.status === recheckResultFilter.value)) {
    recheckResultFilter.value = ''
  }
})

const filteredModels = computed(() => {
  let list = models.value
  if (!showUnavailable.value) list = list.filter(m => m.test_status !== 'failed')
  if (activeTab.value !== 'all') list = list.filter(m => m.category === activeTab.value)
  if (publishedVendorFilter.value) list = list.filter(m => getModelVendor(m) === publishedVendorFilter.value)
  if (recheckResultFilter.value) {
    const ids = new Set(
      latestRecheckResults.value
        .filter(item => item.status === recheckResultFilter.value)
        .map(item => item.model_id),
    )
    list = list.filter(m => ids.has(m.model_id))
  }
  if (search.value) {
    const q = search.value.toLowerCase()
    list = list.filter(m =>
      m.model_id.toLowerCase().includes(q)
      || (m.display_name || '').toLowerCase().includes(q)
      || supportChannelSummary(m).toLowerCase().includes(q)
    )
  }
  const order = { ok: 0, failed: 1, untested: 2 }
  return [...list].sort((a, b) => (order[a.test_status] ?? 2) - (order[b.test_status] ?? 2))
})

const unavailableCount = computed(() => models.value.filter(m => m.test_status === 'failed').length)

// ── Watch selected model ──
watch(selectedModel, async (newVal) => {
  panelTestResults.value = []
  if (newVal) {
    panelProvidersLoading.value = true
    try {
      panelProviders.value = await getModelProviders(newVal.model_id)
      try { allChannels.value = await getChannels() } catch(e) { console.warn("Operation failed:", e) }
    } catch { panelProviders.value = [] }
    finally { panelProvidersLoading.value = false }
  } else { panelProviders.value = [] }
})

watch(
  () => smartEffectiveEndpointType.value,
  endpoint => {
    if (endpoint && smartPublishForm.endpoint_type !== endpoint) {
      smartPublishForm.endpoint_type = endpoint
    }
  },
)

watch(
  () => [
    smartPublishForm.pricing_mode,
    smartPublishForm.markup_ratio,
    smartPublishForm.cost_input,
    smartPublishForm.cost_output,
    smartPublishForm.cost_cache_creation,
    smartPublishForm.cost_cache_read,
    smartPublishForm.cost_per_request,
    smartPublishForm.cost_per_second,
    smartPublishForm.cap_input,
    smartPublishForm.cap_output,
    smartPublishForm.cap_cache_creation,
    smartPublishForm.cap_cache_read,
    smartPublishForm.cap_per_request,
    smartPublishForm.cap_per_second,
  ],
  () => {
    if (!smartPublishInitializing.value) recalcSaleFields(smartPublishForm)
  }
)

watch(
  () => smartPublishForm.channels.map(channel => [
    channel.selected,
    normalizeChannelPricingMode(channel),
    channel.input_price,
    channel.output_price,
    channel.cache_creation_price,
    channel.cache_read_price,
    channel.price_per_request,
    channel.price_per_second,
  ]),
  () => {
    if (!smartPublishInitializing.value) {
      applyChannelCostReference(smartPublishForm, smartPublishForm.channels.filter(channel => channel.selected))
    }
  },
  { deep: true },
)

watch(
  () => [
    form.pricing_mode,
    form.markup_ratio,
    form.cost_input,
    form.cost_output,
    form.cost_cache_creation,
    form.cost_cache_read,
    form.cost_per_request,
    form.cost_per_second,
    form.cap_input,
    form.cap_output,
    form.cap_cache_creation,
    form.cap_cache_read,
    form.cap_per_request,
    form.cap_per_second,
  ],
  () => recalcSaleFields(form)
)

watch(
  () => form.pricing_mode,
  () => applyChannelCostReference(form, editingChannelCostReferences.value),
)

watch(
  () => [
    manualPublishForm.pricing_mode,
    manualPublishForm.markup_ratio,
    manualPublishForm.cost_input,
    manualPublishForm.cost_output,
    manualPublishForm.cost_cache_creation,
    manualPublishForm.cost_cache_read,
    manualPublishForm.cost_per_request,
    manualPublishForm.cost_per_second,
  ],
  () => recalcSaleFields(manualPublishForm)
)

watch(
  () => manualPublishForm.pricing_mode,
  () => applyChannelCostReference(manualPublishForm, manualPublishForm.bindings),
)

// ── Helpers ──
function providerColor(p) {
  return { custom: '#94a3b8' }[p] || '#7c3aed'
}

function pricingModeLabel(mode) {
  return {
    token: '按 Token',
    request: '按次',
    second: '按秒',
    tiered_second: '阶梯秒价',
  }[mode] || mode || '按 Token'
}

function categoryLabel(category) {
  return knownCategoryLabels[category] || category || '--'
}

function providerChannels(row) {
  return Array.isArray(row?.provider_channels) ? row.provider_channels : []
}

function channelCostConfirmed(channel = {}) {
  return channel?.cost_confirmed === true || String(channel?.price_source || '').trim().toLowerCase() === 'manual'
}

function comparablePricingMode(mode) {
  return mode === 'tiered_second' ? 'second' : normalizeChannelPricingMode({ pricing_mode: mode })
}

function channelCostReferenceText(channel) {
  return channelCostLabel(channel)
}

function providerChannelCostSummary(row) {
  const mode = row?.pricing_mode === 'tiered_second' ? 'second' : (row?.pricing_mode || 'token')
  const reference = maxChannelCostReference(providerChannels(row), mode)
  return channelCostLabel(reference)
}

/**
 * 发布模型保存一份最高渠道成本作为风控参考；路由账务仍在运行时读取
 * 实际命中的 ChannelModel 成本。这样售价不会因低成本主渠道而掩盖备用渠道风险。
 */
function applyChannelCostReference(target, channels = []) {
  const mode = target?.pricing_mode === 'tiered_second' ? 'second' : (target?.pricing_mode || 'token')
  const reference = maxChannelCostReference(channels, mode)
  if (mode === 'request') {
    target.cost_per_request = Number(reference.price_per_request || 0)
    recalcSaleFields(target)
    return reference
  }
  if (mode === 'second') {
    target.cost_per_second = Number(reference.price_per_second || 0)
    recalcSaleFields(target)
    return reference
  }
  target.cost_input = Number(reference.input_price || 0)
  target.cost_output = Number(reference.output_price || 0)
  target.cost_cache_creation = Number(reference.cache_creation_price || 0)
  target.cost_cache_read = Number(reference.cache_read_price || 0)
  recalcSaleFields(target)
  return reference
}

function providerChannelAvailable(channel) {
  return channel?.is_active !== false && channel?.channel_is_active !== false && channel?.channel_status !== 'down'
}

function providerChannelStatusClass(channel) {
  if (!providerChannelAvailable(channel)) return 'down'
  return channel?.channel_status === 'degraded' ? 'degraded' : 'active'
}

function endpointTypeLabel(value) { return endpointLabel(value) }

function panelProviderAvailable(provider) {
  return provider?.is_active !== false && provider?.channel_status !== 'down'
}

function panelProviderShareHint(provider) {
  if (!panelProviderAvailable(provider)) {
    return '该渠道当前不可用，不参与分流；它的份额会自动分配给其余渠道，恢复后自动生效'
  }
  return '同层内按权重归一化分配流量'
}

function panelProviderStatusClass(provider) {
  if (!panelProviderAvailable(provider)) return 'down'
  return provider?.channel_status === 'degraded' ? 'degraded' : 'active'
}

function panelProviderStatusLabel(provider) {
  if (provider?.is_active === false) return '绑定停用'
  if (provider?.channel_status === 'down') return '离线'
  if (provider?.channel_status === 'degraded') return '不稳定'
  return '正常'
}

function supportChannelSummary(row) {
  const channels = providerChannels(row)
  if (!channels.length) return '未绑定供应商'
  return channels.map(ch => supportChannelLine(ch)).join('\n')
}

function supportChannelLine(ch = {}) {
  const name = ch.channel_name || '未命名供应商'
  const details = []
  if (ch.channel_provider) details.push(`供应商 ${ch.channel_provider}`)
  if (ch.channel_sku) details.push(`渠道 SKU ${ch.channel_sku}`)
  if (ch.upstream_model) details.push(`上游模型 ${ch.upstream_model}`)
  if (ch.endpoint_type) details.push(`入口 ${ch.endpoint_type}`)
  const status = providerChannelAvailable(ch) ? '可用' : '不可用'
  return details.length ? `${name}（${details.join(' · ')} · ${status}）` : `${name}（${status}）`
}

function publicPriceText(row) {
  return pricingValueText(row, 'sale')
}

function publicPriceLabel(row) {
  return row?.limited_sale_active ? '限时售价' : '平台售价'
}

function channelCostText(row) {
  return providerChannelCostSummary(row)
}

function marketPriceText(row) {
  return pricingValueText(row, 'market')
}

function platformPriceHighlighted(row) {
  const reference = maxChannelCostReference(
    providerChannels(row),
    row?.pricing_mode === 'tiered_second' ? 'second' : (row?.pricing_mode || 'token'),
  )
  const mode = row.pricing_mode || 'token'
  if (mode === 'request') {
    return effectiveSaleValue(row, 'per_request') > Number(reference.price_per_request || 0)
  }
  if (mode === 'second' || mode === 'tiered_second') {
    return effectiveSaleValue(row, 'per_second') > Number(reference.price_per_second || 0)
  }
  return (
    effectiveSaleValue(row, 'input') > Number(reference.input_price || 0)
    || effectiveSaleValue(row, 'output') > Number(reference.output_price || 0)
    || effectiveSaleValue(row, 'cache_creation') > Number(reference.cache_creation_price || 0)
    || effectiveSaleValue(row, 'cache_read') > Number(reference.cache_read_price || 0)
  )
}

function effectiveSaleValue(row, field) {
  return ({
    input: row.effective_sale_input ?? row.charge_input ?? row.sale_input ?? row.input_price ?? 0,
    output: row.effective_sale_output ?? row.charge_output ?? row.sale_output ?? row.output_price ?? 0,
    cache_creation: row.effective_sale_cache_creation ?? row.charge_cache_creation ?? row.sale_cache_creation ?? 0,
    cache_read: row.effective_sale_cache_read ?? row.charge_cache_read ?? row.sale_cache_read ?? 0,
    per_request: row.effective_sale_per_request ?? row.charge_per_request ?? row.sale_per_request ?? row.price_per_request ?? 0,
    per_second: row.effective_sale_per_second ?? row.charge_per_second ?? row.sale_per_second ?? 0,
  })[field] || 0
}

function pricingValueText(row, type) {
  const mode = row.pricing_mode || 'token'
  if (mode === 'request') {
    const value = type === 'market'
      ? (row.cap_per_request || row.price_cap_request || 0)
      : type === 'cost'
        ? (row.cost_per_request || row.price_per_request || 0)
        : effectiveSaleValue(row, 'per_request')
    return `¥${value}/次`
  }
  if (mode === 'second' || mode === 'tiered_second') {
    const value = type === 'market'
      ? (row.cap_per_second || 0)
      : type === 'cost'
        ? (row.cost_per_second || 0)
        : effectiveSaleValue(row, 'per_second')
    return mode === 'tiered_second' && value <= 0 ? '阶梯计价' : `¥${value}/秒`
  }

  const input = type === 'market'
    ? (row.cap_input || row.price_cap_input || 0)
    : type === 'cost'
      ? (row.cost_input || row.input_price || 0)
      : effectiveSaleValue(row, 'input')
  const output = type === 'market'
    ? (row.cap_output || row.price_cap_output || 0)
    : type === 'cost'
      ? (row.cost_output || row.output_price || 0)
      : effectiveSaleValue(row, 'output')
  const cacheCreation = type === 'market'
    ? (row.cap_cache_creation || 0)
    : type === 'cost'
      ? (row.cost_cache_creation || 0)
      : effectiveSaleValue(row, 'cache_creation')
  const cacheRead = type === 'market'
    ? (row.cap_cache_read || 0)
    : type === 'cost'
      ? (row.cost_cache_read || 0)
      : effectiveSaleValue(row, 'cache_read')
  const prices = [`输入 ¥${input}/1M`, `输出 ¥${output}/1M`]
  if (Number(cacheCreation || 0) > 0) prices.push(`缓存创建 ¥${cacheCreation}/1M`)
  if (Number(cacheRead || 0) > 0) prices.push(`缓存命中 ¥${cacheRead}/1M`)
  return prices.join(' · ')
}

function detailPriceValue(row, type, field) {
  if (type === 'market') {
    return ({
      input: row?.cap_input || row?.price_cap_input || 0,
      output: row?.cap_output || row?.price_cap_output || 0,
      cache_creation: row?.cap_cache_creation || 0,
      cache_read: row?.cap_cache_read || 0,
      per_request: row?.cap_per_request || row?.price_cap_request || 0,
      per_second: row?.cap_per_second || 0,
    })[field] || 0
  }
  if (type === 'cost') {
    return ({
      input: row?.cost_input || row?.input_price || 0,
      output: row?.cost_output || row?.output_price || 0,
      cache_creation: row?.cost_cache_creation || 0,
      cache_read: row?.cost_cache_read || 0,
      per_request: row?.cost_per_request || row?.price_per_request || 0,
      per_second: row?.cost_per_second || 0,
    })[field] || 0
  }
  return effectiveSaleValue(row || {}, field)
}

function priceUnitValue(value, unit) {
  return `¥${Number(value || 0)}/${unit}`
}

function detailPriceParts(row, type) {
  const mode = row?.pricing_mode || 'token'
  if (mode === 'request') {
    return [{ label: '按次', value: priceUnitValue(detailPriceValue(row, type, 'per_request'), '次') }]
  }
  if (mode === 'second' || mode === 'tiered_second') {
    const value = detailPriceValue(row, type, 'per_second')
    if (mode === 'tiered_second' && Number(value || 0) <= 0) return [{ label: '阶梯', value: '阶梯计价' }]
    return [{ label: '按秒', value: priceUnitValue(value, '秒') }]
  }
  const parts = [
    { label: '输入', value: priceUnitValue(detailPriceValue(row, type, 'input'), '1M') },
    { label: '输出', value: priceUnitValue(detailPriceValue(row, type, 'output'), '1M') },
  ]
  const cacheCreation = detailPriceValue(row, type, 'cache_creation')
  const cacheRead = detailPriceValue(row, type, 'cache_read')
  if (Number(cacheCreation || 0) > 0) parts.push({ label: '缓存创建', value: priceUnitValue(cacheCreation, '1M') })
  if (Number(cacheRead || 0) > 0) parts.push({ label: '缓存命中', value: priceUnitValue(cacheRead, '1M') })
  return parts
}

function channelCostParts(channel) {
  const mode = normalizeChannelPricingMode(channel)
  if (mode === 'request') {
    return [{ label: '按次', value: `¥${Number(channel?.price_per_request || 0).toFixed(4)}/次` }]
  }
  if (mode === 'second') {
    return [{ label: '按秒', value: `¥${Number(channel?.price_per_second || 0).toFixed(4)}/秒` }]
  }
  const parts = [
    { label: '输入', value: `¥${Number(channel?.input_price || 0).toFixed(4)}/1M` },
    { label: '输出', value: `¥${Number(channel?.output_price || 0).toFixed(4)}/1M` },
  ]
  if (Number(channel?.cache_creation_price || 0) > 0) {
    parts.push({ label: '写入', value: `¥${Number(channel.cache_creation_price).toFixed(4)}/1M` })
  }
  if (Number(channel?.cache_read_price || 0) > 0) {
    parts.push({ label: '命中', value: `¥${Number(channel.cache_read_price).toFixed(4)}/1M` })
  }
  return parts
}

function limitedSaleStatusText(row) {
  return {
    active: '限时价生效中',
    scheduled: '限时价待生效',
    expired: '限时价已结束',
    invalid: '限时价配置不完整',
  }[row?.limited_sale_status] || ''
}

function limitedSalePeriodText(row) {
  if (!row?.limited_sale_enabled) return ''
  return `${formatDateTime(row.limited_sale_starts_at)} 至 ${formatDateTime(row.limited_sale_ends_at)}`
}

function formatDateTime(value) {
  return formatServerDateTime(value) || '--'
}

function suggestedSale(cost, markup) {
  if (!cost) return 0
  return Math.round(Math.max(cost, cost * (markup || 1.3)) * 10000) / 10000
}

function recalcSaleFields(target) {
  const mode = target.pricing_mode || 'token'
  const markup = target.markup_ratio || 1.3

  if (mode === 'request') {
    target.sale_per_request = suggestedSale(target.cost_per_request || 0, markup)
    syncCommissionCapDefault(target)
    return
  }
  if (mode === 'second') {
    target.sale_per_second = suggestedSale(target.cost_per_second || 0, markup)
    syncCommissionCapDefault(target)
    return
  }
  if (mode === 'tiered_second') return

  target.sale_input = suggestedSale(target.cost_input || 0, markup)
  target.sale_output = suggestedSale(target.cost_output || 0, markup)
  syncCommissionCapDefault(target)
}

function validatePricing(payload) {
  const mode = payload.pricing_mode || 'token'
  if (mode === 'request') {
    if ((payload.sale_per_request || 0) < (payload.cost_per_request || 0)) {
      return '用户按次售价不能低于实际渠道结算成本'
    }
    return ''
  }
  if (mode === 'second') {
    if ((payload.sale_per_second || 0) < (payload.cost_per_second || 0)) {
      return '用户按秒售价不能低于实际渠道结算成本'
    }
    return ''
  }
  if (mode === 'tiered_second') return ''
  if ((payload.sale_input || 0) < (payload.cost_input || 0)) return '用户输入售价不能低于实际渠道输入结算成本'
  if ((payload.sale_output || 0) < (payload.cost_output || 0)) return '用户输出售价不能低于实际渠道输出结算成本'
  if ((payload.sale_cache_creation || 0) < (payload.cost_cache_creation || 0)) return '用户缓存创建售价不能低于实际渠道结算成本'
  if ((payload.sale_cache_read || 0) < (payload.cost_cache_read || 0)) return '用户缓存命中售价不能低于实际渠道结算成本'
  return ''
}

function clampRate(value) {
  const rate = Number(value || 0)
  if (!Number.isFinite(rate)) return 0
  return Math.min(1, Math.max(0, rate))
}

function percentRateText(value) {
  return `${(clampRate(value) * 100).toFixed(2)}%`
}

function publishedCommissionRateText(model) {
  if (!model || model.distribution_commission_cap_rate === null || model.distribution_commission_cap_rate === undefined) return '未配置'
  return percentRateText(model.distribution_commission_cap_rate)
}

function rateToPercentNumber(value) {
  return Number((clampRate(value) * 100).toFixed(2))
}

function commissionCapPercentValue(target) {
  return rateToPercentNumber(target?.distribution_commission_cap_rate)
}

function commissionCapPercentMax(target) {
  return rateToPercentNumber(modelCommissionCapMax(target))
}

function setCommissionCapPercentValue(target, value) {
  if (!target) return
  target._commissionCapTouched = true
  target.distribution_commission_cap_rate = clampRate(Number(value || 0) / 100)
}

function unitMarginRate(sale, cost) {
  const saleValue = Number(sale || 0)
  const costValue = Number(cost || 0)
  if (saleValue <= 0) return null
  if (costValue <= 0) return 0
  return clampRate((saleValue - costValue) / saleValue)
}

function modelCommissionCapMax(target) {
  const mode = target.pricing_mode || 'token'
  if (mode === 'request') return unitMarginRate(target.sale_per_request, target.cost_per_request) || 0
  if (mode === 'second' || mode === 'tiered_second') return unitMarginRate(target.sale_per_second, target.cost_per_second) || 0
  const rates = [
    unitMarginRate(target.sale_input, target.cost_input),
    unitMarginRate(target.sale_output, target.cost_output),
    unitMarginRate(target.sale_cache_creation, target.cost_cache_creation),
    unitMarginRate(target.sale_cache_read, target.cost_cache_read),
  ].filter(rate => rate !== null)
  return rates.length ? Math.min(...rates) : 0
}

function isCommissionRiskConfigured(value) {
  return Number(value || 0) > 0
}

function commissionCapPayloadRate(target, enabled = true) {
  if (!enabled || !target._commissionCapTouched) return null
  const current = clampRate(target.distribution_commission_cap_rate)
  return current
}

function syncCommissionCapDefault(target) {
  if (!target || !target._commissionCapTouched) return
  target.distribution_commission_cap_rate = Math.min(clampRate(target.distribution_commission_cap_rate), modelCommissionCapMax(target))
}

function handleCommissionRiskToggle(target, enabled) {
  if (!target) return
  if (!enabled) {
    target._commissionCapTouched = false
    target.distribution_commission_cap_rate = 0
    return
  }
  target._commissionCapTouched = true
  target.distribution_commission_cap_rate = clampRate(target.distribution_commission_cap_rate)
  syncCommissionCapDefault(target)
}

function commissionCapMessage(target) {
  const maxRate = modelCommissionCapMax(target)
  const current = clampRate(target.distribution_commission_cap_rate)
  if (maxRate <= 0) return '请先填写成本和售价，系统会按模型毛利率限制渠道分成比例。'
  if (!target._commissionCapTouched) return '未配置模型分成比例；渠道消费暂不产生分成，手动设置后才会按比例计算。'
  if (current > maxRate + 0.000001) {
    return `分成上限不能高于当前模型毛利率 ${percentRateText(maxRate)}。`
  }
  if (current >= maxRate - 0.000001) {
    return '已用满当前模型毛利，没有平台保底利润；允许保存，但建议预留 2%-3% 安全垫。'
  }
  if (maxRate - current < 0.02) {
    return '平台保底利润率低于 2%，建议确认支付手续费、汇率和上游价格波动。'
  }
  return '赠送抵扣后的计佣收入先按模型分成比例计算；若本次保本上限更低，则按较低比例结算，避免亏本。'
}

function commissionCapMessageType(target) {
  const maxRate = modelCommissionCapMax(target)
  const current = clampRate(target.distribution_commission_cap_rate)
  if (current > maxRate + 0.000001) return 'danger'
  if (maxRate <= 0 || !target._commissionCapTouched || current >= maxRate - 0.000001 || maxRate - current < 0.02) return 'warning'
  return 'normal'
}

function validateCommissionCap(target) {
  if (target.distribution_commission_cap_rate === null || target.distribution_commission_cap_rate === undefined || target.distribution_commission_cap_rate === '') return ''
  const maxRate = modelCommissionCapMax(target)
  const current = clampRate(target.distribution_commission_cap_rate)
  if (current > maxRate + 0.000001) return `渠道分成上限不能高于当前模型毛利率 ${percentRateText(maxRate)}`
  return ''
}

function limitedSalePayload(source) {
  return {
    limited_sale_enabled: !!source.limited_sale_enabled,
    limited_sale_starts_at: source.limited_sale_starts_at || null,
    limited_sale_ends_at: source.limited_sale_ends_at || null,
    limited_sale_input: source.limited_sale_input || 0,
    limited_sale_output: source.limited_sale_output || 0,
    limited_sale_cache_creation: source.limited_sale_cache_creation || 0,
    limited_sale_cache_read: source.limited_sale_cache_read || 0,
    limited_sale_per_request: source.limited_sale_per_request || 0,
    limited_sale_per_second: source.limited_sale_per_second || 0,
  }
}

function parseLocalInputTime(value) {
  if (!value) return null
  const date = new Date(String(value).replace(' ', 'T'))
  return Number.isNaN(date.getTime()) ? null : date
}

function toDatePickerValue(value) {
  if (!value) return ''
  return String(value).replace('T', ' ').slice(0, 19)
}

function validateLimitedSale(payload) {
  if (!payload.limited_sale_enabled) return ''
  const startsAt = parseLocalInputTime(payload.limited_sale_starts_at)
  const endsAt = parseLocalInputTime(payload.limited_sale_ends_at)
  if (!endsAt) return '启用限时售价时必须填写结束时间'
  if (startsAt && endsAt <= startsAt) return '限时售价结束时间必须晚于开始时间'

  const mode = payload.pricing_mode || 'token'
  if (mode === 'request') {
    if ((payload.limited_sale_per_request || 0) < 0) return '限时按次售价不能为负数'
    return ''
  }
  if (mode === 'second' || mode === 'tiered_second') {
    if ((payload.limited_sale_per_second || 0) < 0) return '限时按秒售价不能为负数'
    return ''
  }
  if ((payload.limited_sale_input || 0) < 0) return '限时输入售价不能为负数'
  if ((payload.limited_sale_output || 0) < 0) return '限时输出售价不能为负数'
  return ''
}

function channelPriority(ch) {
  const value = Number(ch?.channel_priority ?? 0)
  return Number.isFinite(value) ? value : 0
}

function channelWeight(ch) {
  const value = Number(ch?.channel_weight ?? 0)
  return Number.isFinite(value) ? value : 0
}

function fallbackPriority(ch) {
  const value = Number(ch?.fallback_priority ?? 0)
  return Number.isFinite(value) ? value : 0
}

function sortDiscoveredChannels(channels = []) {
  return [...channels].sort((a, b) => {
    const byPriority = channelPriority(b) - channelPriority(a)
    if (byPriority) return byPriority
    const byFallback = fallbackPriority(a) - fallbackPriority(b)
    if (byFallback) return byFallback
    const byWeight = channelWeight(b) - channelWeight(a)
    if (byWeight) return byWeight
    return String(a?.channel_name || '').localeCompare(String(b?.channel_name || ''))
  })
}

// ── Data loading ──
async function loadDiscover() {
  discoverLoading.value = true
  try {
    const res = await smartDiscover()
    const models = res.models || []
    // 从持久化检测数据计算每组的测试汇总
    for (const m of models) {
      m.channels = sortDiscoveredChannels(m.channels || [])
      const tested = m.channels.filter(ch => ch.test_status)
      if (tested.length > 0) {
        m._testSummary = {
          ok: tested.filter(ch => ch.test_status === 'ok').length,
          fail: tested.filter(ch => ch.test_status === 'error').length,
          total: m.channels.length,
        }
      }
    }
    discoverModels.value = models
  } catch { discoverModels.value = [] }
  finally { discoverLoading.value = false }
}

async function loadPublished() {
  loading.value = true
  try {
    models.value = await getPublishedModels()
    if (selectedModel.value) {
      const updated = models.value.find(m => m.model_id === selectedModel.value.model_id)
      selectedModel.value = updated || null
    }
  } finally { loading.value = false }
}

async function loadAll() {
  await Promise.all([loadDiscover(), loadPublished()])
}

// ── Smart publish ──
function findPublishedModelForDiscover(m) {
  const publishedAs = String(m?.published_as || m?.suggested_name || '').trim()
  const lowered = publishedAs.toLowerCase()
  return models.value.find(row => {
    const modelId = String(row.model_id || '').trim()
    const displayName = String(row.display_name || '').trim()
    return modelId === publishedAs || modelId.toLowerCase() === lowered
      || displayName === publishedAs || displayName.toLowerCase() === lowered
  }) || null
}

async function showSmartPublish(m, mode = m.is_published ? 'update' : 'create') {
  smartPublishMode.value = mode
  smartPublishTarget.value = m
  smartPublishInitializing.value = true
  if (mode === 'update' && !models.value.length) await loadPublished()
  const published = mode === 'update' ? findPublishedModelForDiscover(m) : null

  // 新发布只显示检测通过供应商；更新发布展示当前聚合项所有供应商，方便补绑定或取消绑定
  const isVideo = m.category === 'video'
  const usableChannels = isVideo
    ? m.channels.filter(ch => ch.test_status !== 'error')
    : m.channels.filter(ch => ch.test_status === 'ok')
  const candidateChannels = mode === 'update' ? (m.channels || []) : usableChannels
  const selectedChannels = candidateChannels.filter(ch => mode === 'update' ? ch.is_bound : true)
  const firstCh = selectedChannels[0] || candidateChannels[0]
  const selectedContractProfile = contractProfileFromChannels(selectedChannels)
  const contractEndpointType = endpointTypeForProtocolProfile(selectedContractProfile)

  // 获取系统默认倍率
  let defaultMarkup = 1.3
  try {
    const settings = await getSettings()
    if (settings.markup_rate?.value) {
      defaultMarkup = parseFloat(settings.markup_rate.value)
    }
  } catch (e) {
    console.warn('获取系统倍率失败，使用默认值 1.3')
  }

  Object.assign(smartPublishForm, {
    model_id: published?.model_id || m.published_as || m.suggested_name,
    description: published?.description || '',
    category: published?.category || m.category,
    is_hot: !!published?.is_hot,
    context_length: published?.context_length || m.context_length || 8000,
    markup: defaultMarkup,
    markup_ratio: published?.markup_ratio || published?.markup_rate || defaultMarkup,
    pricing_mode: published?.pricing_mode || normalizeChannelPricingMode(firstCh),
    endpoint_type: contractEndpointType || published?.endpoint_type || firstCh?.endpoint_type || (m.category === 'image' ? 'images_generations' : 'chat_completions'),
    input_price: published?.sale_input || published?.input_price || 0,
    output_price: published?.sale_output || published?.output_price || 0,
    price_per_request: published?.sale_per_request || published?.price_per_request || 0,
    cost_input: published?.cost_input || 0,
    cost_output: published?.cost_output || 0,
    cost_cache_creation: published?.cost_cache_creation || 0,
    cost_cache_read: published?.cost_cache_read || 0,
    cost_per_request: published?.cost_per_request || 0,
    cost_per_second: published?.cost_per_second || 0,
    sale_input: published?.sale_input || published?.input_price || 0,
    sale_output: published?.sale_output || published?.output_price || 0,
    sale_cache_creation: published?.sale_cache_creation || 0,
    sale_cache_read: published?.sale_cache_read || 0,
    sale_per_request: published?.sale_per_request || published?.price_per_request || 0,
    sale_per_second: published?.sale_per_second || 0,
    distribution_commission_cap_rate: published?.distribution_commission_cap_rate ?? 0,
    _commissionCapTouched: published?.distribution_commission_cap_rate !== null && published?.distribution_commission_cap_rate !== undefined,
    limited_sale_enabled: !!published?.limited_sale_enabled,
    limited_sale_starts_at: toDatePickerValue(published?.limited_sale_starts_at),
    limited_sale_ends_at: toDatePickerValue(published?.limited_sale_ends_at),
    limited_sale_input: published?.limited_sale_input || 0,
    limited_sale_output: published?.limited_sale_output || 0,
    limited_sale_cache_creation: published?.limited_sale_cache_creation || 0,
    limited_sale_cache_read: published?.limited_sale_cache_read || 0,
    limited_sale_per_request: published?.limited_sale_per_request || 0,
    limited_sale_per_second: published?.limited_sale_per_second || 0,
    channels: candidateChannels.map(ch => ({
      ...ch,
      pricing_mode: normalizeChannelPricingMode(ch),
      selected: mode === 'update' ? !!ch.is_bound : true,
      split_percent: null,
    })),
    price_cap_input: published?.price_cap_input || 0,
    price_cap_output: published?.price_cap_output || 0,
    price_cap_request: published?.price_cap_request || 0,
    cap_input: published?.cap_input || published?.price_cap_input || 0,
    cap_output: published?.cap_output || published?.price_cap_output || 0,
    cap_cache_creation: published?.cap_cache_creation || 0,
    cap_cache_read: published?.cap_cache_read || 0,
    cap_per_request: published?.cap_per_request || published?.price_cap_request || 0,
    cap_per_second: published?.cap_per_second || 0,
    pricing_rules_text: published?.pricing_rules
      ? JSON.stringify(published.pricing_rules, null, 2)
      : firstCh?.pricing_rules ? JSON.stringify(firstCh.pricing_rules, null, 2) : '',
  })
  smartContractDetailsOpen.value = false
  smartSplitMode.value = 'failover'
  smartCommissionRiskEnabled.value = isCommissionRiskConfigured(published?.distribution_commission_cap_rate)
  applyChannelCostReference(
    smartPublishForm,
    smartPublishForm.channels.filter(channel => channel.selected),
  )
  smartPublishVisible.value = true
  await nextTick()
  smartPublishInitializing.value = false
}

// 检测状态：优先用本次检测结果（_testStatus），回退到持久化结果（test_status）
function chTestStatus(ch) {
  return ch._testStatus || ch.test_status || ''
}
function chTestLatency(ch) {
  return ch._testLatency || ch.test_latency_ms || 0
}
function chTestTitle(ch) {
  if (!chTestStatus(ch)) return '点击检测'
  const src = ch._testStatus ? '本次检测' : '历史检测'
  const time = ch.tested_at ? formatServerDateTime(ch.tested_at) : ''
  if (chTestStatus(ch) === 'ok') return `${src}: ${chTestLatency(ch)}ms ${time}`
  return `${src}: ${channelFailureReason(ch)} ${time}`.trim()
}
function stripDiagnosticIds(message) {
  return String(message || '')
    .replace(/\s*[（(]\s*(?:request\s*id|request_id|traceid|trace\s*id|请求\s*ID|请求ID)\s*[：:：=][^）)]*[）)]/gi, '')
    .replace(/\s*(?:request\s*id|request_id|traceid|trace\s*id|请求\s*ID|请求ID)\s*[：:：=]\s*\S+/gi, '')
    .replace(/\s{2,}/g, ' ')
    .trim()
}
function channelFailureReason(ch) {
  return stripDiagnosticIds(ch?._testError || ch?.test_error) || '检测失败，请检查渠道密钥、上游模型名或稍后重试'
}

function smartChannelSelectable(ch) {
  if (smartPublishMode.value === 'update' && ch?.is_bound) return true
  if (smartPublishForm.category === 'video') return chTestStatus(ch) !== 'error'
  return chTestStatus(ch) === 'ok'
}

function smartChannelHasPrice(ch) {
  // 人工确认的免费/零成本渠道也属于已完成核对，不能被误显示为“待确认”。
  return channelCostConfirmed(ch)
    || (Number(ch?.price_per_request || 0) > 0)
    || (Number(ch?.price_per_second || 0) > 0)
    || (Number(ch?.input_price || 0) > 0)
    || (Number(ch?.output_price || 0) > 0)
    || (Number(ch?.cache_creation_price || 0) > 0)
    || (Number(ch?.cache_read_price || 0) > 0)
}

function smartChannelPriceText(ch) {
  return smartChannelHasPrice(ch) ? `实际渠道成本 ${channelCostReferenceText(ch)}` : '实际渠道成本待确认'
}

async function handleTestAllInCard(m) {
  if (!(await confirmRealMediaProbe(m.channels || [], m.category))) return
  m._testingAll = true
  m._testSummary = null
  const summary = { ok: 0, fail: 0, total: m.channels.length }
  try {
    await Promise.allSettled(m.channels.map(async ch => {
      await handleSmartTest(ch, { skipConfirm: true, category: m.category })
      if (ch._testStatus === 'ok') summary.ok++
      else summary.fail++
    }))
    m._testSummary = summary
    ElMessage.info(`${m.suggested_name}: ${summary.ok} 可用 / ${summary.total} 总计`)
  } finally { m._testingAll = false }
}

async function handleSmartTest(ch, options = {}) {
  if (!options.skipConfirm && !(await confirmRealMediaProbe([ch], options.category || ch.category))) return
  ch._testing = true
  ch._testStatus = ''
  try {
    const res = await smartTest({
      channel_id: ch.channel_id,
      channel_model_id: ch.channel_model_id || undefined,
      upstream_model: ch.upstream_model || ch.model_name,
    })
    ch._testStatus = res.status
    ch._testLatency = res.latency_ms
    ch._testError = res.error || ''
    // 同步更新持久化字段（下次 load 时后端会返回新值）
    ch.test_status = res.status
    ch.test_latency_ms = res.latency_ms
    ch.test_error = res.error || null
    if (res.status === 'ok') {
      ElMessage.success(`${ch.channel_name} / ${ch.model_name}: ${res.latency_ms}ms`)
    } else {
      ElMessage.warning(`${ch.channel_name} / ${ch.model_name}: ${channelFailureReason(ch)}`)
    }
  } catch (e) {
    ch._testStatus = 'error'
    ch._testError = e.message
    ElMessage.error(`检测异常: ${e.message}`)
  } finally { ch._testing = false }
}

function smartProviderKey(item) {
  return `${item.channel_id}:${item.channel_model_id || item.upstream_model || item.model_name || ''}`
}

function handleSmartChannelShareChange(channel, rawValue) {
  const rows = smartSelectedChannels.value.map(row => ({
    id: smartProviderKey(row),
    weight: Number(row.split_percent) || 1,
  }))
  const percentages = rebalancePercentages(rows, smartProviderKey(channel), rawValue)
  smartSelectedChannels.value.forEach(row => {
    row.split_percent = percentages[smartProviderKey(row)] || 1
  })
}

function handleManualShareChange(binding, rawValue) {
  const rows = manualPublishForm.bindings.map(row => ({
    id: manualBindingKey(row),
    weight: Number(row.split_percent) || 1,
  }))
  const percentages = rebalancePercentages(rows, manualBindingKey(binding), rawValue)
  manualPublishForm.bindings.forEach(row => {
    row.split_percent = percentages[manualBindingKey(row)] || 1
  })
}

async function reconcileSmartPublishProviders(modelId, selectedChannels) {
  const currentProviders = await getModelProviders(modelId)
  const currentByKey = new Map(currentProviders.map(provider => [smartProviderKey(provider), provider]))
  const discoveredKeys = new Set(smartPublishForm.channels.map(smartProviderKey))
  const selectedKeys = new Set(selectedChannels.map(smartProviderKey))
  const effectiveEndpointType = smartEffectiveEndpointType.value || smartPublishForm.endpoint_type
  const splitShares = smartSplitMode.value === 'split' ? smartSplitShares.value : null
  let added = 0
  let removed = 0

  for (const provider of currentProviders) {
    const key = smartProviderKey(provider)
    if (discoveredKeys.has(key) && !selectedKeys.has(key)) {
      await removeModelProvider(modelId, provider.id)
      removed += 1
    }
  }

  for (const [index, channel] of selectedChannels.entries()) {
    const key = smartProviderKey(channel)
    if (!currentByKey.has(key)) {
      await addModelProvider(modelId, {
        channel_id: channel.channel_id,
        channel_model_id: channel.channel_model_id,
        upstream_model: channel.upstream_model || channel.model_name,
        priority: index,
        endpoint_type: channel.endpoint_type || effectiveEndpointType,
        protocol_profile: channel.protocol_profile,
        ...(splitShares ? { weight: splitShares[key] || 1 } : {}),
      })
      added += 1
    }
  }

  // 只有显式开启分流时才重排路由，避免普通更新悄悄改掉已有的主备/分流配置。
  if (splitShares) {
    const refreshed = await getModelProviders(modelId)
    const providerByKey = new Map(refreshed.map(provider => [smartProviderKey(provider), provider]))
    const routingItems = selectedChannels
      .map(channel => {
        const provider = providerByKey.get(smartProviderKey(channel))
        if (!provider) return null
        return {
          provider_id: provider.id,
          priority: 0,
          weight: splitShares[smartProviderKey(channel)] || 1,
        }
      })
      .filter(Boolean)
    if (routingItems.length) await updateProviderOrder(modelId, routingItems)
  }

  return { added, removed }
}

async function handleSmartPublish() {
  if (!smartPublishForm.model_id) return ElMessage.warning('请填写对外模型名')
  const selectedChannels = smartPublishForm.channels.filter(c => c.selected)
  if (!selectedChannels.length) return ElMessage.warning('至少选择一个供应商')
  if (smartContractConflict.value) {
    return ElMessage.warning(smartContractConflictText.value || '已选渠道的模型调用规范或固定规格不一致，不能发布为同一个对外模型')
  }
  const splitShares = smartSplitMode.value === 'split' ? smartSplitShares.value : null
  applyChannelCostReference(smartPublishForm, selectedChannels)
  const pricingRules = smartPublishForm.pricing_rules_text?.trim()
  const effectiveEndpointType = smartEffectiveEndpointType.value || smartPublishForm.endpoint_type
  const payload = {
    model_id: smartPublishForm.model_id,
    description: smartPublishForm.description?.trim() || '',
    category: smartPublishForm.category,
    is_hot: !!smartPublishForm.is_hot,
    context_length: smartPublishForm.context_length,
    pricing_mode: smartPublishForm.pricing_mode,
    endpoint_type: effectiveEndpointType,
    markup_ratio: smartPublishForm.markup_ratio,
    price_source_cost: 'manual',
    input_price: smartPublishForm.sale_input,
    output_price: smartPublishForm.sale_output,
    price_per_request: smartPublishForm.sale_per_request,
    cost_input: smartPublishForm.cost_input,
    cost_output: smartPublishForm.cost_output,
    cost_cache_creation: smartPublishForm.cost_cache_creation,
    cost_cache_read: smartPublishForm.cost_cache_read,
    cost_per_request: smartPublishForm.cost_per_request,
    cost_per_second: smartPublishForm.cost_per_second,
    cap_input: smartPublishForm.cap_input,
    cap_output: smartPublishForm.cap_output,
    cap_cache_creation: smartPublishForm.cap_cache_creation,
    cap_cache_read: smartPublishForm.cap_cache_read,
    cap_per_request: smartPublishForm.cap_per_request,
    cap_per_second: smartPublishForm.cap_per_second,
    sale_input: smartPublishForm.sale_input,
    sale_output: smartPublishForm.sale_output,
    sale_cache_creation: smartPublishForm.sale_cache_creation,
    sale_cache_read: smartPublishForm.sale_cache_read,
    sale_per_request: smartPublishForm.sale_per_request,
    sale_per_second: smartPublishForm.sale_per_second,
    distribution_commission_cap_rate: commissionCapPayloadRate(smartPublishForm, smartCommissionRiskEnabled.value),
    ...limitedSalePayload(smartPublishForm),
    price_cap_input: smartPublishForm.cap_input,
    price_cap_output: smartPublishForm.cap_output,
    price_cap_request: smartPublishForm.cap_per_request,
    channels: selectedChannels.map((ch, i) => ({
      channel_id: ch.channel_id,
      channel_model_id: ch.channel_model_id,
      upstream_model: ch.upstream_model || ch.model_name,
      priority: splitShares ? 0 : i,
      endpoint_type: ch.endpoint_type || effectiveEndpointType,
      ...(splitShares ? { weight: splitShares[smartProviderKey(ch)] || 1 } : {}),
    })),
  }
  if (smartPublicContractProfile.value) {
    payload.contract_profile = smartPublicContractProfile.value
    payload.contract_fixed_parameters = smartContractSource.value?.fixed_parameters || {}
    payload.contract_allowed_parameters = smartContractSource.value?.allowed_parameters || {}
  }
  if ((smartPublishForm.cap_input || smartPublishForm.cap_output || smartPublishForm.cap_cache_creation || smartPublishForm.cap_cache_read || smartPublishForm.cap_per_request || smartPublishForm.cap_per_second) > 0) {
    payload.price_source_cap = 'manual'
  }
  if (pricingRules) {
    try { payload.pricing_rules = JSON.parse(pricingRules) } catch { return ElMessage.warning('阶梯规则 JSON 格式不正确') }
  }
  const pricingError = validatePricing(payload)
  if (pricingError) return ElMessage.warning(pricingError)
  const commissionCapError = validateCommissionCap(payload)
  if (commissionCapError) return ElMessage.warning(commissionCapError)
  const limitedSaleError = validateLimitedSale(payload)
  if (limitedSaleError) return ElMessage.warning(limitedSaleError)

  publishing.value = true
  try {
    if (smartPublishMode.value === 'update') {
      const { model_id, channels, ...updatePayload } = payload
      await updatePublishedModel(model_id, updatePayload)
      const providerChanges = await reconcileSmartPublishProviders(model_id, selectedChannels)
      ElMessage.success(`已更新 ${model_id}，新增 ${providerChanges.added} 个绑定，移除 ${providerChanges.removed} 个绑定`)
    } else {
      const res = await smartPublish(payload)
      ElMessage.success(`已发布 ${smartPublishForm.model_id}，绑定 ${res.bound_channels} 个供应商`)
    }
    smartPublishVisible.value = false
    await loadAll()
  } finally { publishing.value = false }
}

// ── Recheck ──
async function handleRecheck() {
  rechecking.value = true
  try {
    const res = await recheckAllModels({ safeMedia: true })
    const skipped = Number(res.skipped || 0)
    recheckResultFilter.value = ''
    setLatestRecheckResult({
      ...res,
      source: 'batch',
      checked_at: new Date().toISOString(),
    })
    const message = `安全检测完成: ${res.ok} 个可用${skipped ? `, ${skipped} 个未验证` : ''}${res.failed ? `, ${res.failed} 个不可用` : ''}`
    if (res.failed) ElMessage.warning(message)
    else ElMessage.success(message)
  } catch {
    recheckResultFilter.value = ''
    ElMessage.error('检测失败')
  }
  finally {
    await loadPublished()
    rechecking.value = false
  }
}

async function handleExportPublished() {
  exporting.value = true
  try {
    await exportPublishedModels()
  } finally {
    exporting.value = false
  }
}

// ── Published model actions ──
async function handleToggle(row) { await togglePublishedModel(row.model_id) }

async function handleDelete(row) {
  await ElMessageBox.confirm(`确定删除模型「${row.model_id}」？将同时移除所有供应商绑定。`, '删除模型', { type: 'warning' })
  await deletePublishedModel(row.model_id)
  ElMessage.success('已删除')
  if (selectedModel.value?.model_id === row.model_id) selectedModel.value = null
  await loadAll()
}

async function showEdit(row) {
  // 渠道模型成本可在另一个页面刚刚被修改。打开发布模型编辑框前主动刷新，
  // 让“人工已确认/待确认”始终以最新渠道记录为准，而不是页面旧快照。
  let latestRow = row
  try {
    await loadPublished()
    latestRow = models.value.find(item => item.model_id === row.model_id) || row
  } catch (error) {
    console.warn('刷新发布模型渠道成本失败，暂时显示当前页面数据', error)
    ElMessage.warning('未能刷新最新渠道成本，暂时显示当前页面数据')
  }

  editingChannelReferences.value = providerChannels(latestRow)
  Object.assign(form, {
    model_id: latestRow.model_id, display_name: latestRow.display_name || '',
    description: latestRow.description || '', category: latestRow.category,
    example_prompt: latestRow.example_prompt || '',
    example_assets_text: latestRow.example_assets?.length ? JSON.stringify(latestRow.example_assets, null, 2) : '',
    input_price: latestRow.sale_input || latestRow.input_price || 0,
    output_price: latestRow.sale_output || latestRow.output_price || 0,
    price_per_request: latestRow.sale_per_request || latestRow.price_per_request || 0,
    price_cap_input: latestRow.cap_input || latestRow.price_cap_input || 0,
    price_cap_output: latestRow.cap_output || latestRow.price_cap_output || 0,
    price_cap_request: latestRow.cap_per_request || latestRow.price_cap_request || 0,
    cost_input: latestRow.cost_input || latestRow.input_price || 0,
    cost_output: latestRow.cost_output || latestRow.output_price || 0,
    cost_cache_creation: latestRow.cost_cache_creation || 0,
    cost_cache_read: latestRow.cost_cache_read || 0,
    cost_per_request: latestRow.cost_per_request || latestRow.price_per_request || 0,
    cost_per_second: latestRow.cost_per_second || 0,
    cap_input: latestRow.cap_input || latestRow.price_cap_input || 0,
    cap_output: latestRow.cap_output || latestRow.price_cap_output || 0,
    cap_cache_creation: latestRow.cap_cache_creation || 0,
    cap_cache_read: latestRow.cap_cache_read || 0,
    cap_per_request: latestRow.cap_per_request || latestRow.price_per_request || 0,
    cap_per_second: latestRow.cap_per_second || 0,
    sale_input: latestRow.sale_input || latestRow.input_price || 0,
    sale_output: latestRow.sale_output || latestRow.output_price || 0,
    sale_cache_creation: latestRow.sale_cache_creation || 0,
    sale_cache_read: latestRow.sale_cache_read || 0,
    sale_per_request: latestRow.sale_per_request || latestRow.price_per_request || 0,
    sale_per_second: latestRow.sale_per_second || 0,
    distribution_commission_cap_rate: latestRow.distribution_commission_cap_rate ?? 0,
    _commissionCapTouched: latestRow.distribution_commission_cap_rate !== null && latestRow.distribution_commission_cap_rate !== undefined,
    is_hot: !!latestRow.is_hot,
    limited_sale_enabled: !!latestRow.limited_sale_enabled,
    limited_sale_starts_at: toDatePickerValue(latestRow.limited_sale_starts_at),
    limited_sale_ends_at: toDatePickerValue(latestRow.limited_sale_ends_at),
    limited_sale_input: latestRow.limited_sale_input || 0,
    limited_sale_output: latestRow.limited_sale_output || 0,
    limited_sale_cache_creation: latestRow.limited_sale_cache_creation || 0,
    limited_sale_cache_read: latestRow.limited_sale_cache_read || 0,
    limited_sale_per_request: latestRow.limited_sale_per_request || 0,
    limited_sale_per_second: latestRow.limited_sale_per_second || 0,
    context_length: latestRow.context_length,
    pricing_mode: latestRow.pricing_mode || (latestRow.price_per_request > 0 ? 'request' : 'token'),
    endpoint_type: latestRow.endpoint_type || 'chat_completions',
    contract_profile: latestRow.contract_profile || '',
    contract_fixed_parameters: latestRow.contract_fixed_parameters || null,
    contract_allowed_parameters: latestRow.contract_allowed_parameters || null,
    pricing_rules_text: latestRow.pricing_rules ? JSON.stringify(latestRow.pricing_rules, null, 2) : '',
    markup_ratio: latestRow.markup_ratio || latestRow.markup_rate || 1.3,
    price_source_cost: latestRow.price_source_cost || '',
    price_source_cap: latestRow.price_source_cap || '',
  })
  editingContractDetailsOpen.value = false
  editingCommissionRiskEnabled.value = isCommissionRiskConfigured(latestRow.distribution_commission_cap_rate)
  applyChannelCostReference(form, editingChannelCostReferences.value)
  dialogVisible.value = true
}

async function handleSave() {
  saving.value = true
  try {
    if (editingContractConflict.value) {
      return ElMessage.warning(editingContractConflictText.value || '已绑定渠道的模型调用规范或固定规格不一致，不能保存')
    }
    applyChannelCostReference(form, editingChannelCostReferences.value)
    const {
      model_id,
      pricing_rules_text,
      example_assets_text,
      contract_profile: _contractProfile,
      contract_fixed_parameters: _contractFixedParameters,
      contract_allowed_parameters: _contractAllowedParameters,
      ...rest
    } = form
    const payload = {
      ...rest,
      endpoint_type: form.endpoint_type,
      input_price: form.sale_input,
      output_price: form.sale_output,
      price_per_request: form.sale_per_request,
      price_cap_input: form.cap_input,
      price_cap_output: form.cap_output,
      price_cap_request: form.cap_per_request,
      distribution_commission_cap_rate: commissionCapPayloadRate(form, editingCommissionRiskEnabled.value),
      ...limitedSalePayload(form),
    }
    if (editingResolvedContractProfile.value) {
      const contractSource = editingContractSource.value
      payload.contract_profile = editingResolvedContractProfile.value
      payload.contract_fixed_parameters = contractSource?.fixed_parameters || form.contract_fixed_parameters || {}
      payload.contract_allowed_parameters = contractSource?.allowed_parameters || form.contract_allowed_parameters || {}
    }
    payload.example_prompt = form.example_prompt?.trim() || ''
    if (['image', 'video'].includes(form.category)) {
      if (example_assets_text?.trim()) {
        try {
          const assets = JSON.parse(example_assets_text)
          if (!Array.isArray(assets)) return ElMessage.warning('示例素材必须是 JSON 数组')
          payload.example_assets = assets
        } catch {
          return ElMessage.warning('示例素材 JSON 格式不正确')
        }
      } else {
        payload.example_assets = []
      }
    } else {
      payload.example_assets = []
      payload.example_prompt = ''
    }
    const hasCap = (form.cap_input || form.cap_output || form.cap_per_request || form.cap_per_second) > 0
    payload.price_source_cap = form.price_source_cap || (hasCap ? 'manual' : '')
    payload.price_source_cost = form.price_source_cost || ''
    if (pricing_rules_text?.trim()) {
      try { payload.pricing_rules = JSON.parse(pricing_rules_text) } catch { return ElMessage.warning('阶梯规则 JSON 格式不正确') }
    }
    const pricingError = validatePricing(payload)
    if (pricingError) return ElMessage.warning(pricingError)
    const commissionCapError = validateCommissionCap(payload)
    if (commissionCapError) return ElMessage.warning(commissionCapError)
    const limitedSaleError = validateLimitedSale(payload)
    if (limitedSaleError) return ElMessage.warning(limitedSaleError)
    await updatePublishedModel(model_id, payload)
    ElMessage.success('保存成功')
    dialogVisible.value = false
    await loadPublished()
  } finally { saving.value = false }
}

// ── Panel provider actions ──
function handlePanelAddProvider() {
  Object.assign(providerForm, { channel_id: '', upstream_model: '', priority: 0, endpoint_type: selectedModel.value?.endpoint_type || 'chat_completions' })
  providerChannelModels.value = []
  providerModelSearch.value = ''
  addProviderVisible.value = true
  // ensure channels loaded
  if (!allChannels.value.length) getChannels().then(r => allChannels.value = r).catch(() => {})
}

function onProviderChannelChange(channelId) {
  providerModelSearch.value = ''
  const ch = allChannels.value.find(c => c.id === channelId)
  if (!ch || !ch.models) { providerChannelModels.value = []; return }
  // mark models already bound to this published model
  const boundSkus = new Set(panelProviders.value.map(p => p.channel_id + ':' + (p.channel_model_id || `legacy:${p.upstream_model}`)))
  providerChannelModels.value = ch.models.map(m => ({
    ...m,
    _selected: false,
    _alreadyBound: boundSkus.has(channelId + ':' + (m.id || `legacy:${m.upstream_model}`)),
  }))
}

function selectFilteredProviderModels() {
  filteredProviderChannelModels.value.forEach(m => {
    if (!m._alreadyBound) m._selected = true
  })
}

function clearProviderModelSelection() {
  providerChannelModels.value.forEach(m => { m._selected = false })
}

async function handleAddProviderBatch() {
  const selected = providerChannelModels.value.filter(m => m._selected && !m._alreadyBound)
  if (!selected.length) return ElMessage.warning('请勾选要绑定的模型')
  addingProvider.value = true
  const splitWeight = Math.max(1, Math.round(100 / (panelProviders.value.length + 1)))
  let ok = 0
  try {
    for (const m of selected) {
      try {
        await addModelProvider(selectedModel.value.model_id, {
          channel_id: providerForm.channel_id,
          channel_model_id: m.id,
          upstream_model: m.upstream_model,
          priority: panelSplitMode.value ? 0 : panelProviders.value.length + ok,
          ...(panelSplitMode.value ? { weight: splitWeight } : {}),
          endpoint_type: m.endpoint_type || providerForm.endpoint_type,
          protocol_profile: m.protocol_profile,
        })
        ok++
      } catch(e) { console.warn("Operation failed:", e) }
    }
    ElMessage.success(`绑定成功: ${ok} 个模型`)
    addProviderVisible.value = false
    panelTestResults.value = []
    panelProviders.value = await getModelProviders(selectedModel.value.model_id)
    await loadAll()
  } finally { addingProvider.value = false }
}

// legacy single-model add (keep for backward compat)
async function handleAddProvider() {
  if (!providerForm.channel_id) return ElMessage.warning('请选择供应商')
  addingProvider.value = true
  try {
    const payload = { ...providerForm }
    if (panelSplitMode.value) {
      payload.priority = 0
      payload.weight = Math.max(1, Math.round(100 / (panelProviders.value.length + 1)))
    }
    await addModelProvider(selectedModel.value.model_id, payload)
    ElMessage.success('绑定成功')
    addProviderVisible.value = false
    panelTestResults.value = []
    panelProviders.value = await getModelProviders(selectedModel.value.model_id)
    await loadAll()
  } finally { addingProvider.value = false }
}

async function handlePanelRemoveProvider(row) {
  await ElMessageBox.confirm(`确定移除供应商「${row.channel_name}」？`, '移除绑定', { type: 'warning' })
  await removeModelProvider(selectedModel.value.model_id, row.id)
  ElMessage.success('已移除')
  panelTestResults.value = []
  panelProviders.value = await getModelProviders(selectedModel.value.model_id)
  await loadAll()
}

function canMovePanelProvider(provider, direction) {
  if (panelOrdering.value) return false
  const index = panelProviders.value.findIndex(item => item.id === provider.id)
  return index >= 0 && index + direction >= 0 && index + direction < panelProviders.value.length
}

async function handleMovePanelProvider(provider, direction) {
  if (!selectedModel.value || !canMovePanelProvider(provider, direction)) return

  const previousProviders = panelProviders.value
  const reorderedProviders = moveProviderBinding(previousProviders, provider.id, direction)
  if (reorderedProviders === previousProviders) return

  panelProviders.value = reorderedProviders
  panelOrdering.value = true
  try {
    await updateProviderOrder(selectedModel.value.model_id, reorderedProviders.map(item => ({
      provider_id: item.id,
      priority: item.priority,
    })))
    panelProviders.value = await getModelProviders(selectedModel.value.model_id)
    await loadAll()
    ElMessage.success('已更新模型绑定路由顺序')
  } catch (error) {
    panelProviders.value = previousProviders
    ElMessage.error(error?.response?.data?.detail || '路由顺序保存失败，请重试')
  } finally {
    panelOrdering.value = false
  }
}

async function handleTogglePanelSplit(enabled) {
  const model = selectedModel.value
  if (!model || panelSplitSaving.value) return
  if (enabled) {
    try {
      await ElMessageBox.confirm(
        '开启后，所有已绑定渠道会放在同一路由层按比例分流，不再按主备顺序降级。某个渠道不可用时，它的份额会自动分配给其余渠道。',
        '开启渠道分流',
        { type: 'info', confirmButtonText: '开启分流', cancelButtonText: '取消' },
      )
    } catch {
      return
    }
  }
  panelSplitSaving.value = true
  try {
    await updateProviderOrder(model.model_id, panelProviders.value.map((provider, index) => ({
      provider_id: provider.id,
      priority: enabled ? 0 : index,
    })))
    panelProviders.value = await getModelProviders(model.model_id)
    await loadAll()
    ElMessage.success(enabled ? '已开启按比例分流' : '已切换为主备降级')
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '分流设置保存失败，请重试')
  } finally {
    panelSplitSaving.value = false
  }
}

async function handlePanelShareChange(provider, rawValue) {
  const model = selectedModel.value
  if (!model || !panelSplitMode.value || panelSplitSaving.value) return
  const percentages = rebalancePercentages(panelProviders.value, provider.id, rawValue)
  panelSplitSaving.value = true
  try {
    await updateProviderOrder(model.model_id, panelProviders.value.map(item => ({
      provider_id: item.id,
      priority: 0,
      weight: percentages[item.id],
    })))
    panelProviders.value = await getModelProviders(model.model_id)
    ElMessage.success('已更新渠道分流比例')
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '分流比例保存失败，请重试')
    panelProviders.value = await getModelProviders(model.model_id)
  } finally {
    panelSplitSaving.value = false
  }
}

async function handlePanelTestAll() {
  const modelId = selectedModel.value?.model_id
  if (!modelId) return
  if (!(await confirmRealMediaProbe(panelProviders.value, selectedModel.value?.category))) return
  panelTesting.value = true
  try {
    const res = await testModelProviders(modelId)
    const results = res.results || []
    panelTestResults.value = results
    const ok = results.filter(r => r.status === 'ok').length
    await loadPublished()
    panelProviders.value = await getModelProviders(modelId)
    selectedModel.value = models.value.find(m => m.model_id === modelId) || selectedModel.value
    await nextTick()
    panelTestResults.value = results
    if (ok === results.length) ElMessage.success(`全部 ${ok} 个供应商可用`)
    else ElMessage.warning(`${ok}/${results.length} 个供应商可用`)
  } finally { panelTesting.value = false }
}

// ── Manual Publish ──
function showManualPublish() {
  Object.assign(manualPublishForm, {
    model_id: '', description: '', category: 'chat', context_length: 8000,
    is_hot: false,
    input_price: 0, output_price: 0, price_per_request: 0, channel_id: '', bindings: [],
    cost_input: 0, cost_output: 0, cost_cache_creation: 0, cost_cache_read: 0, cost_per_request: 0, cost_per_second: 0,
    sale_input: 0, sale_output: 0, sale_cache_creation: 0, sale_cache_read: 0, sale_per_request: 0, sale_per_second: 0,
    distribution_commission_cap_rate: 0,
    _commissionCapTouched: false,
    limited_sale_enabled: false, limited_sale_starts_at: '', limited_sale_ends_at: '',
    limited_sale_input: 0, limited_sale_output: 0, limited_sale_cache_creation: 0, limited_sale_cache_read: 0,
    limited_sale_per_request: 0, limited_sale_per_second: 0,
    markup_ratio: 1.3, pricing_mode: 'token', endpoint_type: 'chat_completions',
  })
  manualCommissionRiskEnabled.value = false
  manualSplitMode.value = 'failover'
  manualChannelModels.value = []
  manualPublishVisible.value = true
  if (!allChannels.value.length) getChannels().then(r => allChannels.value = r).catch(() => {})
}

function onManualChannelChange(channelId) {
  const ch = allChannels.value.find(c => c.id === channelId)
  if (!ch || !ch.models) { manualChannelModels.value = []; return }
  manualChannelModels.value = ch.models.map(m => ({
    ...m,
    _selected: false,
    _channelId: channelId,
    _channelName: ch.name,
    _provider: ch.provider,
  }))
}

function addManualSelectedToList() {
  const selected = manualChannelModels.value.filter(m => m._selected)
  if (!selected.length) return ElMessage.warning('请勾选模型')
  for (const m of selected) {
    // avoid duplicate
    const exists = manualPublishForm.bindings.some(
      b => b.channel_id === m._channelId && b.channel_model_id === m.id
    )
    if (exists) continue
    manualPublishForm.bindings.push({
      channel_id: m._channelId,
      channel_name: m._channelName,
      provider: m._provider,
      channel_model_id: m.id,
      channel_sku: m.model_name || m.upstream_model,
      upstream_model: m.upstream_model,
      endpoint_type: m.endpoint_type || 'chat_completions',
      pricing_mode: normalizeChannelPricingMode(m),
      input_price: m.input_price,
      output_price: m.output_price,
      cache_creation_price: m.cache_creation_price || 0,
      cache_read_price: m.cache_read_price || 0,
      price_per_request: m.price_per_request || 0,
      price_per_second: m.price_per_second || 0,
      split_percent: null,
    })
    // auto-fill price from first binding
    if (manualPublishForm.bindings.length === 1) {
      manualPublishForm.endpoint_type = m.endpoint_type || manualPublishForm.endpoint_type
      const channelPricingMode = normalizeChannelPricingMode(m)
      if (channelPricingMode === 'request') {
        manualPublishForm.pricing_mode = 'request'
        manualPublishForm.cost_per_request = m.price_per_request
        manualPublishForm.sale_per_request = suggestedSale(m.price_per_request, manualPublishForm.markup_ratio)
      } else if (channelPricingMode === 'second') {
        manualPublishForm.pricing_mode = 'second'
        manualPublishForm.cost_per_second = m.price_per_second
        manualPublishForm.sale_per_second = suggestedSale(m.price_per_second, manualPublishForm.markup_ratio)
      } else {
        manualPublishForm.pricing_mode = 'token'
        manualPublishForm.cost_input = m.input_price
        manualPublishForm.cost_output = m.output_price
        manualPublishForm.cost_cache_creation = m.cache_creation_price || 0
        manualPublishForm.cost_cache_read = m.cache_read_price || 0
        manualPublishForm.sale_input = suggestedSale(m.input_price, manualPublishForm.markup_ratio)
        manualPublishForm.sale_output = suggestedSale(m.output_price, manualPublishForm.markup_ratio)
      }
      syncCommissionCapDefault(manualPublishForm)
    }
  }
  applyChannelCostReference(manualPublishForm, manualPublishForm.bindings)
  ElMessage.success(`已添加 ${selected.length} 个`)
  manualChannelModels.value.forEach(m => m._selected = false)
}

async function handleManualPublish() {
  if (!manualPublishForm.model_id) return ElMessage.warning('请填写对外模型名')
  if (!manualPublishForm.bindings.length) return ElMessage.warning('请至少添加一个供应商模型')
  publishing.value = true
  try {
    applyChannelCostReference(manualPublishForm, manualPublishForm.bindings)
    const splitShares = manualSplitMode.value === 'split' ? manualSplitShares.value : null
    const payload = {
      model_id: manualPublishForm.model_id,
      description: manualPublishForm.description?.trim() || '',
      category: manualPublishForm.category,
      is_hot: !!manualPublishForm.is_hot,
      context_length: manualPublishForm.context_length,
      pricing_mode: manualPublishForm.pricing_mode,
      endpoint_type: manualPublishForm.endpoint_type,
      markup_ratio: manualPublishForm.markup_ratio,
      price_source_cost: 'manual',
      input_price: manualPublishForm.sale_input,
      output_price: manualPublishForm.sale_output,
      price_per_request: manualPublishForm.sale_per_request,
      cost_input: manualPublishForm.cost_input,
      cost_output: manualPublishForm.cost_output,
      cost_cache_creation: manualPublishForm.cost_cache_creation,
      cost_cache_read: manualPublishForm.cost_cache_read,
      cost_per_request: manualPublishForm.cost_per_request,
      cost_per_second: manualPublishForm.cost_per_second,
      sale_input: manualPublishForm.sale_input,
      sale_output: manualPublishForm.sale_output,
      sale_cache_creation: manualPublishForm.sale_cache_creation,
      sale_cache_read: manualPublishForm.sale_cache_read,
      sale_per_request: manualPublishForm.sale_per_request,
      sale_per_second: manualPublishForm.sale_per_second,
      distribution_commission_cap_rate: commissionCapPayloadRate(manualPublishForm, manualCommissionRiskEnabled.value),
      ...limitedSalePayload(manualPublishForm),
      channels: manualPublishForm.bindings.map((b, i) => ({
        channel_id: b.channel_id,
        channel_model_id: b.channel_model_id,
        upstream_model: b.upstream_model,
        priority: splitShares ? 0 : i,
        endpoint_type: b.endpoint_type || manualPublishForm.endpoint_type,
        ...(splitShares ? { weight: splitShares[manualBindingKey(b)] || 1 } : {}),
      })),
    }
    const pricingError = validatePricing(payload)
    if (pricingError) return ElMessage.warning(pricingError)
    const commissionCapError = validateCommissionCap(payload)
    if (commissionCapError) return ElMessage.warning(commissionCapError)
    const limitedSaleError = validateLimitedSale(payload)
    if (limitedSaleError) return ElMessage.warning(limitedSaleError)
    const res = await smartPublish(payload)
    ElMessage.success(`已发布 ${manualPublishForm.model_id}，绑定 ${res.bound_channels} 个供应商`)
    manualPublishVisible.value = false
    await loadAll()
  } finally { publishing.value = false }
}

onMounted(async () => {
  setLatestRecheckResult(loadStoredRecheckResult(), { persist: false })
  await loadAll()
})
</script>

<style scoped>
.page { max-width: 1400px; margin: 0 auto; }
.header-actions { display: flex; gap: 10px; align-items: center; }

/* View Tabs */
.view-tabs {
  display: flex;
  align-items: stretch;
  justify-content: space-between;
  gap: 12px;
  min-height: 56px;
  margin-bottom: 20px;
  padding: 0 8px 0 0;
  border: 1px solid var(--color-border-light);
}
.view-tab-list {
  display: flex;
  align-items: stretch;
  gap: 4px;
  flex: 0 0 auto;
  min-width: 0;
}
.view-tab-actions {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
  flex: 1 1 auto;
  min-width: 280px;
  padding: 8px 0 8px 8px;
  margin-left: auto;
  flex-wrap: wrap;
}
.view-tab {
  display: inline-flex; align-items: center; gap: 6px;
  padding: 10px 18px; border-radius: 8px 8px 0 0;
  border: 1px solid transparent; border-bottom: none;
  background: transparent; color: var(--color-text-muted);
  font-size: 13px; font-weight: 600; cursor: pointer;
  transition: all 0.15s; font-family: var(--font-sans);
  position: relative;
}
.view-tab:hover { color: var(--color-text-muted); }
.view-tab.active {
  background: var(--color-primary-bg);
  border-color: var(--color-border-light);
  color: var(--color-primary);
}
.view-tab.active::after {
  content: ''; position: absolute; bottom: -1px; left: 0; right: 0;
  height: 2px; background: var(--color-primary);
}
.toolbar-control,
.toolbar-button,
.toolbar-toggle {
  height: 34px;
  border: 1px solid var(--color-border-light);
  border-radius: 8px;
  background: #fff;
  color: var(--color-text-muted);
  font-size: 13px;
  font-family: var(--font-sans);
  box-sizing: border-box;
}
.toolbar-control {
  padding: 0 12px;
  outline: none;
  transition: border-color 0.2s, color 0.2s;
}
.toolbar-control:focus {
  border-color: var(--color-primary);
  color: var(--color-text-primary);
}
.toolbar-search-input {
  width: 220px;
}
.toolbar-select {
  width: 160px;
  padding-right: 28px;
  cursor: pointer;
  -webkit-appearance: none;
  appearance: none;
  background-image: url("data:image/svg+xml,%3Csvg width='10' height='6' viewBox='0 0 10 6' fill='none' xmlns='http://www.w3.org/2000/svg'%3E%3Cpath d='M1 1l4 4 4-4' stroke='%2364748b' stroke-width='1.5' stroke-linecap='round'/%3E%3C/svg%3E");
  background-repeat: no-repeat;
  background-position: right 10px center;
}
.toolbar-status-select {
  width: 122px;
}
.toolbar-button,
.toolbar-toggle {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  padding: 0 12px;
  white-space: nowrap;
}
.toolbar-button {
  cursor: pointer;
  transition: border-color 0.2s, color 0.2s, background 0.2s;
}
.toolbar-button:hover:not(:disabled) {
  border-color: rgba(124,58,237,0.28);
  color: var(--color-primary);
  background: rgba(124,58,237,0.04);
}
.toolbar-button:disabled {
  opacity: 0.55;
  cursor: wait;
}
.toolbar-toggle {
  cursor: pointer;
}
.toolbar-toggle input {
  width: 14px;
  height: 14px;
  margin: 0;
  accent-color: var(--color-primary);
}
.tab-badge {
  display: inline-flex; align-items: center; justify-content: center;
  min-width: 18px; height: 18px; padding: 0 5px;
  border-radius: 9px; font-size: 11px; font-weight: 700;
  background: #f43f5e; color: #fff;
  font-family: var(--font-mono);
}
.tab-count {
  font-size: 11px; font-weight: 600;
  font-family: var(--font-mono); color: inherit; opacity: 0.6;
}

/* Filter bar */
.filter-bar { margin-bottom: 8px; display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; }
.category-tabs { display: flex; gap: 4px; }

/* Vendor filter bar */
.vendor-filter-bar {
  display: flex; flex-wrap: wrap; gap: 6px;
  margin-bottom: 16px; padding: 0;
}
.vendor-tag {
  display: inline-flex; align-items: center; gap: 4px;
  padding: 5px 12px; border-radius: 16px;
  border: 1px solid var(--color-border-light);
  background: #fff; color: var(--color-text-muted);
  font-size: 12px; font-weight: 500; cursor: pointer;
  transition: all 0.15s; font-family: var(--font-sans);
  white-space: nowrap;
}
.vendor-tag:hover { border-color: rgba(124,58,237,0.3); color: var(--color-text-secondary); }
.vendor-tag.active {
  background: rgba(124,58,237,0.08); border-color: rgba(124,58,237,0.25);
  color: var(--color-primary); font-weight: 600;
}
.vendor-count {
  font-size: 10px; font-weight: 600; opacity: 0.6;
  font-family: var(--font-mono);
}
.recheck-result-strip {
  display: flex;
  align-items: center;
  gap: 8px 14px;
  flex-wrap: wrap;
  margin: -4px 0 12px;
  padding: 8px 10px 8px 12px;
  border: 1px solid rgba(245,158,11,0.20);
  border-left: 3px solid rgba(245,158,11,0.62);
  border-radius: 8px;
  background: linear-gradient(90deg, #fff 0%, rgba(255,251,235,0.72) 100%);
}
.recheck-result-main,
.recheck-result-groups,
.recheck-result-group,
.recheck-result-actions {
  display: flex;
  align-items: center;
}
.recheck-result-main {
  flex: 0 1 auto;
  min-width: 0;
  gap: 6px;
  flex-wrap: wrap;
}
.recheck-result-title {
  color: var(--color-text-primary);
  font-size: 12px;
  font-weight: 700;
}
.recheck-result-count {
  height: 22px;
  padding: 0 7px;
  border: 1px solid transparent;
  border-radius: 6px;
  font-size: 12px;
  font-weight: 700;
  font-family: var(--font-sans);
  line-height: 20px;
  white-space: nowrap;
}
button.recheck-result-count { cursor: pointer; }
.recheck-result-count.ok { color: #059669; background: rgba(16,185,129,0.08); }
.recheck-result-count.untested { color: #b45309; background: rgba(245,158,11,0.10); }
.recheck-result-count.failed { color: #dc2626; background: rgba(244,63,94,0.10); }
.recheck-result-count.active {
  border-color: currentColor;
  background: #fff;
}
.recheck-result-help {
  color: var(--color-text-muted);
  font-size: 12px;
  white-space: nowrap;
}
.recheck-result-groups {
  flex: 1 1 360px;
  min-width: 260px;
  gap: 6px 12px;
  flex-wrap: wrap;
}
.recheck-result-group {
  min-width: 0;
  gap: 6px;
  flex-wrap: wrap;
}
.recheck-group-label {
  color: #b45309;
  font-size: 11px;
  font-weight: 700;
  white-space: nowrap;
}
.recheck-group-label.failed { color: #dc2626; }
.recheck-model-chip {
  max-width: 200px;
  height: 22px;
  padding: 0 8px;
  border: 1px solid rgba(245,158,11,0.22);
  border-radius: 6px;
  background: #fff;
  color: #92400e;
  font-family: var(--font-mono);
  font-size: 11px;
  font-weight: 700;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  cursor: pointer;
}
.recheck-model-chip:hover { border-color: rgba(245,158,11,0.42); background: rgba(245,158,11,0.12); }
.recheck-model-chip.failed {
  border-color: rgba(244,63,94,0.22);
  background: rgba(244,63,94,0.06);
  color: #be123c;
}
.recheck-model-chip.failed:hover { border-color: rgba(244,63,94,0.42); background: rgba(244,63,94,0.12); }
.recheck-model-more {
  color: var(--color-text-muted);
  font-family: var(--font-mono);
  font-size: 11px;
}
.recheck-result-actions {
  flex: 0 0 auto;
  justify-content: flex-end;
  gap: 4px;
  margin-left: auto;
  white-space: nowrap;
}
.result-link-btn {
  height: 28px;
  padding: 0 8px;
  border: 1px solid rgba(124,58,237,0.16);
  border-radius: 7px;
  background: rgba(124,58,237,0.06);
  color: var(--color-primary);
  font-size: 12px;
  font-weight: 700;
  font-family: var(--font-sans);
  cursor: pointer;
}
.result-link-btn:hover { border-color: rgba(124,58,237,0.3); background: rgba(124,58,237,0.10); }
.result-link-btn.muted {
  border-color: transparent;
  background: transparent;
  color: var(--color-text-muted);
}
@media (max-width: 900px) {
  .recheck-result-strip { align-items: flex-start; }
  .recheck-result-actions { justify-content: flex-start; }
  .recheck-result-help { white-space: normal; }
}
.tab-btn {
  display: inline-flex; align-items: center; gap: 6px;
  padding: 7px 14px; border-radius: 8px;
  border: 1px solid var(--color-border-light);
  background: transparent; color: var(--color-text-muted);
  font-size: 12.5px; font-weight: 500; cursor: pointer;
  transition: all 0.15s; font-family: var(--font-sans);
}
.tab-btn:hover { border-color: var(--color-border); color: var(--color-text-muted); }
.tab-btn.active { background: rgba(124,58,237,0.08); border-color: rgba(124,58,237,0.2); color: var(--color-primary); }
/* ── Discover Cards ── */
.discover-list {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
  align-items: stretch;
}
.discover-list > .table-empty { grid-column: 1 / -1; }
.discover-card {
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  background: #fff;
  overflow: hidden;
  box-shadow: none;
  transition: border-color 0.16s ease, box-shadow 0.16s ease, background 0.16s ease;
  min-width: 0; height: 100%;
  display: flex; flex-direction: column;
}
.discover-card:hover {
  border-color: #d1d5db;
  box-shadow: 0 4px 12px rgba(15, 23, 42, 0.04);
}
.discover-card.multi-channel {
  border-color: #e5e7eb;
  box-shadow: none;
}
.discover-card.published { opacity: 0.45; }
.discover-card.published:hover { opacity: 0.65; }

.discover-card-header {
  display: flex; justify-content: space-between; align-items: center; gap: 14px;
  padding: 12px 16px;
  border-bottom: 1px solid #eef2f7;
  background: #fff;
}
.discover-card-left {
  display: flex; align-items: center; gap: 7px; flex-wrap: wrap;
  min-width: 0;
}
.discover-card-right {
  display: flex; align-items: center; justify-content: flex-end; gap: 8px; flex-wrap: wrap;
  flex-shrink: 0;
}
.discover-model-name {
  font-size: 15px; font-weight: 700; color: var(--color-text-primary);
  font-family: var(--font-mono);
  min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
  line-height: 1.3;
}
.published-badge {
  padding: 2px 8px; border-radius: 5px; font-size: 10px; font-weight: 700;
  background: rgba(52,211,153,0.12); color: var(--color-success);
  text-transform: uppercase; letter-spacing: 0.04em;
}
.published-check { display: flex; align-items: center; }

.discover-channels {
  flex: 1 1 auto;
  padding: 6px 16px 8px;
}
.discover-channel-row {
  display: block;
  padding: 9px 0;
  border-radius: 0;
  border-bottom: 1px solid #f1f5f9;
  background: transparent;
  transition: background 0.15s ease;
  min-width: 0;
}
.discover-channel-row:last-child { border-bottom: 0; }
.discover-channel-row:hover { background: #fafafa; }
.discover-channel-main { display: flex; align-items: center; gap: 12px; min-width: 0; }
.discover-channel-info { display: flex; align-items: center; gap: 8px; flex: 1; min-width: 0; }
.discover-channel-name {
  min-width: 0; overflow: hidden; color: var(--color-text-muted);
  font-size: 12px; font-weight: 600; text-overflow: ellipsis; white-space: nowrap;
}
.channel-priority-badge {
  font-family: var(--font-mono);
  font-size: 10px;
  font-weight: 700;
  color: #0f766e;
  background: #fff;
  border: 1px solid rgba(20,184,166,0.18);
  padding: 1px 5px;
  border-radius: 5px;
}

.discover-channel-price {
  display: flex; align-items: center; gap: 4px;
  font-family: var(--font-mono); font-size: 12px;
}
.price-label { color: var(--color-text-muted); font-size: 10px; font-weight: 500; }
.price-value { color: var(--color-text-primary); font-weight: 600; }
.price-sep { color: var(--color-border); }
/* Pricing rule card (detail panel) */
.pricing-rule-card {
  background: var(--color-bg-secondary); border-radius: 8px; padding: 10px 12px;
  font-size: 12px;
}
.pricing-rule-row {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 16px;
  padding: 4px 0;
}
.pr-label {
  flex: 0 0 112px;
  color: var(--color-text-muted);
}
.pr-value {
  flex: 1 1 auto;
  min-width: 0;
  color: var(--color-text-primary);
  font-family: var(--font-mono);
  overflow-wrap: anywhere;
  text-align: right;
}
.pr-cap { color: var(--color-warning); }
.pr-charge { color: var(--color-primary); font-weight: 600; }
.pr-price-list {
  display: grid;
  grid-template-columns: repeat(2, minmax(120px, 1fr));
  gap: 5px 14px;
  justify-items: stretch;
  text-align: left;
}
.pr-price-part {
  display: inline-grid;
  grid-template-columns: auto minmax(0, 1fr);
  align-items: baseline;
  gap: 4px;
  min-width: 0;
}
.pr-price-label {
  color: var(--color-text-muted);
  font-family: var(--font-sans);
  font-size: 11px;
  font-weight: 500;
}
.pr-price-amount {
  min-width: 0;
  overflow-wrap: anywhere;
}
.pr-cap .pr-price-amount {
  color: var(--color-text-muted);
}
.pr-charge .pr-price-amount {
  color: var(--color-primary);
}
.pr-period-range {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  flex-wrap: wrap;
}
.pricing-rule-divider { height: 1px; background: var(--color-border-light); margin: 4px 0; }
.pricing-rule-result { font-weight: 500; }
.channel-cost-reference-list,
.channel-cost-reference-box {
  margin-top: 10px;
  border: 1px solid var(--color-border-light);
  border-radius: 8px;
  overflow: hidden;
  background: var(--color-bg-secondary);
}
.channel-cost-reference-box { margin: 0 0 12px; }
.pricing-step-label {
  margin: 12px 0 8px;
  color: var(--color-text-secondary);
  font-size: 12px;
  font-weight: 700;
}
.pricing-step-label.is-sale {
  color: #0f766e;
}
.pricing-step-box {
  margin: 10px 0 14px;
  padding: 12px;
  overflow: visible;
  background: #fff;
  border-color: var(--color-border-light);
}
.pricing-step-box .channel-cost-reference-title {
  padding: 0;
  margin: 0 0 4px;
  color: var(--color-text-secondary);
}
.pricing-step-box .channel-cost-reference-hint {
  padding: 0;
  margin: 0 0 10px;
}
.pricing-step-box .channel-cost-reference-row {
  grid-template-columns: minmax(78px, auto) minmax(0, 1fr) auto;
  grid-template-areas:
    "name model status"
    "mode price price";
  gap: 7px 10px;
  min-height: auto;
  margin-top: 8px;
  padding: 10px 12px;
  border: 1px solid var(--color-border-light);
  border-radius: 8px;
  background: var(--color-bg-secondary);
}
.pricing-step-box .channel-cost-reference-name {
  grid-area: name;
  align-self: center;
}
.pricing-step-box .channel-cost-reference-row code {
  grid-area: model;
  align-self: center;
}
.pricing-step-box .channel-cost-reference-row > span:not(.channel-cost-reference-name):not(.channel-cost-unconfirmed):not(.channel-cost-confirmed) {
  grid-area: mode;
  align-self: center;
  justify-self: start;
  padding: 2px 7px;
  border-radius: 5px;
  background: rgba(100, 116, 139, 0.08);
}
.pricing-step-box .channel-cost-reference-row strong {
  grid-area: price;
  justify-self: stretch;
  padding: 5px 8px;
  border: 1px solid var(--color-border-light);
  border-radius: 6px;
  background: #fff;
  line-height: 1.5;
  white-space: normal;
  overflow-wrap: anywhere;
}
.pricing-step-box .channel-cost-confirmed,
.pricing-step-box .channel-cost-unconfirmed {
  grid-area: status;
  align-self: center;
  justify-self: end;
}
.channel-cost-reference-title {
  padding: 9px 12px 2px;
  color: var(--color-text-primary);
  font-size: 12px;
  font-weight: 700;
}
.channel-cost-reference-hint {
  padding: 0 12px 8px;
  color: var(--color-text-muted);
  font-size: 11px;
  line-height: 1.5;
}
.channel-cost-reference-row {
  display: grid;
  grid-template-columns: minmax(76px, 1fr) minmax(72px, 1.1fr) auto minmax(106px, auto) auto;
  align-items: center;
  gap: 8px;
  min-height: 34px;
  padding: 7px 12px;
  border-top: 1px solid var(--color-border-light);
  font-size: 11px;
}
.channel-cost-reference-name {
  overflow: hidden;
  color: var(--color-text-primary);
  font-weight: 600;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.channel-cost-reference-row code {
  overflow: hidden;
  color: var(--color-text-muted);
  font-size: 10px;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.channel-cost-reference-row > span:not(.channel-cost-reference-name):not(.channel-cost-unconfirmed):not(.channel-cost-confirmed) {
  color: var(--color-text-muted);
  white-space: nowrap;
}
.channel-cost-reference-row strong {
  color: var(--color-primary);
  font-family: var(--font-mono);
  font-size: 11px;
  font-weight: 700;
  white-space: nowrap;
}
.panel-channel-cost-list .channel-cost-reference-row {
  grid-template-columns: minmax(96px, 1fr) minmax(160px, 1.3fr) auto auto;
  grid-template-areas:
    "name model mode status"
    "price price price price";
  gap: 6px 10px;
  align-items: start;
  padding: 9px 12px;
}
.panel-channel-cost-list .channel-cost-reference-name {
  grid-area: name;
}
.panel-channel-cost-list .channel-cost-reference-row code {
  grid-area: model;
  max-width: 100%;
}
.panel-channel-cost-list .channel-cost-reference-row > span:not(.channel-cost-reference-name):not(.channel-cost-unconfirmed):not(.channel-cost-confirmed) {
  grid-area: mode;
  justify-self: start;
}
.panel-channel-cost-list .channel-cost-reference-row > strong {
  grid-area: price;
  justify-self: stretch;
  min-width: 0;
  line-height: 1.5;
  white-space: normal;
  overflow-wrap: anywhere;
}
.channel-cost-price-parts {
  grid-area: price;
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 6px 10px;
  min-width: 0;
}
.channel-cost-price-part {
  display: inline-flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
  min-width: 0;
  padding: 4px 8px;
  border: 1px solid var(--color-border-light);
  border-radius: 6px;
  background: rgba(255,255,255,0.46);
  font-family: var(--font-mono);
}
.channel-cost-price-label {
  color: var(--color-text-muted);
  font-family: var(--font-sans);
  font-size: 10px;
  font-weight: 600;
}
.channel-cost-price-part strong {
  grid-area: auto;
  justify-self: auto;
  min-width: 0;
  padding: 0;
  border: 0;
  border-radius: 0;
  background: transparent;
  color: var(--color-primary);
  font-size: 11px;
  font-weight: 700;
  overflow-wrap: anywhere;
  white-space: normal;
}
.panel-channel-cost-list .channel-cost-confirmed,
.panel-channel-cost-list .channel-cost-unconfirmed {
  grid-area: status;
  justify-self: end;
}
.channel-cost-reference-empty {
  padding: 10px 12px;
  color: var(--color-text-muted);
  font-size: 11px;
}
.channel-cost-unconfirmed {
  display: inline-flex;
  align-items: center;
  height: 18px;
  padding: 0 5px;
  border-radius: 5px;
  color: #b45309;
  background: rgba(245, 158, 11, 0.12);
  font-size: 10px;
  font-weight: 600;
  white-space: nowrap;
}
.channel-cost-confirmed {
  display: inline-flex;
  align-items: center;
  height: 18px;
  padding: 0 5px;
  border-radius: 5px;
  color: #047857;
  background: rgba(16, 185, 129, 0.12);
  font-size: 10px;
  font-weight: 600;
  white-space: nowrap;
}
.channel-cost-mode-warning {
  margin: 0 12px 10px;
  padding: 7px 9px;
  border: 1px solid rgba(245, 158, 11, 0.28);
  border-radius: 6px;
  color: #92400e;
  background: rgba(245, 158, 11, 0.08);
  font-size: 11px;
  line-height: 1.5;
}
@media (max-width: 640px) {
  .channel-cost-reference-row {
    grid-template-columns: minmax(72px, 1fr) minmax(90px, 1.2fr) auto;
  }
  .channel-cost-reference-row > span:nth-of-type(2) { display: none; }
  .commission-risk-header {
    align-items: flex-start;
    flex-direction: column;
  }
  .commission-risk-grid {
    grid-template-columns: 1fr;
  }
}
.form-field-hint {
  margin-top: 6px;
  color: var(--color-text-muted);
  font-size: 12px;
  line-height: 1.55;
}

.form-sub-title {
  font-size: 13px; font-weight: 600; color: var(--color-text-primary);
  margin: 12px 0 4px; padding-bottom: 4px; border-bottom: 1px solid var(--color-border-light);
}

/* 价格标签与数值分列对齐：标签列按最长标签自适应，数值列占满剩余空间并自然换行 */
.price-dual {
  display: grid;
  grid-template-columns: max-content minmax(0, 1fr);
  align-items: baseline;
  column-gap: 10px;
  row-gap: 4px;
  font-size: 11.5px;
  line-height: 1.45;
}
.price-row { display: contents; }
.price-key { color: var(--color-text-muted); white-space: nowrap; }
.price-value {
  min-width: 0;
  font-family: var(--font-mono);
  color: var(--color-text-secondary);
  overflow-wrap: anywhere;
}
.price-row-charge .price-key { font-weight: 600; color: var(--color-text-secondary); }
.price-row-charge.is-highlight .price-key,
.price-row-charge.is-highlight .price-value { color: var(--color-primary); }
.price-value .limited-sale-badge { margin-left: 6px; vertical-align: middle; }
.cell-name-line {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}
.cell-name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.hot-model-badge {
  display: inline-flex;
  align-items: center;
  height: 18px;
  padding: 0 7px;
  border-radius: 999px;
  font-size: 10px;
  font-weight: 800;
  line-height: 1;
  color: #c2410c;
  background: linear-gradient(90deg, rgba(255,247,237,0.96), rgba(254,215,170,0.78));
  border: 1px solid rgba(249,115,22,0.28);
  flex-shrink: 0;
}
.limited-sale-badge {
  display: inline-flex; align-items: center;
  height: 18px; padding: 0 6px; border-radius: 999px;
  font-size: 10px; font-family: var(--font-sans); font-weight: 700;
  color: #0f766e; background: rgba(20,184,166,0.10);
}
.limited-sale-badge.scheduled { color: #7c3aed; background: rgba(124,58,237,0.10); }
.limited-sale-badge.expired { color: #64748b; background: rgba(100,116,139,0.10); }
.limited-sale-badge.invalid { color: #dc2626; background: rgba(220,38,38,0.10); }
.limited-sale-box {
  margin: 12px 0; padding: 12px;
  border: 1px solid rgba(20,184,166,0.18);
  border-radius: 8px; background: rgba(20,184,166,0.04);
}
.limited-sale-header {
  display: flex; align-items: center; justify-content: space-between; gap: 12px;
  font-size: 13px; font-weight: 700; color: #0f766e;
}
.limited-sale-hint {
  margin: 8px 0 10px;
  color: var(--color-text-muted);
  font-size: 12px;
  line-height: 1.5;
}
.commission-risk-box {
  margin: 12px 0 10px;
  padding: 12px;
  border: 1px solid rgba(14,165,233,0.16);
  border-radius: 8px;
  background: rgba(14,165,233,0.035);
}
.commission-risk-box.is-enabled {
  background: #f8fbff;
}
.commission-risk-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 0;
  color: #075985;
}
.commission-risk-box.is-enabled .commission-risk-header {
  margin-bottom: 12px;
}
.commission-risk-header > div:not(.commission-risk-actions) {
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.commission-risk-header .commission-risk-actions {
  display: flex;
  align-items: center;
  flex-direction: row;
  gap: 10px;
  flex-shrink: 0;
}
.commission-risk-header span {
  font-size: 13px;
  font-weight: 800;
}
.commission-risk-header small {
  color: #64748b;
  font-size: 11px;
  font-weight: 500;
  line-height: 1.35;
}
.commission-risk-header b {
  flex-shrink: 0;
  padding: 3px 8px;
  border: 1px solid rgba(14,165,233,0.14);
  border-radius: 999px;
  background: #fff;
  font-family: var(--font-mono);
  font-size: 11px;
  color: #0369a1;
}
.commission-risk-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 10px;
  align-items: stretch;
}
.commission-risk-control {
  min-width: 0;
  padding: 10px;
  border: 1px solid rgba(14,165,233,0.12);
  border-radius: 7px;
  background: #fff;
}
.commission-risk-control small,
.commission-risk-formula small {
  display: block;
  margin-top: 7px;
  color: #64748b;
  font-size: 11px;
  line-height: 1.45;
}
.percent-input-wrap {
  position: relative;
  width: 100%;
  margin-top: 6px;
}
.percent-input-wrap::after {
  content: '%';
  position: absolute;
  top: 50%;
  right: 42px;
  transform: translateY(-50%);
  z-index: 1;
  color: var(--color-text-muted);
  font-size: 13px;
  pointer-events: none;
}
.percent-input-number {
  width: 100%;
}
.percent-input-number :deep(.el-input__inner) {
  padding-right: 28px;
}
.commission-risk-formula {
  min-width: 0;
  min-height: 100%;
  display: flex;
  flex-direction: column;
  justify-content: flex-start;
  gap: 4px;
  padding: 10px;
  border-radius: 7px;
  background: #fff;
  border: 1px solid rgba(14,165,233,0.12);
}
.commission-risk-formula span {
  color: var(--color-text-muted);
  font-size: 11px;
}
.commission-risk-formula strong {
  color: var(--color-text-primary);
  font-size: 12px;
  line-height: 1.45;
  letter-spacing: 0;
}
.commission-risk-message {
  margin-top: 10px;
  padding-top: 10px;
  border-top: 1px solid rgba(14,165,233,0.10);
  font-size: 12px;
  line-height: 1.5;
  color: var(--color-text-muted);
}
.commission-risk-message.warning { color: #b45309; }
.commission-risk-message.danger { color: #dc2626; }
.edit-risk-box {
  margin: 10px 0 14px;
}
.manual-risk-box {
  margin-top: 10px;
}
.hot-config-box {
  margin: 12px 0;
  padding: 12px;
  border: 1px solid rgba(249,115,22,0.20);
  border-radius: 8px;
  background: rgba(255,247,237,0.72);
}
.hot-config-box.compact {
  margin: 10px 0 12px;
}
.manual-hot-box {
  margin-top: 10px;
}
.hot-config-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  font-size: 13px;
  font-weight: 700;
  color: #c2410c;
}
.hot-config-hint {
  margin-top: 6px;
  color: var(--color-text-muted);
  font-size: 12px;
  line-height: 1.5;
}
.manual-limited-sale { margin-top: 8px; }
.pr-cap { color: var(--color-text-muted); }
.pr-charge { color: var(--color-text-muted); }
.pr-charge.is-highlight { color: var(--color-primary); }
.price-cap-tag { font-size: 10px; color: var(--color-warning); margin-left: 4px; }
.status-hint-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 14px;
  height: 14px;
  margin-left: 4px;
  border-radius: 999px;
  border: 1px solid currentColor;
  font-size: 9px;
  font-weight: 700;
  line-height: 1;
  opacity: 0.72;
  cursor: help;
  font-family: var(--font-mono);
}
.del-btn {
  width: 28px; height: 28px; border-radius: 7px; border: 1px solid transparent;
  background: transparent; color: var(--color-text-muted); cursor: pointer;
  line-height: 1; display: inline-flex; align-items: center; justify-content: center;
  transition: all 0.15s;
}
.del-btn:hover { border-color: rgba(244,63,94,0.16); background: rgba(244,63,94,0.08); color: #f43f5e; }
.price-pair { display: flex; gap: 12px; font-family: var(--font-mono); font-size: 12.5px; }
.price-item { display: flex; align-items: center; gap: 3px; color: var(--color-text-primary); }
.price-item-request { color: #7c3aed; font-weight: 600; }
.price-label { font-size: 10px; color: var(--color-text-muted); font-family: var(--font-sans); }
.price-unit { color: var(--color-text-muted); font-size: 10px; }

.channel-status-dot {
  width: 7px; height: 7px; border-radius: 50%; flex-shrink: 0;
}
.channel-status-dot.active { background: #22c55e; box-shadow: none; }
.channel-status-dot.degraded { background: #fbbf24; box-shadow: none; }
.channel-status-dot.down { background: #fb7185; box-shadow: none; }
.channel-status-dot.tested-fail { background: #cbd5e1; box-shadow: none; }

.multi-badge {
  padding: 2px 8px; border-radius: 5px; font-size: 10px; font-weight: 700;
  background: #fff; color: var(--color-primary);
  border: 1px solid #ede9fe;
}
.variant-badge {
  padding: 2px 8px; border-radius: 5px; font-size: 10px; font-weight: 700;
  background: #fff; color: #b45309; cursor: help;
  border: 1px solid #ffedd5;
}
.partially-bound-hint {
  font-size: 11px; color: var(--color-warning); font-weight: 600;
  white-space: nowrap;
}

.discover-variants {
  padding: 6px 18px 2px;
  display: flex; align-items: center; gap: 6px; flex-wrap: wrap;
}
.discover-variants-label {
  font-size: 10px; color: var(--color-text-muted); font-weight: 600;
  text-transform: uppercase; letter-spacing: 0.04em;
}
.variant-code {
  font-size: 10px; padding: 1px 6px; border-radius: 4px;
  background: var(--color-bg-secondary); color: var(--color-text-muted);
  font-family: var(--font-mono);
  border: 1px solid var(--color-border-light);
}
.upstream-hint {
  font-size: 10px; padding: 0;
  color: #b45309;
  background: transparent;
  border: 0;
  font-family: var(--font-mono);
  max-width: 180px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}

.discover-card .category-tag {
  background: #fff;
  color: var(--color-primary);
  border: 1px solid #ede9fe;
}

.discover-card .provider-tag {
  background: #fff !important;
  color: #6b7280 !important;
  border: 1px solid #e5e7eb;
}

.discover-card .pm-primary-btn {
  border-radius: 6px;
  box-shadow: none;
}

.discover-card .pm-primary-btn:hover:not(:disabled) {
  filter: brightness(1.04);
  transform: translateY(-1px);
}

.discover-card .btn-action {
  border-color: rgba(124, 58, 237, 0.18);
  border-radius: 6px;
  background: #fff;
  color: var(--color-primary);
  font-weight: 600;
  box-shadow: none;
}

.discover-card .btn-action:hover:not(:disabled) {
  border-color: rgba(124, 58, 237, 0.28);
  background: rgba(124, 58, 237, 0.05);
}

.discover-channel-actions {
  display: flex; align-items: center; gap: 8px; flex-shrink: 0;
}
.test-btn {
  min-height: 24px;
  padding: 3px 10px; border-radius: 6px; font-size: 11px; font-weight: 600;
  border: 1px solid #e5e7eb; background: #fff;
  color: var(--color-text-muted); cursor: pointer; transition: all 0.15s ease;
  font-family: var(--font-mono); white-space: nowrap; min-width: 50px; text-align: center;
}
.test-btn:hover:not(:disabled) { border-color: #d8b4fe; color: var(--color-primary); background: #fff; }
.test-btn:disabled { opacity: 0.5; cursor: wait; }
.test-btn.ok { border-color: rgba(16,185,129,0.24); color: #0f766e; background: #fff; }
.test-btn.error { border-color: rgba(244,63,94,0.24); color: var(--color-danger); background: #fff; }
:global(.test-error-tooltip) {
  max-width: 320px;
  line-height: 1.55;
  overflow-wrap: anywhere;
  white-space: normal;
}

.test-all-btn {
  height: 30px; padding: 0 12px; border-radius: 6px; font-size: 12px; font-weight: 600;
  border: 1px solid rgba(124,58,237,0.18); background: #fff;
  color: var(--color-primary); cursor: pointer; transition: all 0.15s;
  font-family: var(--font-sans); white-space: nowrap;
}
.test-all-btn:hover:not(:disabled) { border-color: rgba(124,58,237,0.28); background: rgba(124,58,237,0.05); }
.test-all-btn:disabled { opacity: 0.5; cursor: wait; }

.discover-test-summary {
  margin-top: auto;
  padding: 10px 16px 12px;
  font-size: 12px; color: var(--color-text-muted);
  display: flex; align-items: center; gap: 6px;
  border-top: 1px solid #eef2f7;
  background: #fff;
}
.discover-test-summary .summary-ok { color: var(--color-success); font-weight: 600; }
.discover-test-summary .summary-fail { color: var(--color-danger); font-weight: 600; }
.discover-test-summary .summary-sep { color: var(--color-border); }

.bound-tag,
.unbound-tag {
  font-size: 10px; font-weight: 600;
  padding: 2px 8px; border-radius: 4px;
  white-space: nowrap;
}
.bound-tag {
  color: var(--color-success);
  background: rgba(52,211,153,0.08);
}
.unbound-tag {
  color: var(--color-text-muted);
  background: var(--color-bg-secondary);
  border: 1px solid var(--color-border-light);
}

/* ── Smart Publish Dialog ── */
.sp-dialog { display: flex; flex-direction: column; gap: 16px; }
.sp-section { display: flex; flex-direction: column; gap: 6px; }
.sp-label { font-size: 12px; font-weight: 600; color: var(--color-text-muted); }
.sp-hint { font-size: 11px; color: var(--color-text-muted); }
.sp-row { display: flex; gap: 16px; }
.sp-contract-summary {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  padding: 10px 12px;
  border: 1px solid rgba(124, 58, 237, 0.16);
  border-radius: 8px;
  background: rgba(124, 58, 237, 0.035);
}
.sp-contract-summary > div { display: flex; flex: 1; min-width: 0; flex-direction: column; gap: 3px; }
.sp-contract-summary span { color: var(--color-text-muted); font-size: 11px; }
.sp-contract-summary strong { color: var(--color-text); font-size: 13px; }
.sp-contract-summary small { flex: 1; min-width: 0; max-width: none; color: var(--color-text-muted); font-size: 11px; line-height: 1.55; }
.sp-contract-summary.is-warning { border-color: rgba(245, 158, 11, 0.4); background: rgba(245, 158, 11, 0.06); }
.sp-contract-summary.is-warning small { color: #b45309; }
.contract-toggle-btn {
  flex-shrink: 0;
  padding: 0;
  font-size: 11px;
  line-height: 1;
}
.contract-resolution-box {
  width: 100%;
  padding: 10px 12px;
  border: 1px solid rgba(124, 58, 237, 0.16);
  border-radius: 8px;
  background: rgba(124, 58, 237, 0.035);
}
.contract-resolution-box.is-warning {
  border-color: rgba(245, 158, 11, 0.4);
  background: rgba(245, 158, 11, 0.06);
}
.contract-resolution-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 0;
}
.contract-resolution-header > div {
  display: flex;
  flex: 1;
  min-width: 0;
  flex-direction: column;
  gap: 2px;
}
.contract-resolution-header span,
.contract-resolution-header small {
  color: var(--color-text-muted);
  font-size: 11px;
  line-height: 1.45;
}
.contract-resolution-header strong {
  color: var(--color-text-primary);
  font-size: 13px;
}
.contract-channel-list {
  margin-top: 8px;
  border: 1px solid var(--color-border-light);
  border-radius: 6px;
  overflow: hidden;
  background: rgba(255, 255, 255, 0.02);
}
.smart-contract-list {
  margin-top: -8px;
}
.contract-channel-row {
  display: grid;
  grid-template-columns: minmax(92px, 1fr) minmax(130px, 1.4fr) minmax(92px, auto);
  align-items: center;
  gap: 8px;
  min-height: 32px;
  padding: 7px 10px;
  border-top: 1px solid var(--color-border-light);
  font-size: 11px;
}
.contract-channel-row:first-child {
  border-top: 0;
}
.contract-channel-row span,
.contract-channel-row code {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.contract-channel-row span {
  color: var(--color-text-primary);
  font-weight: 600;
}
.contract-channel-row code {
  color: var(--color-text-muted);
  font-size: 10px;
}
.contract-channel-row strong {
  color: var(--color-primary);
  font-size: 11px;
  font-weight: 700;
  white-space: nowrap;
}
.contract-warning {
  margin-top: 8px;
  color: #b45309;
  font-size: 11px;
  line-height: 1.5;
}
.sp-footer {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 12px;
  padding-top: 12px;
  border-top: 1px solid var(--color-border-light);
}
.sp-footer-info {
  flex: 1;
  min-width: 0;
  text-align: right;
  color: var(--color-text-muted);
  font-size: 12px;
  line-height: 1.55;
}
.sp-footer-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
}
.sp-footer-actions .pm-primary-btn {
  min-width: 88px;
  justify-content: center;
}
.sp-channels { display: flex; flex-direction: column; gap: 4px; }
.sp-split-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 8px;
  padding: 8px 12px;
  border: 1px solid var(--color-border-light);
  border-radius: 8px;
  background: var(--color-bg-hover);
}
.sp-split-copy { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.sp-split-title { font-size: 12px; font-weight: 600; color: var(--color-text-primary); }
.sp-split-copy small { font-size: 11px; line-height: 1.45; color: var(--color-text-muted); }
.sp-split-select { width: 132px; flex-shrink: 0; }
.sp-channel-split { display: inline-flex; align-items: center; gap: 4px; flex-shrink: 0; }
.sp-split-input {
  width: 52px; height: 26px; padding: 0 6px; text-align: center;
  border: 1px solid var(--color-border-light); border-radius: 6px;
  background: var(--color-bg-secondary); color: var(--color-text-primary);
  font-size: 12px; font-family: var(--font-mono);
  outline: none; -moz-appearance: textfield;
}
.sp-split-input:focus { border-color: var(--color-primary); }
.sp-split-input::-webkit-outer-spin-button,
.sp-split-input::-webkit-inner-spin-button { -webkit-appearance: none; }
.sp-split-unit { font-size: 11px; color: var(--color-text-muted); }
.sp-channel-row {
  display: flex; align-items: center; gap: 10px;
  padding: 8px 12px; border-radius: 8px;
  background: var(--color-bg-hover); border: 1px solid var(--color-border-light);
}
.sp-channel-row.disabled { opacity: 0.55; }
.sp-channel-main { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 6px; }
.sp-channel-top { display: flex; align-items: center; gap: 8px; }
.sp-channel-bottom { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.sp-channel-name { font-size: 12px; font-weight: 600; color: var(--color-text-primary); }
.sp-channel-selected { border-color: rgba(124,58,237,0.2); background: var(--color-primary-bg); }
.sp-channel-price-source { border-color: rgba(52,211,153,0.3); background: rgba(52,211,153,0.05); }
.sp-price-tag {
  font-size: 11px; color: var(--color-text-muted);
  font-family: var(--font-mono);
}
.sp-price-tag.empty {
  color: #f59e0b;
  font-family: var(--font-sans);
}
.sp-price-tag b { color: var(--color-text-primary); }
.sp-use-price-btn {
  padding: 2px 10px; border-radius: 5px; font-size: 10px; font-weight: 600;
  border: 1px solid var(--color-border-light); background: transparent;
  color: var(--color-text-muted); cursor: pointer; transition: all 0.15s;
  font-family: var(--font-sans); white-space: nowrap;
}
.sp-use-price-btn:hover { border-color: rgba(124,58,237,0.2); color: var(--color-primary); }
.sp-use-price-btn:disabled {
  cursor: not-allowed;
  opacity: 0.55;
}
.sp-use-price-btn.active {
  border-color: rgba(52,211,153,0.3); background: rgba(52,211,153,0.1); color: var(--color-success);
}
.sp-price-source-tag {
  display: inline-block; margin-left: 8px; padding: 1px 8px;
  border-radius: 4px; font-size: 10px; font-weight: 600;
  background: rgba(52,211,153,0.1); color: var(--color-success);
  text-transform: none; letter-spacing: 0;
}
.sp-sub-label { font-size: 11px; color: var(--color-text-muted); margin-bottom: 4px; }

/* ── Drawer Overrides ── */
:deep(.el-drawer) {
  background: #fff !important;
  border: 1px solid var(--color-border-light);
}
:deep(.el-drawer__body) {
  padding: 0 !important;
}

.data-table { table-layout: fixed; }
.pm-loading-wrap { min-height: 320px; padding: 28px 20px; box-sizing: border-box; }
.published-models-table .pm-col-name { width: 21%; }
.published-models-table .pm-col-type { width: 8%; }
.published-models-table .pm-col-provider { width: 14%; }
.published-models-table .pm-col-price { width: 39%; }
.published-models-table .pm-col-status { width: 8%; }
.published-models-table .pm-col-actions { width: 10%; }
.published-models-table th,
.published-models-table td {
  padding-left: 18px;
  padding-right: 18px;
}
.published-models-table th:nth-child(2),
.published-models-table td:nth-child(2),
.published-models-table th:nth-child(3),
.published-models-table td:nth-child(3) {
  padding-left: 14px;
  padding-right: 14px;
}
.published-models-table th:nth-child(6),
.published-models-table td:nth-child(6) {
  padding-left: 14px;
  padding-right: 14px;
}
.data-table td { overflow: hidden; text-overflow: ellipsis; }
.data-row { cursor: pointer; }
.data-row.row-selected { background: var(--color-primary-bg) !important; }
.data-row.row-selected td { border-bottom-color: rgba(124,58,237,0.12); }
.row-actions-cell { overflow: visible !important; }
.row-actions {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 12px;
  width: max-content;
  min-width: 72px;
  max-width: 118px;
  margin: 0 auto;
}

.category-tag {
  max-width: 100%;
  padding: 2px 8px; border-radius: 5px; font-size: 11px; font-weight: 600;
  font-family: var(--font-mono); display: inline-block;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.category-tag.chat { background: rgba(124,58,237,0.08); color: var(--color-primary); }
.category-tag.embedding { background: rgba(124,58,237,0.06); color: var(--color-primary); }
.category-tag.image { background: rgba(124,58,237,0.08); color: var(--color-primary); }
.category-tag.audio { background: rgba(124,58,237,0.06); color: var(--color-primary); }
.category-tag.rerank { background: rgba(124,58,237,0.08); color: var(--color-primary); }

.support-channel-list {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  min-width: 0;
}
.support-channel-chip {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  width: max-content;
  max-width: 116px;
  min-width: 0;
  justify-content: flex-start;
  padding: 3px 7px;
  border-radius: 999px;
  border: 1px solid rgba(124,58,237,0.16);
  background: rgba(124,58,237,0.08);
  color: var(--color-primary);
  font-size: 11px;
  font-weight: 600;
}
.support-channel-chip.unavailable {
  border-color: rgba(148,163,184,0.18);
  background: rgba(148,163,184,0.08);
  color: var(--color-text-muted);
}
.support-channel-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  flex-shrink: 0;
  background: #34d399;
  box-shadow: 0 0 6px rgba(52,211,153,0.28);
}
.support-channel-dot.degraded {
  background: #fbbf24;
  box-shadow: 0 0 6px rgba(251,191,36,0.28);
}
.support-channel-dot.down {
  background: #fb7185;
  box-shadow: none;
}
.support-channel-name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  max-width: 100%;
  min-width: 0;
}
.support-channel-more {
  flex: 0 0 auto;
  font-size: 11px;
  font-weight: 700;
  color: var(--color-text-muted);
  font-family: var(--font-mono);
}

.channel-count { font-family: var(--font-mono); font-size: 13px; font-weight: 600; color: var(--color-text-muted); }
.channel-count.has-channels { color: var(--color-primary); }
.channel-total { color: var(--color-text-muted); font-weight: 400; }

/* ── Detail Panel ── */
.detail-panel { display: flex; flex-direction: column; }

.panel-header {
  padding: 24px 24px 20px;
  border: 1px solid var(--color-border-light);
  display: flex; justify-content: space-between; align-items: flex-start;
}
.panel-header-info { flex: 1; min-width: 0; }
.panel-model-name {
  font-size: 16px; font-weight: 700;
  font-family: var(--font-sans);
  color: var(--color-text-primary); margin-bottom: 2px; word-break: break-all;
}
.panel-model-id {
  font-size: 12px; color: var(--color-text-muted);
  font-family: var(--font-mono);
  margin-bottom: 10px; word-break: break-all;
}
.panel-header-tags { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.panel-header-actions { display: flex; gap: 6px; flex-shrink: 0; margin-left: 12px; }

.panel-section {
  padding: 20px 24px;
  border: 1px solid var(--color-border-light);
}
.panel-section:last-child { border-bottom: none; }
.panel-section-title {
  font-size: 11px; font-weight: 600; color: var(--color-text-muted);
  text-transform: uppercase; letter-spacing: 0.05em; margin-bottom: 14px;
}
.panel-section-header {
  display: flex; justify-content: space-between; align-items: center; margin-bottom: 14px;
  gap: 12px;
}
.panel-section-header .panel-section-title { margin-bottom: 0; }
.panel-section-desc {
  margin-top: 4px;
  color: var(--color-text-muted);
  font-size: 11px;
  line-height: 1.5;
}
.panel-section-actions {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
}
.panel-add-provider-btn {
  height: 30px;
  padding: 0 12px;
  font-size: 12px;
  border-radius: 7px;
}

.panel-info-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }
.panel-info-item { display: flex; flex-direction: column; gap: 3px; }
.panel-info-label { font-size: 11px; font-weight: 500; color: var(--color-text-muted); text-transform: uppercase; letter-spacing: 0.04em; }
.panel-info-value { font-size: 14px; font-weight: 600; color: var(--color-text-primary); font-family: var(--font-mono); }
.panel-info-muted { color: var(--color-text-muted); }
.latency-fast { color: var(--color-success); }
.latency-medium { color: var(--color-warning); }
.latency-slow { color: var(--color-danger); }
.panel-description {
  margin-top: 14px;
  padding: 12px;
  border-radius: 8px;
  background: var(--color-bg-hover);
  border: 1px solid var(--color-border-light);
}
.panel-description-text {
  margin-top: 8px;
  line-height: 1.7;
  color: var(--color-text-primary);
  white-space: pre-wrap;
  word-break: break-word;
}

.panel-error {
  margin-top: 12px; padding: 8px 12px;
  background: rgba(244,63,94,0.08); border-radius: 6px;
  border: 1px solid rgba(244,63,94,0.15);
  font-size: 12px; color: var(--color-danger); word-break: break-all;
}

.panel-provider-list { display: flex; flex-direction: column; gap: 8px; }
.panel-split-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 10px;
  padding: 9px 12px;
  border: 1px solid var(--color-border-light);
  border-radius: 8px;
  background: var(--color-bg-hover);
}
.panel-split-copy { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.panel-split-title { font-size: 12px; font-weight: 600; color: var(--color-text-primary); }
.panel-split-copy small { font-size: 11px; line-height: 1.45; color: var(--color-text-muted); }
.panel-provider-split {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  flex-shrink: 0;
}
.panel-provider-split-label { font-size: 11px; color: var(--color-text-muted); }
.panel-split-input {
  width: 52px; height: 26px; padding: 0 6px;
  text-align: center;
  border: 1px solid var(--color-border-light); border-radius: 6px;
  background: var(--color-bg-secondary); color: var(--color-text-primary);
  font-size: 12px; font-family: var(--font-mono);
  outline: none; -moz-appearance: textfield;
}
.panel-split-input:focus { border-color: var(--color-primary); }
.panel-split-input::-webkit-outer-spin-button,
.panel-split-input::-webkit-inner-spin-button { -webkit-appearance: none; }
.panel-provider-split-unit { font-size: 11px; color: var(--color-text-muted); }
.panel-provider-share { color: var(--color-primary); font-weight: 600; }
.panel-provider-share.is-inactive { color: var(--color-text-muted); font-weight: 500; }
.panel-provider-row {
  display: grid;
  grid-template-columns: 14px minmax(0, 1fr) auto;
  grid-template-areas:
    "status main actions";
  align-items: center;
  gap: 10px 12px;
  padding: 10px 12px; border-radius: 8px;
  background: var(--color-bg-hover); border: 1px solid var(--color-border-light);
  transition: background 0.15s;
}
.panel-provider-row.unavailable { opacity: 0.78; }
.panel-provider-row:hover { background: var(--color-bg-secondary); }
.panel-provider-actions {
  grid-area: actions;
  display: inline-flex;
  align-items: center;
  justify-self: end;
  gap: 10px;
  min-width: max-content;
}
.panel-provider-order {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  flex-shrink: 0;
}
.panel-provider-order-label {
  margin-right: 2px;
  color: var(--color-text-muted);
  font-size: 11px;
}
.panel-provider-order-btn {
  width: 24px;
  height: 24px;
  padding: 0;
  border: 1px solid var(--color-border-light);
  border-radius: 6px;
  background: var(--color-bg-secondary);
  color: var(--color-text-primary);
  cursor: pointer;
  font-size: 14px;
  line-height: 1;
}
.panel-provider-order-btn:hover:not(:disabled) {
  border-color: var(--color-primary);
  color: var(--color-primary);
}
.panel-provider-order-btn:disabled {
  cursor: not-allowed;
  opacity: 0.35;
}
.panel-provider-priority { flex-shrink: 0; }
.priority-input {
  width: 40px; height: 26px; text-align: center;
  border: 1px solid var(--color-border-light); border-radius: 6px;
  background: var(--color-bg-secondary); color: var(--color-text-muted);
  font-size: 11px; font-weight: 600; font-family: var(--font-mono);
  outline: none; -moz-appearance: textfield;
}
.priority-input::-webkit-outer-spin-button, .priority-input::-webkit-inner-spin-button { -webkit-appearance: none; }
.panel-provider-status {
  grid-area: status;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 14px;
  min-height: 24px;
  flex-shrink: 0;
}
.panel-provider-status .status-indicator {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #34d399;
  box-shadow: 0 0 6px rgba(52,211,153,0.35);
}
.panel-provider-status.degraded .status-indicator {
  background: #fbbf24;
  box-shadow: 0 0 6px rgba(251,191,36,0.35);
}
.panel-provider-status.down .status-indicator {
  background: #fb7185;
  box-shadow: none;
}
.panel-provider-main {
  grid-area: main;
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.panel-provider-topline,
.panel-provider-meta {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  min-width: 0;
}
.panel-provider-meta {
  color: var(--color-text-muted);
  font-size: 11px;
  font-family: var(--font-mono);
}
.panel-provider-info { display: flex; align-items: center; gap: 6px; flex: 1; min-width: 0; }
.panel-provider-name {
  min-width: 0;
  font-size: 12px;
  font-weight: 600;
  color: var(--color-text-primary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.panel-provider-state {
  margin-left: 0;
  color: var(--color-text-muted);
  font-size: 11px;
  white-space: nowrap;
}
.panel-provider-remove {
  align-self: center;
  flex-shrink: 0;
  padding: 4px 6px;
}
.panel-provider-empty { padding: 24px 0; text-align: center; color: var(--color-text-muted); font-size: 12px; }
.panel-test-result-block {
  margin-top: 12px;
  padding-top: 12px;
  border-top: 1px dashed var(--color-border-light);
}
.panel-test-result-header {
  display: flex; align-items: center; justify-content: space-between; gap: 12px;
  margin-bottom: 4px;
}
.panel-test-result-title {
  font-size: 12px; font-weight: 700; color: var(--color-text-primary);
}
.panel-test-result-summary {
  font-size: 11px; color: var(--color-text-muted); font-family: var(--font-mono);
}
.panel-test-result-desc {
  font-size: 11px; color: var(--color-text-muted);
  margin-bottom: 8px;
}
.panel-test-result-list {
  display: flex; flex-direction: column; gap: 8px;
}

.panel-actions { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
.panel-publish-switch { display: flex; align-items: center; gap: 10px; }

.provider-tag {
  padding: 2px 8px; border-radius: 5px; font-size: 10px; font-weight: 700;
  display: inline-block; white-space: nowrap;
}
.code-inline {
  font-size: 11px; font-family: var(--font-mono);
  color: var(--color-text-muted); background: var(--color-bg-secondary);
  padding: 3px 8px; border-radius: 5px;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 140px;
}
.panel-provider-upstream { max-width: 260px; }

@media (max-width: 760px) {
  .panel-header,
  .panel-section {
    padding-left: 16px;
    padding-right: 16px;
  }
  .panel-section-header {
    align-items: flex-start;
    flex-direction: column;
  }
  .panel-section-actions {
    width: 100%;
    justify-content: flex-end;
  }
  .pricing-rule-row {
    flex-direction: column;
    gap: 2px;
  }
  .pr-label {
    flex-basis: auto;
  }
  .pr-value {
    text-align: left;
  }
  .pr-price-list,
  .channel-cost-price-parts {
    grid-template-columns: 1fr;
  }
  .pr-period-range {
    justify-content: flex-start;
  }
  .panel-channel-cost-list .channel-cost-reference-row {
    grid-template-columns: minmax(0, 1fr) auto;
    grid-template-areas:
      "name status"
      "model model"
      "mode mode"
      "price price";
  }
  .panel-channel-cost-list .channel-cost-reference-row > span:not(.channel-cost-reference-name):not(.channel-cost-unconfirmed):not(.channel-cost-confirmed) {
    display: inline-flex;
  }
  .panel-provider-row {
    grid-template-columns: 14px minmax(0, 1fr);
    grid-template-areas:
      "status main"
      ". actions";
    align-items: start;
  }
  .panel-provider-actions {
    justify-self: start;
    flex-wrap: wrap;
    min-width: 0;
  }
  .panel-provider-order {
    flex-wrap: wrap;
  }
  .panel-provider-remove {
    align-self: start;
  }
  .panel-provider-upstream {
    max-width: 100%;
  }
}

.channel-status {
  display: inline-flex; align-items: center; gap: 5px;
  font-size: 12px; font-weight: 600; color: var(--color-text-muted); white-space: nowrap;
}
.channel-status.active { color: var(--color-success); }
.channel-status.degraded { color: var(--color-warning); }
.channel-status.down { color: var(--color-danger); }
.channel-status .status-indicator { width: 6px; height: 6px; border-radius: 50%; flex-shrink: 0; }
.channel-status.active .status-indicator { background: #34d399; box-shadow: 0 0 6px rgba(52,211,153,0.4); }
.channel-status.degraded .status-indicator { background: #fbbf24; box-shadow: 0 0 6px rgba(251,191,36,0.4); }
.channel-status.down .status-indicator { background: #fb7185; box-shadow: 0 0 6px rgba(251,113,133,0.4); }

.link-btn {
  background: none; border: none; color: var(--color-primary);
  font-size: 12px; font-weight: 600; cursor: pointer;
  padding: 4px 8px; border-radius: 6px; transition: all 0.15s;
  font-family: var(--font-sans); white-space: nowrap;
}
.link-btn:hover { background: rgba(124,58,237,0.1); }
.link-btn.danger { color: var(--color-danger); }
.link-btn.danger:hover { background: rgba(244,63,94,0.1); }

.test-result-row {
  display: flex; align-items: center; gap: 10px;
  padding: 10px 14px; border: 1px solid var(--color-border-light);
  border-radius: 8px; margin-bottom: 6px; background: var(--color-bg-hover);
}
.test-result-row .status-indicator { width: 6px; height: 6px; border-radius: 50%; flex-shrink: 0; }
.test-result-row .status-indicator.active { background: #34d399; box-shadow: 0 0 6px rgba(52,211,153,0.4); }
.test-result-row .status-indicator.down { background: #fb7185; box-shadow: 0 0 6px rgba(251,113,133,0.4); }
.result-name { flex: 1; font-size: 13px; font-weight: 600; color: var(--color-text-primary); }
.result-upstream {
  max-width: 120px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--color-text-muted);
  font-family: var(--font-mono);
  font-size: 11px;
}
.result-latency { color: var(--color-text-muted); font-size: 12px; font-family: var(--font-mono); }

.pm-primary-btn {
  display: inline-flex; align-items: center; gap: 6px;
  height: 34px; padding: 0 14px; border-radius: 8px; border: none;
  background: var(--color-primary);
  color: #fff; font-size: 13px; font-weight: 600; cursor: pointer;
  font-family: var(--font-sans); transition: all 0.2s;
}
.pm-primary-btn:hover:not(:disabled) { filter: brightness(1.1); transform: translateY(-1px); }
.pm-primary-btn:disabled { opacity: 0.5; cursor: not-allowed; }
.publish-disabled-hint {
  display: inline-flex; align-items: center;
  height: 30px; padding: 0 12px; border-radius: 8px;
  background: var(--color-bg-secondary); border: 1px solid var(--color-border-light);
  color: var(--color-text-muted); font-size: 12px;
}

/* ── Manual Publish Dialog (Redesigned) ── */
:deep(.mp-dialog-wrapper .el-dialog__header) { padding: 0; margin: 0; }
:deep(.mp-dialog-wrapper .el-dialog__body) { padding: 0; }
:deep(.mp-dialog-wrapper .el-dialog__footer) { padding: 0; }
:deep(.mp-dialog-wrapper .el-dialog) { border-radius: 16px; overflow: hidden; }

.mp-header {
  display: flex; justify-content: space-between; align-items: center;
  padding: 20px 24px; border: 1px solid var(--color-border-light);
}
.mp-header-left { display: flex; flex-direction: column; gap: 2px; }
.mp-title { font-size: 16px; font-weight: 700; color: var(--color-text-primary); }
.mp-subtitle { font-size: 12px; color: var(--color-text-muted); }
.mp-close {
  width: 32px; height: 32px; border-radius: 8px; border: none;
  background: transparent; color: var(--color-text-muted); font-size: 20px;
  cursor: pointer; transition: all 0.15s;
  display: flex; align-items: center; justify-content: center;
}
.mp-close:hover { background: var(--color-bg-secondary); color: var(--color-text-primary); }

.mp-body {
  display: flex; min-height: 480px;
}
.mp-left {
  flex: 0 0 380px; border: 1px solid var(--color-border-light);
  display: flex; flex-direction: column; overflow-y: auto; max-height: 520px;
}
.mp-right {
  flex: 1; display: flex; flex-direction: column; overflow: hidden;
}

.mp-panel { padding: 18px 20px; border: 1px solid var(--color-border-light); }
.mp-panel:last-child { border-bottom: none; flex: 1; }
.mp-panel-title {
  font-size: 12px; font-weight: 700; color: var(--color-text-muted);
  text-transform: uppercase; letter-spacing: 0.04em;
  margin-bottom: 14px; display: flex; align-items: center; gap: 8px;
}
.mp-split-select { width: 128px; margin-left: auto; text-transform: none; letter-spacing: 0; }
.mp-binding-split { display: inline-flex; align-items: center; gap: 3px; flex-shrink: 0; }
.mp-step {
  display: inline-flex; align-items: center; justify-content: center;
  width: 20px; height: 20px; border-radius: 6px;
  background: rgba(124,58,237,0.08); color: var(--color-primary);
  font-size: 11px; font-weight: 800;
}
.mp-count {
  margin-left: auto; padding: 1px 8px; border-radius: 9px;
  background: rgba(124,58,237,0.08); color: var(--color-primary);
  font-size: 11px; font-weight: 700;
}

.mp-field { margin-bottom: 10px; }
.mp-field label {
  display: block; font-size: 11px; font-weight: 600; color: var(--color-text-muted);
  margin-bottom: 4px; text-transform: uppercase; letter-spacing: 0.03em;
}
.mp-field-row { display: flex; gap: 12px; }
.mp-field-row .mp-field { flex: 1; }

/* Binding list */
.mp-binding-list { display: flex; flex-direction: column; gap: 4px; }
.mp-binding-item {
  display: flex; align-items: center; gap: 8px;
  padding: 8px 10px; border-radius: 8px;
  background: var(--color-primary-bg); border: 1px solid rgba(124,58,237,0.08);
  transition: background 0.15s;
}
.mp-binding-item:hover { background: var(--color-primary-bg); }
.mp-binding-main { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 2px; }
.mp-binding-model {
  font-size: 12px; font-weight: 600; color: var(--color-text-primary);
  font-family: var(--font-mono);
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.mp-binding-channel { font-size: 10px; color: var(--color-text-muted); display: flex; align-items: center; gap: 4px; }
.mp-binding-price {
  font-size: 10px; color: var(--color-text-muted); white-space: nowrap;
  font-family: var(--font-mono);
}
.mp-remove-btn {
  width: 22px; height: 22px; border-radius: 6px; border: none;
  background: transparent; color: var(--color-text-muted); font-size: 16px;
  cursor: pointer; transition: all 0.15s;
  display: flex; align-items: center; justify-content: center; flex-shrink: 0;
}
.mp-remove-btn:hover { background: rgba(244,63,94,0.1); color: var(--color-danger); }
.mp-binding-empty {
  padding: 20px; text-align: center; color: var(--color-border); font-size: 12px;
  border: 1px dashed rgba(255,255,255,0.06); border-radius: 8px;
}

/* Model picker */
.mp-model-picker { display: flex; flex-direction: column; flex: 1; min-height: 0; }
.mp-picker-toolbar {
  display: flex; justify-content: space-between; align-items: center;
  margin-bottom: 8px;
}
.mp-picker-info { font-size: 11px; color: var(--color-text-muted); font-weight: 600; }
.mp-mini-btn {
  padding: 2px 10px; border-radius: 5px; font-size: 10px; font-weight: 600;
  border: 1px solid var(--color-border-light); background: transparent;
  color: var(--color-text-muted); cursor: pointer; transition: all 0.15s;
  font-family: var(--font-sans);
}
.mp-mini-btn:hover { border-color: var(--color-border); color: var(--color-text-muted); }

.mp-model-scroll {
  flex: 1; overflow-y: auto; display: flex; flex-direction: column; gap: 4px;
  min-height: 0; max-height: 320px;
}
.mp-model-card {
  display: flex; align-items: center; gap: 10px;
  padding: 10px 12px; border-radius: 8px;
  border: 1px solid var(--color-border-light);
  background: rgba(255,255,255,0.01);
  cursor: pointer; transition: all 0.15s; user-select: none;
}
.mp-model-card:hover { background: var(--color-bg-hover); border-color: var(--color-border-light); }
.mp-model-card.selected {
  background: var(--color-primary-bg); border-color: rgba(124,58,237,0.2);
}
.mp-model-card-check { flex-shrink: 0; }
.mp-model-card-body { flex: 1; min-width: 0; }
.mp-model-card-name {
  font-size: 12.5px; font-weight: 600; color: var(--color-text-primary);
  font-family: var(--font-mono);
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.mp-model-card-upstream,
.ap-model-upstream {
  margin-top: 2px;
  color: var(--color-text-muted);
  font-family: var(--font-mono);
  font-size: 10px;
  line-height: 1.35;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.ap-model-upstream { flex-basis: 100%; }
.mp-model-card-meta {
  display: flex; align-items: center; gap: 10px; margin-top: 3px;
}
.mp-meta-price { font-size: 11px; color: var(--color-text-muted); font-family: var(--font-mono); }
.mp-meta-test {
  font-size: 10px; font-weight: 700; padding: 1px 6px; border-radius: 4px;
  font-family: var(--font-mono);
}
.mp-meta-test.ok { background: rgba(52,211,153,0.1); color: var(--color-success); }
.mp-meta-test.fail { background: rgba(244,63,94,0.1); color: var(--color-danger); }

.mp-add-btn {
  display: flex; align-items: center; justify-content: center; gap: 6px;
  width: 100%; margin-top: 10px; padding: 8px; border-radius: 8px;
  border: 1px dashed rgba(124,58,237,0.2); background: transparent;
  color: var(--color-primary); font-size: 12px; font-weight: 600; cursor: pointer;
  transition: all 0.15s; font-family: var(--font-sans);
}
.mp-add-btn:hover:not(:disabled) { background: var(--color-primary-bg); border-color: rgba(124,58,237,0.2); }
.mp-add-btn:disabled { opacity: 0.3; cursor: not-allowed; }

.mp-footer {
  display: flex; justify-content: space-between; align-items: center;
  padding: 16px 24px; border: 1px solid var(--color-border-light);
}
.mp-footer-info { font-size: 12px; color: var(--color-text-muted); }
.mp-footer-info b { color: var(--color-text-primary); }
.mp-footer-actions { display: flex; gap: 8px; }

/* ── Add Provider / Manual Publish Dialog ── */
.ap-dialog { display: flex; flex-direction: column; gap: 16px; }
.ap-section { display: flex; flex-direction: column; gap: 6px; }
.ap-model-toolbar {
  display: flex; align-items: center; gap: 8px;
  margin: 2px 0 4px;
}
.ap-model-toolbar :deep(.el-input__wrapper) {
  min-height: 36px;
  border-radius: 8px;
  box-shadow: 0 0 0 1px var(--color-border-light) inset;
}
.ap-model-toolbar :deep(.el-input__inner) {
  font-size: 12px;
  font-family: var(--font-mono);
}
.ap-model-list {
  max-height: 300px; overflow-y: auto;
  display: flex; flex-direction: column; gap: 4px;
  border: 1px solid var(--color-border-light); border-radius: 8px;
  padding: 4px;
}
.ap-model-row {
  display: flex; align-items: center; gap: 10px;
  padding: 8px 12px; border-radius: 6px;
  transition: background 0.15s;
}
.ap-model-row:hover { background: var(--color-bg-hover); }
.ap-model-row.selected { background: var(--color-primary-bg); }
.ap-model-row.disabled { opacity: 0.4; }
.ap-model-info { display: flex; align-items: center; gap: 3px 8px; flex: 1; min-width: 0; flex-wrap: wrap; }
.ap-model-name {
  font-size: 12px; font-weight: 600; color: var(--color-text-primary);
  font-family: var(--font-mono);
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.ap-model-price {
  font-size: 11px; color: var(--color-text-muted); white-space: nowrap;
  font-family: var(--font-mono);
}
.ap-model-test { flex-shrink: 0; }
.ap-empty { padding: 24px; text-align: center; color: var(--color-text-muted); font-size: 12px; }
.ap-empty-compact {
  padding: 18px;
  border: 1px dashed var(--color-border-light);
  border-radius: 8px;
}

.group-ratio-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
.group-ratio-item { display: flex; align-items: center; gap: 8px; }
.group-ratio-label {
  font-size: 12px; font-weight: 600; color: var(--color-text-muted); min-width: 70px;
  font-family: var(--font-mono);
}

:deep(.el-switch) { --el-switch-on-color: var(--color-primary); --el-switch-off-color: var(--color-border); }

@media (max-width: 1280px) {
  .discover-list {
    grid-template-columns: 1fr;
  }
}
@media (max-width: 1180px) {
  .view-tabs {
    align-items: flex-start;
    padding-right: 0;
  }
  .view-tab-actions {
    flex-basis: 100%;
    justify-content: flex-start;
    padding: 8px;
    border-top: 1px solid var(--color-border-light);
  }
  .toolbar-search-input {
    flex: 1 1 220px;
  }
}

</style>
