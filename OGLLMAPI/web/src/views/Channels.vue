<template>
  <div class="channels-page">
    <!-- Page Header -->
    <div class="page-header">
      <div>
        <h2>供应商管理</h2>
        <p class="page-desc">管理上游 API 供应商连接，每个供应商可包含多个模型
          <el-tooltip placement="right">
            <template #content>
              <div style="max-width:280px; line-height:1.6">
                <b>三层架构：</b><br/>
                1. <b>供应商</b>：上游 API 连接与密钥<br/>
                2. <b>模型绑定</b>：将供应商模型关联到已发布模型<br/>
                3. <b>已发布模型</b>：对外暴露的名称和售价<br/><br/>
                <b>工作流：</b>添加供应商 → 前往「模型管理」发布并绑定 → 用户即可调用
              </div>
            </template>
            <span style="cursor:help; color: var(--color-primary); margin-left:4px">ⓘ</span>
          </el-tooltip>
        </p>
      </div>
    </div>

    <div class="ch-filter-bar">
      <div class="ch-filter-controls">
        <span class="ch-filter-label">筛选</span>
        <DarkSelect v-model="providerFilter" :options="providerFilterOptions" placeholder="全部连接类型"
          :filterable="false" style="width:140px" />
        <DarkSelect v-model="statusFilter" :options="statusFilterOptions" placeholder="全部状态"
          :filterable="false" style="width:120px" />
      </div>
      <button class="ch-primary-btn" @click="showAdd">+ 添加供应商</button>
    </div>

    <!-- Table Card -->
    <div class="table-card">
      <div v-if="loading && !channels.length" class="ch-table-skeleton" aria-busy="true" aria-label="正在加载供应商列表">
        <div class="ch-skeleton-head">
          <span v-for="col in 6" :key="col" class="ch-skeleton-bar"></span>
        </div>
        <div v-for="row in 6" :key="row" class="ch-skeleton-row">
          <span class="ch-skeleton-name">
            <span class="ch-skeleton-dot"></span>
            <span class="ch-skeleton-lines">
              <span class="ch-skeleton-bar" style="width:58%"></span>
              <span class="ch-skeleton-bar ch-skeleton-bar--sm" style="width:80%"></span>
            </span>
          </span>
          <span class="ch-skeleton-bar" style="width:56%"></span>
          <span class="ch-skeleton-bar" style="width:44%"></span>
          <span class="ch-skeleton-bar" style="width:40%"></span>
          <span class="ch-skeleton-bar" style="width:36%"></span>
          <span class="ch-skeleton-bar" style="width:68%"></span>
        </div>
      </div>
      <!-- Native Table -->
      <div v-else v-loading="loading">
        <table class="data-table ch-channels-table">
          <colgroup>
            <col class="ch-col-supplier" />
            <col class="ch-col-balance" />
            <col class="ch-col-models" />
            <col class="ch-col-priority" />
            <col class="ch-col-enabled" />
            <col class="ch-col-actions" />
          </colgroup>
          <thead>
            <tr>
              <th>供应商名称</th>
              <th class="center">账户余额</th>
              <th class="center">模型</th>
              <th class="center">优先级</th>
              <th class="center">启用</th>
              <th class="center">操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in pagedChannels" :key="row.id" class="data-row">
              <td>
                <div style="display:flex; align-items:center; gap:10px">
                  <span class="status-dot-sm" :class="row.status" role="img"
                    :aria-label="`连通状态：${statusLabel(row.status)}`"
                    :title="`连通状态：${statusLabel(row.status)}`"></span>
                  <div style="min-width:0">
                    <div class="ch-channel-name-line">
                      <span class="cell-name">{{ row.name }}</span>
                      <span class="provider-tag" :style="providerStyle(row.provider)">{{ providerLabel(row.provider) }}</span>
                    </div>
                    <div class="cell-sub ch-channel-meta">
                      <span class="ch-base-url">{{ row.base_url }}</span>
                    </div>
                  </div>
                </div>
              </td>
              <td class="center">
                <div class="ch-balance-cell">
                  <template v-if="isSelfHostedBalance(row)">
                    <div class="cell-mono">不适用（自建资源）</div>
                    <div class="cell-sub">不进行余额同步或路由限制</div>
                  </template>
                  <template v-else-if="row.balance_monitoring_mode === 'disabled'">
                    <div class="cell-mono">未监控</div>
                    <div class="cell-sub">未启用上游账户余额管理</div>
                  </template>
                  <template v-else>
                    <el-tooltip v-if="hasBalanceBreakdown(row)" placement="top" :show-after="200">
                      <template #content>
                        <div class="ch-balance-breakdown-tooltip">
                          <div v-for="item in formatBalanceBreakdown(row)" :key="item.key">
                            {{ item.label }}：{{ item.value }} 积分
                          </div>
                        </div>
                      </template>
                      <div class="cell-mono ch-balance-summary" tabindex="0" :aria-label="balanceBreakdownAriaLabel(row)">
                        {{ formatBalance(row) }}
                      </div>
                    </el-tooltip>
                    <div v-else class="cell-mono">{{ formatBalance(row) }}</div>
                    <div class="cell-sub">{{ balanceSourceLabel(row) }} · {{ balanceUpdatedLabel(row) }}</div>
                    <div class="ch-balance-meta">
                      <span class="ch-balance-state" :class="row.balance_status || 'unknown'">{{ balanceStatusLabel(row.balance_status) }}</span>
                      <span class="ch-balance-freshness" :class="row.balance_freshness_status || 'unknown'">{{ freshnessLabel(row.balance_freshness_status) }}</span>
                      <button v-if="row.balance_monitoring_mode === 'api_sync'" class="btn-action ch-balance-refresh"
                        :disabled="refreshingBalanceId === row.id" @click="handleBalanceRefresh(row)">
                        {{ refreshingBalanceId === row.id ? '刷新中' : '刷新' }}
                      </button>
                    </div>
                    <div v-if="row.balance_sync_error" class="ch-balance-error" :title="row.balance_sync_error">上次同步失败</div>
                  </template>
                </div>
              </td>
              <td class="center"><span class="ch-model-count">{{ row.models?.length || 0 }}</span></td>
              <td class="center">
                <span class="cell-mono">{{ row.priority }}</span>
              </td>
              <td class="center">
                <el-switch v-model="row.is_active" @change="handleToggle(row)" size="small" />
              </td>
              <td>
                <div class="ch-row-actions">
                  <button class="btn-action" @click="handleTest(row)" :disabled="row._testing">
                    {{ row._testing ? '...' : '测试' }}
                  </button>
                  <button class="btn-action" @click="showModels(row)">模型</button>
                  <button class="btn-action" @click="showEdit(row)">编辑</button>
                  <button class="btn-action danger" @click="handleDelete(row)">删除</button>
                </div>
              </td>
            </tr>
            <tr v-if="!channels.length && !loading">
              <td colspan="6" class="table-empty">暂无供应商数据</td>
            </tr>
          </tbody>
        </table>
      </div>
      <div v-if="channels.length > channelPageSize" class="table-pagination ch-table-pagination">
        <el-pagination
          v-model:current-page="channelPage"
          :page-size="channelPageSize"
          :total="channels.length"
          :pager-count="7"
          layout="total, prev, pager, next"
          small
        />
      </div>
    </div>

    <!-- Add/Edit Dialog -->
    <el-dialog v-model="dialogVisible" :title="editing ? '编辑供应商' : '添加供应商'" width="720px" destroy-on-close>
      <el-form :model="form" label-width="80px" label-position="top">
        <div class="ch-channel-form-grid">
          <el-form-item label="供应商名称"><el-input v-model="form.name" placeholder="如: OpenAI官方" /></el-form-item>
          <el-form-item>
            <template #label>
              <span class="ch-form-label-title">
                连接类型
                <el-tooltip placement="top" popper-class="ch-connection-type-tooltip">
                  <template #content>
                    <div class="ch-connection-type-help">
                      <p>连接类型不是模型用途；它决定平台用哪套协议连接上游账号。</p>
                      <p>先看供应商接口文档：请求路径、鉴权、响应格式像 OpenAI 就选 OpenAI 兼容。</p>
                      <p>{{ connectionTypeGuidance(form.provider) }}</p>
                    </div>
                  </template>
                  <span class="ch-form-label-tooltip" tabindex="0" role="img" aria-label="连接类型说明">ⓘ</span>
                </el-tooltip>
              </span>
            </template>
            <DarkSelect class="ch-adapter-select" v-model="form.provider" :options="supplierAdapterOptions" :filterable="false" />
          </el-form-item>
        </div>
        <div class="ch-channel-form-grid">
          <el-form-item label="API 地址">
            <el-input v-model="form.base_url" placeholder="https://api.openai.com/v1" />
          </el-form-item>
          <el-form-item label="API Key">
            <el-input v-model="form.api_key" type="password" show-password placeholder="上游 API 密钥" />
          </el-form-item>
        </div>
        <div class="ch-channel-form-grid">
          <el-form-item label="优先级">
            <el-input-number v-model="form.priority" :min="0" :max="100" style="width:100%" />
          </el-form-item>
        </div>

        <el-divider content-position="left">账户余额监控</el-divider>
        <div class="ch-balance-config">
          <div style="display:grid; grid-template-columns:1fr 1fr; gap:0 20px">
            <el-form-item label="账户类型">
              <DarkSelect v-model="form.balance_account_type" :options="balanceAccountTypeOptions" :filterable="false" />
            </el-form-item>
            <el-form-item v-if="form.balance_account_type !== 'self_hosted'" label="余额维护方式">
              <DarkSelect v-model="form.balance_monitoring_mode" :options="availableBalanceMonitoringModeOptions" :filterable="false" />
            </el-form-item>
          </div>

          <div v-if="form.balance_account_type === 'self_hosted'" class="ch-balance-config-hint">
            自建资源不使用上游账户余额。系统不会请求余额接口，也不会因余额状态停止该渠道路由；请通过连通性、并发和资源监控管理该渠道。
          </div>

          <div v-else-if="form.balance_monitoring_mode === 'disabled'" class="ch-balance-config-hint">
            未启用余额监控。该渠道可正常路由，但平台不会读取、维护或依据上游账户余额做风险控制。
          </div>

          <template v-else>
            <div style="display:grid; grid-template-columns:1fr 1fr; gap:0 20px">
              <el-form-item :label="form.balance_monitoring_mode === 'api_sync' ? '最近官方余额' : '人工确认余额'">
                <el-input-number v-model="form.reported_balance" :precision="isCurrencyBalanceUnit(form.balance_unit) ? 2 : 6" :min="0" style="width:100%"
                  :disabled="form.balance_monitoring_mode === 'api_sync'" />
              </el-form-item>
              <el-form-item label="余额单位">
                <el-input v-model="form.balance_unit" placeholder="如：CNY、USD、积分、次数额度" />
              </el-form-item>
              <el-form-item label="低余额提醒阈值">
                <el-input-number v-model="form.low_balance_threshold" :precision="6" :min="0" style="width:100%" />
              </el-form-item>
              <el-form-item v-if="form.balance_monitoring_mode === 'api_sync'" label="同步间隔（分钟）">
                <el-input-number v-model="balanceSyncIntervalMinutes" :min="5" :max="1440" style="width:100%" />
              </el-form-item>
              <template v-if="form.balance_monitoring_mode === 'api_sync' && isDmxBalanceChannel">
                <el-form-item label="DMX 系统令牌">
                  <el-input v-model="form.dmx_system_token" type="password" show-password
                    :placeholder="dmxCredentialsConfigured ? '已保存；留空保持不变，填写新令牌才覆盖' : 'DMX 工作台 → 个人设置 → 更多选项 → 系统令牌'" />
                </el-form-item>
                <el-form-item label="DMX 用户 ID">
                  <el-input v-model="form.dmx_user_id"
                    :placeholder="dmxCredentialsConfigured ? '已保存；留空保持不变，填写新用户 ID 才覆盖' : 'DMX 工作台 → 个人设置中的用户 ID'" />
                </el-form-item>
                <div v-if="editing" class="ch-dmx-balance-sync-action">
                  <div class="ch-dmx-balance-sync-copy">
                    <strong>DMX 余额同步</strong>
                    <span v-if="dmxCredentialsConfigured">凭证已保存，留空保持不变；后台会按设定周期同步，余额耗尽时自动跳过该渠道。</span>
                    <span v-else>请填写系统令牌和用户 ID；保存后后台会按设定周期同步官方余额。</span>
                  </div>
                  <el-button class="ch-dmx-balance-sync-button" plain type="primary" :loading="refreshingBalanceId === editingId" :disabled="saving" @click="handleEditingBalanceRefresh">
                    {{ refreshingBalanceId === editingId ? '同步中...' : '保存并立即同步官方余额' }}
                  </el-button>
                </div>
              </template>
              <el-form-item v-if="!isDmxBalanceChannel" style="grid-column:span 2">
                <div class="ch-balance-config-hint">
                  低于提醒阈值时标记为待关注；余额耗尽后会自动跳过该渠道，余额恢复并同步后会自动重新参与路由。
                </div>
              </el-form-item>
            </div>
            <div v-if="form.balance_monitoring_mode === 'api_sync' && !canCurrentChannelSyncBalance" class="ch-balance-config-warning">
              当前渠道尚未接入经过验证的官方余额接口，请改用“人工维护”或“不监控”。目前不会根据通用 URL 猜测余额接口。
            </div>
            <div v-else-if="form.balance_monitoring_mode === 'api_sync' && !isDmxBalanceChannel" class="ch-balance-config-hint">
              后台按设定周期同步官方余额；页面读取最近一次成功结果。同步失败会保留旧余额并标记失败，超过合理时间未成功同步会标记为数据过期。
              <template v-if="isViduBalanceChannel">Vidu 使用当前渠道的 API Key 查询剩余积分；积分仅用于余额监控，不会自动折算成人民币成本。</template>
            </div>
            <div v-else class="ch-balance-config-hint">
              人工维护的余额按填写的原始单位保存，例如“积分”或“USD”。平台不会把积分自动换算成人民币；人民币折算成本请在渠道模型成本中配置。
            </div>
          </template>
        </div>

        <el-divider content-position="left">并发与超时</el-divider>
        <div style="display:grid; grid-template-columns:1fr 1fr; gap:0 20px">
          <el-form-item label="最大并发（0=不限制）">
            <el-input-number v-model="form.max_concurrency" :min="0" :max="9999" style="width:100%" />
          </el-form-item>
          <el-form-item label="上游请求超时（秒）">
            <el-input-number v-model="form.timeout_seconds" :min="5" :max="600" style="width:100%" />
          </el-form-item>
        </div>
        <div class="ch-form-hint ch-form-section-hint">
          最大并发限制的是同时向该供应商发出的请求数，不是视频生成中的任务数量。普通请求超过超时时间未响应会判为超时；视频等异步媒体任务使用更宽松的内部等待时间，不会因这里设为 30 秒而中断已提交任务。
        </div>

        <el-divider content-position="left">故障隔离与自动切换</el-divider>
        <div style="display:grid; grid-template-columns:1fr 1fr; gap:0 20px">
          <el-form-item label="连续失败次数（立即隔离）">
            <el-input-number v-model="form.max_failures" :min="1" :max="100" style="width:100%" />
          </el-form-item>
          <el-form-item label="失败率阈值（0.50=50%）">
            <el-input-number v-model="form.error_rate_threshold" :min="0.05" :max="1" :step="0.05" :precision="2" style="width:100%" />
          </el-form-item>
          <el-form-item label="恢复等待时间（秒）">
            <el-input-number v-model="form.cooldown_seconds" :min="30" :max="86400" :step="60" style="width:100%" />
          </el-form-item>
        </div>
        <div class="ch-form-hint ch-form-section-hint">
          单次请求失败时，会按已发布模型的绑定优先级尝试下一个渠道；本项用于隔离持续异常渠道，让后续请求直接从可用备用渠道开始。连续失败达到次数会立即隔离；系统每 2 分钟还会统计近 5 分钟调用，累计至少 5 次后，失败率达到阈值也会隔离。达到恢复等待时间后自动恢复，健康探测成功时也可提前恢复。
        </div>

      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" @click="handleSave" :loading="saving">保存</el-button>
      </template>
    </el-dialog>

    <!-- Models Dialog -->
    <el-dialog v-model="modelsVisible" :title="`${currentChannel?.name} - 模型管理`" width="1040px" destroy-on-close>
      <!-- 已确认支持标准 GET /v1/models 的兼容渠道可按需校验并浏览目录。 -->
      <div class="ch-models-toolbar">
        <div class="ch-models-toolbar-actions">
          <DarkSelect
            v-model="channelModelPublishFilter"
            class="ch-model-publish-filter"
            :options="channelModelPublishFilterOptions"
            :filterable="false"
            aria-label="筛选发布状态"
          />
          <el-input
            v-model="channelModelSearch"
            class="ch-model-search"
            clearable
            placeholder="搜索上游模型 ID"
            aria-label="搜索上游模型 ID"
          />
          <template v-if="supportsModelAutoSync(currentChannel?.provider, currentChannel?.model_catalog_enabled)">
            <el-tooltip placement="top" :show-after="200">
              <template #content>
                该模型接入仅适用于提供标准 <code>GET /v1/models</code> 的兼容渠道。仅浏览上游目录，不会自动导入。
              </template>
              <button class="btn-action"
                :disabled="catalogPreviewLoading"
                @click="handlePreviewUpstreamCatalog">
                {{ catalogPreviewLoading ? '读取中...' : '浏览上游目录' }}
              </button>
            </el-tooltip>
            <el-tooltip placement="top" :show-after="200">
              <template #content>
                用于校验已纳入目录管理的模型是否仍存在；不会自动导入上游新模型。
              </template>
              <button class="btn-action"
                @click="handleSyncNow" :disabled="syncing">
                {{ syncing ? '校验中...' : '立即校验' }}
              </button>
            </el-tooltip>
          </template>
          <button class="btn-action" style="color: var(--color-primary); border-color:rgba(124,58,237,0.3)"
            @click="startAddModel">
            + 手动添加
          </button>
        </div>
      </div>

      <div class="ch-models-scope-hint">
        此处维护渠道 SKU、平台能力、上游实现方式与渠道成本。未设置发布模型展示名称时，渠道 SKU 即为默认对外模型名称；用户售价与正式发布绑定统一在「模型管理 → 已发布模型」中维护。“建议聚合名”仅辅助智能发现分组，不会改变请求、成本或路由。自动发现的模型不代表已验证可调用或已确认成本。
      </div>

      <!-- Model list table -->
      <div class="ch-models-table-wrap">
      <table class="data-table ch-models-table">
        <thead>
          <tr>
            <th :style="{ width: supportsModelAutoSync(currentChannel?.provider, currentChannel?.model_catalog_enabled) ? '22%' : '26%' }">
              <el-tooltip content="已发布且设置了展示名称时，显示发布模型的展示名称；其他情况均显示渠道 SKU。上游真实模型名和内部调用标识仅在悬停说明中保留。" placement="top">
                <span style="cursor:help">对外展示名称 <span style="opacity:0.5">ⓘ</span></span>
              </el-tooltip>
            </th>
            <th v-if="supportsModelAutoSync(currentChannel?.provider, currentChannel?.model_catalog_enabled)" class="center" style="width:14%">
              <el-tooltip placement="top" :show-after="200">
                <template #content>
                  <div class="ch-model-status-tooltip">
                    <b>目录状态说明</b><br />
                    目录已发现：最近同步在上游目录中找到；待核对：连续缺失 1–2 次，暂不影响路由；已隔离：连续缺失 3 次或手工隔离，当前渠道不再路由；手工维护：不参与自动目录核对。
                  </div>
                </template>
                <span style="cursor:help">目录状态 <span style="opacity:0.5">ⓘ</span></span>
              </el-tooltip>
            </th>
            <th class="center" :style="{ width: supportsModelAutoSync(currentChannel?.provider, currentChannel?.model_catalog_enabled) ? '12%' : '14%' }">
              <el-tooltip content="发布表示是否已对用户开放；调用测试表示该 SKU 最近一次真实探测结果。" placement="top" :show-after="200">
                <span style="cursor:help">发布 / 调用测试 <span style="opacity:0.5">ⓘ</span></span>
              </el-tooltip>
            </th>
            <th class="center" :style="{ width: supportsModelAutoSync(currentChannel?.provider, currentChannel?.model_catalog_enabled) ? '16%' : '22%' }">
              <el-tooltip content="仅标记为“人工已确认”的渠道成本可视为当前结算依据；“同步参考”仅供核对，发布前需人工确认。对外售价在「模型管理」中单独设置。" placement="top">
                <span style="cursor:help">渠道成本 <span style="opacity:0.5">ⓘ</span></span>
              </el-tooltip>
            </th>
            <th class="center" :style="{ width: supportsModelAutoSync(currentChannel?.provider, currentChannel?.model_catalog_enabled) ? '20%' : '22%' }">平台能力 / 上游实现方式</th>
            <th class="center" style="width:16%">操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="m in pagedChannelModels" :key="m.id" class="data-row">
            <td>
              <el-tooltip :content="channelModelDisplayTooltip(m)" placement="top" :show-after="300">
                <span class="ch-truncate ch-public-model-name">{{ channelModelDisplayName(m) }}</span>
              </el-tooltip>
              <el-tooltip v-if="!m.is_active" content="该渠道模型映射当前不参与路由；不会影响同一对外模型的其他渠道。" placement="top" :show-after="300">
                <span class="ch-model-inactive">已停用</span>
              </el-tooltip>
            </td>
            <td v-if="supportsModelAutoSync(currentChannel?.provider, currentChannel?.model_catalog_enabled)" class="center">
              <el-tooltip :content="availabilityStatusHint(m)" placement="top" :show-after="250">
                <div class="ch-availability-cell">
                  <span class="ch-availability-badge" :class="`is-${availabilityStatusMeta(m).tone}`">
                    {{ availabilityStatusMeta(m).label }}
                  </span>
                  <span v-if="availabilityStatusMeta(m).detail" class="ch-availability-detail">
                    {{ availabilityStatusMeta(m).detail }}
                  </span>
                </div>
              </el-tooltip>
            </td>
            <td class="center">
              <div class="ch-publish-test-cell">
                <el-tooltip v-if="m.bound_to" content="已在「模型管理 → 已发布模型」中完成绑定；对外模型名称请到该页面查看和修改。" placement="top" :show-after="300">
                  <span class="status-badge active" style="font-size:11px; padding:2px 8px; display:inline-block">
                    <span class="dot"></span>已发布
                  </span>
                </el-tooltip>
                <el-tooltip v-else content="请到「模型管理 → 已发布模型」创建对外模型并绑定此渠道模型。" placement="top" :show-after="300">
                  <span style="font-size:11px; color: var(--color-text-muted)">未发布</span>
                </el-tooltip>
                <el-tooltip :content="skuTestStatusHint(m)" placement="top" :show-after="250">
                  <span class="ch-sku-test-badge" :class="`is-${skuTestStatusMeta(m).tone}`">
                    {{ skuTestStatusMeta(m).label }}
                  </span>
                </el-tooltip>
              </div>
            </td>
            <td class="center">
              <div class="ch-model-cost">
                <span class="cell-mono">{{ modelCostLabel(m) }}</span>
                <el-tooltip :content="channelCostSourceHint(m.price_source)" placement="top" :show-after="250">
                  <span class="ch-cost-source" :class="`is-${channelCostSourceMeta(m.price_source).tone}`">
                    {{ channelCostSourceMeta(m.price_source).label }}
                  </span>
                </el-tooltip>
              </div>
            </td>
            <td class="center">
              <span class="cell-mono ch-truncate" style="font-size:11px; display:inline-block; max-width:100%">
                {{ capabilityTypeLabel(m.endpoint_type) }}<br />{{ m.protocol_profile ? protocolProfileLabel(m.protocol_profile) : endpointTypeLabel(m.endpoint_type) }}
              </span>
            </td>
            <td class="center">
              <div class="ch-model-actions">
                <button class="btn-action" style="padding:3px 6px; font-size:11px"
                  :disabled="testingModelSkuId === m.id"
                  @click="handleTestChannelModel(m)">
                  {{ testingModelSkuId === m.id ? '测试中' : '调用测试' }}
                </button>
                <button class="btn-action" style="padding:3px 6px; font-size:11px"
                  @click="showEditModel(m)">编辑</button>
                <template v-if="supportsModelAutoSync(currentChannel?.provider, currentChannel?.model_catalog_enabled)">
                  <button class="btn-action" style="padding:3px 6px; font-size:11px"
                    :class="m.availability_status === 'isolated' ? '' : 'danger'"
                    :disabled="availabilityUpdatingId === m.id"
                    @click="handleAvailabilityAction(m, m.availability_status === 'isolated' ? 'restore' : 'isolate')">
                    {{ m.availability_status === 'isolated' ? '恢复' : '隔离' }}
                  </button>
                  <el-tooltip
                    :content="m.availability_tracking ? '改为手工维护后，不再因上游通用模型目录缺失而自动隔离。' : '重新纳入上游模型目录核对；不会自动发布或变更成本。'"
                    placement="top"
                    :show-after="200"
                  >
                  <button class="btn-action" style="padding:3px 6px; font-size:11px"
                    :disabled="availabilityUpdatingId === m.id"
                    @click="handleAvailabilityAction(m, m.availability_tracking ? 'manual' : 'track')">
                    {{ m.availability_tracking ? '手工维护' : '纳入目录' }}
                  </button>
                  </el-tooltip>
                </template>
                <button class="btn-action danger" style="padding:3px 6px; font-size:11px"
                  @click="handleDeleteModel(m)">删除</button>
              </div>
            </td>
          </tr>
          <tr v-if="!filteredChannelModels.length">
            <td :colspan="supportsModelAutoSync(currentChannel?.provider, currentChannel?.model_catalog_enabled) ? 6 : 5" class="table-empty">
              {{ channelModelSearch ? '未找到匹配的上游模型 ID' : (supportsModelAutoSync(currentChannel?.provider, currentChannel?.model_catalog_enabled) ? '暂无模型，请浏览上游目录后按需导入，或手动添加' : '暂无模型，请手动添加') }}
            </td>
          </tr>
        </tbody>
      </table>
      </div>

      <div v-if="channelModelsWithBindings.length" class="ch-models-footer">
        <span>
          <template v-if="channelModelSearch || channelModelPublishFilter">显示 {{ filteredChannelModels.length }} / </template>
          共 {{ channelModelsWithBindings.length }} 个模型
          · {{ channelModelsWithBindings.filter(m => m.bound_to).length }} 个已发布
        </span>
        <el-pagination
          v-if="filteredChannelModels.length > channelModelPageSize"
          v-model:current-page="channelModelPage"
          :page-size="channelModelPageSize"
          :total="filteredChannelModels.length"
          :pager-count="5"
          layout="prev, pager, next"
          small
        />
      </div>
    </el-dialog>

    <!-- 上游模型目录预览：只读浏览，管理员明确勾选后才会导入。 -->
    <el-dialog v-model="catalogPreviewVisible" title="浏览上游模型目录" width="760px" append-to-body destroy-on-close>
      <div class="ch-catalog-intro">
        <strong>仅浏览，不会自动导入。</strong>
        请选择确实需要接入、且已在上游文档中核实可用的模型；导入后仍需确认上游适配方式和实际渠道成本，才可绑定并发布。
      </div>

      <div v-if="catalogPreview" class="ch-catalog-stats">
        <span>上游目录 <b>{{ catalogPreview.upstream_total || 0 }}</b></span>
        <span>已录入 <b>{{ catalogPreview.recorded_total || 0 }}</b></span>
        <span>待选择 <b>{{ catalogPreview.candidate_total || 0 }}</b></span>
        <span>已纳入校验 <b>{{ catalogPreview.tracked_total || 0 }}</b></span>
      </div>

      <div v-if="catalogPreview?.truncated" class="ch-catalog-warning">
        上游未录入模型超过 2,000 个，当前仅展示前 2,000 个候选项；请按模型 ID 搜索并分批导入。
      </div>

      <div class="ch-catalog-tools">
        <el-input
          v-model="catalogPreviewSearch"
          clearable
          placeholder="搜索上游模型 ID"
          aria-label="搜索上游目录模型 ID"
        />
        <span class="ch-catalog-selected">已选 {{ catalogPreviewSelected.length }} / 最多 100</span>
      </div>

      <div class="ch-catalog-list">
        <el-checkbox-group v-model="catalogPreviewSelected" class="ch-catalog-checkboxes">
          <el-checkbox
            v-for="modelId in pagedCatalogCandidates"
            :key="modelId"
            :label="modelId"
            :disabled="!catalogPreviewSelected.includes(modelId) && catalogPreviewSelected.length >= 100"
          >
            <code>{{ modelId }}</code>
          </el-checkbox>
        </el-checkbox-group>
        <div v-if="!filteredCatalogCandidates.length" class="ch-catalog-empty">
          {{ catalogPreviewSearch ? '没有匹配的上游模型 ID' : '上游目录中的模型都已录入' }}
        </div>
      </div>

      <div v-if="filteredCatalogCandidates.length > catalogPreviewPageSize" class="ch-catalog-pagination">
        <span>显示 {{ pagedCatalogCandidates.length }} / {{ filteredCatalogCandidates.length }}</span>
        <el-pagination
          v-model:current-page="catalogPreviewPage"
          :page-size="catalogPreviewPageSize"
          :total="filteredCatalogCandidates.length"
          :pager-count="5"
          layout="prev, pager, next"
          small
        />
      </div>

      <template #footer>
        <span class="ch-catalog-footer-note">导入不会创建对外模型、不会设置售价，也不会自动参与路由。</span>
        <button class="btn-action" @click="catalogPreviewVisible = false">取消</button>
        <button class="btn-action ch-catalog-import-btn" :disabled="!catalogPreviewSelected.length || catalogPreviewImporting"
          @click="handleImportCatalogModels">
          {{ catalogPreviewImporting ? '导入中...' : `导入已选 ${catalogPreviewSelected.length} 个` }}
        </button>
      </template>
    </el-dialog>

    <!-- Add Model Dialog -->
    <el-dialog v-model="addModelVisible" :title="editingModel ? '编辑渠道 SKU' : '添加渠道 SKU'" width="520px" destroy-on-close>
      <el-form label-position="top">
        <el-form-item label="渠道 SKU（默认对外模型名称）">
          <el-input v-model="newModel.model_name" placeholder="如 viduq3-pro-text2video-540p" />
          <div class="ch-form-hint">用于识别一条渠道模型映射，也是在未设置发布模型展示名称时的默认对外名称。一个 SKU 可对应一组固定规格，也可以是不带规格的普通模型。</div>
        </el-form-item>
        <el-form-item label="上游真实模型名（发送给供应商）">
          <el-input v-model="newModel.upstream_model" placeholder="如 gpt-4o" />
          <div class="ch-form-hint">这是平台路由到该渠道后实际提交给上游的模型标识。对外模型名请在「模型管理 → 已发布模型」中创建并绑定，不在这里重复设置。</div>
        </el-form-item>
        <el-form-item label="建议聚合名（可选）">
          <el-input v-model="newModel.public_model_key" placeholder="如 text2video-540p" maxlength="100" show-word-limit />
          <div class="ch-form-hint">仅用于“智能发现”把不同渠道的兼容 SKU 放入同一候选组；不会改变此 SKU 的默认对外名称、上游请求、成本、售价或已发布绑定。</div>
        </el-form-item>
        <el-form-item label="平台能力">
          <DarkSelect v-if="availableCapabilityOptions.length > 1"
            v-model="newModel.endpoint_type" :options="availableCapabilityOptions" :filterable="false" />
          <div v-else class="ch-profile-readonly ch-auto-choice">
            <span>{{ capabilityReadonlyLabel }}</span>
            <small>当前渠道自动匹配</small>
          </div>
          <div class="ch-form-hint">按该 SKU 对用户提供的能力确认，例如对话、向量、图片生成或图片/视频异步任务；当前连接类型只有一种能力时系统会自动锁定。</div>
        </el-form-item>
        <el-form-item label="平台调用接口">
          <div class="ch-profile-readonly ch-user-entry">
            <span>POST</span>
            <code>{{ platformEndpointPath(newModel.endpoint_type) }}</code>
          </div>
          <div class="ch-form-hint">由平台能力自动确定。用户始终调用平台接口，不直接调用供应商地址。</div>
        </el-form-item>
        <el-form-item v-if="availableProtocolProfileOptions.length" label="上游实现方式">
          <DarkSelect v-if="availableProtocolProfileOptions.length > 1"
            v-model="newModel.protocol_profile" :options="availableProtocolProfileOptions" :filterable="false" />
          <div v-else class="ch-profile-readonly ch-auto-choice">
            <span>{{ protocolProfileReadonlyLabel }}</span>
            <small>已自动选择</small>
          </div>
          <div class="ch-form-hint">按供应商文档确认已适配的实现方式，例如 DMX 转发 Vidu 文生视频、Vidu 原厂图生视频；平台据此转换请求并解析任务结果。</div>
        </el-form-item>
        <div class="ch-adapter-guide" :class="`is-${adapterGuide.state}`">
          <span class="ch-adapter-guide-title">{{ adapterGuide.title }}</span>
          <span>{{ adapterGuide.description }}</span>
        </div>
        <template v-if="skuSpecification">
          <div class="ch-sku-config">
            <div class="ch-sku-config-title">SKU 固定规格</div>
            <el-form-item label="固定清晰度" required>
              <DarkSelect v-model="newModel.sku_resolution" :options="skuResolutionOptions" :filterable="false" />
              <div class="ch-form-hint">用户 API 不能覆盖此值；系统会始终按该规格提交给上游。若传入冲突值，接口会返回 400。</div>
            </el-form-item>
            <template v-if="skuSpecification.duration">
              <div class="ch-sku-config-title is-subtitle">用户可选时长（秒）</div>
              <div class="ch-sku-duration-grid">
                <el-form-item label="最短"><el-input-number v-model="newModel.duration_min" :min="skuSpecification.duration.min" :max="skuSpecification.duration.max" :precision="0" style="width:100%" /></el-form-item>
                <el-form-item label="最长"><el-input-number v-model="newModel.duration_max" :min="skuSpecification.duration.min" :max="skuSpecification.duration.max" :precision="0" style="width:100%" /></el-form-item>
                <el-form-item label="默认"><el-input-number v-model="newModel.duration_default" :min="skuSpecification.duration.min" :max="skuSpecification.duration.max" :precision="0" style="width:100%" /></el-form-item>
              </div>
              <div class="ch-form-hint">{{ skuSpecification.specificationHint }}</div>
            </template>
            <div v-else class="ch-form-hint">{{ skuSpecification.specificationHint }}</div>
          </div>
        </template>
        <el-form-item label="成本单位">
          <DarkSelect v-model="newModel.pricing_mode" :options="pricingModeOptions" :filterable="false" />
        </el-form-item>
        <div v-if="newModel.pricing_mode === 'token'" style="display:grid; grid-template-columns:1fr 1fr; gap:0 16px">
          <el-form-item label="输入价格 (¥/1M)">
            <el-input-number v-model="newModel.input_price" :min="0" :precision="2" style="width:100%" />
          </el-form-item>
          <el-form-item label="输出价格 (¥/1M)">
            <el-input-number v-model="newModel.output_price" :min="0" :precision="2" style="width:100%" />
          </el-form-item>
          <el-form-item label="缓存创建价格 (¥/1M)">
            <el-input-number v-model="newModel.cache_creation_price" :min="0" :precision="4" style="width:100%" />
            <div class="ch-form-hint">可选；仅上游按缓存创建 Token 计费时填写。</div>
          </el-form-item>
          <el-form-item label="缓存命中价格 (¥/1M)">
            <el-input-number v-model="newModel.cache_read_price" :min="0" :precision="4" style="width:100%" />
            <div class="ch-form-hint">可选；仅上游按缓存命中 Token 计费时填写。</div>
          </el-form-item>
          <div class="ch-form-hint" style="grid-column:1 / -1; margin-top:-8px">
            未填写表示尚未确认精确缓存费率；上游返回缓存 Token 时会保留兼容的比例估算，请优先填写官方或合同费率。
          </div>
        </div>
        <el-form-item v-else-if="newModel.pricing_mode === 'request'" label="实际渠道成本 (¥/次)">
          <el-input-number v-model="newModel.price_per_request" :min="0" :precision="4" style="width:100%" />
        </el-form-item>
        <el-form-item v-else label="实际渠道成本 (¥/秒)">
          <el-input-number v-model="newModel.price_per_second" :min="0" :precision="4" style="width:100%" />
        </el-form-item>
        <div class="ch-model-cost-confirm-note">
          <strong>保存即标记为“人工已确认”</strong>：请按合同折扣、币种、计费单位及媒体规格核对后填写。Vidu 的积分费率请先按实际采购兑换价换算为人民币成本；该成本用于实际路由后的成本核算，对外用户售价仍在「模型管理 → 已发布模型」中单独设置。
        </div>
      </el-form>
      <template #footer>
        <button class="btn-action" @click="addModelVisible = false">取消</button>
        <button class="btn-action" style="color: var(--color-primary); border-color:rgba(124,58,237,0.3)"
          @click="handleAddModel" :disabled="addingModel">
          {{ addingModel ? (editingModel ? '保存中...' : '添加中...') : (editingModel ? '保存' : '添加') }}
        </button>
      </template>
    </el-dialog>

  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import DarkSelect from '../components/DarkSelect.vue'
import {
  getChannels, createChannel, updateChannel, deleteChannel, testChannel, syncChannel,
  previewChannelModelCatalog, importChannelModelsFromCatalog,
  addChannelModels, updateChannelModel, updateChannelModelAvailability, deleteChannelModel, getChannelModelsWithBindings,
  resetChannelStatus, getChannelBalance, smartTest
} from '../api'
import { formatServerDateTime } from '../utils/datetime'
import {
  supplierAdapterOptions,
  normalizeProviderAdapter,
  adapterLabel,
  connectionTypeGuidance,
  adapterGuidance,
  capabilityLabel,
  endpointLabel,
  platformEndpointPath,
  getCapabilityOptions,
  getEndpointOptions,
  getProtocolProfileOptions,
  getDefaultProtocolProfile,
  getSkuSpecification,
  protocolProfileLabel as adapterProtocolProfileLabel,
  supportsModelAutoSync,
} from '../utils/adapter-profiles'
import {
  channelCostLabel,
  defaultChannelPricingMode,
  editableChannelPricingMode,
  normalizeChannelPricingMode,
} from '../utils/channel-model-costs'

const providerColors = {
  openai: '#7c3aed', anthropic: '#7c3aed', gemini: '#7c3aed',
  vidu: '#7c3aed', kling: '#7c3aed', custom: '#94a3b8'
}

function providerStyle(provider) {
  const c = providerColors[normalizeProviderAdapter(provider)] || '#6b7280'
  return {
    background: `${c}18`,
    color: c,
  }
}

function providerLabel(provider) {
  return adapterLabel(provider)
}

const pricingModeOptions = [
  { value: 'token', label: '按 Token' },
  { value: 'request', label: '按次' },
  { value: 'second', label: '按秒' },
]

const rawChannels = ref([])
const providerFilter = ref('')
const statusFilter = ref('')
const channelPageSize = 10
const channelModelPageSize = 10
const channelPage = ref(1)
const channelModelPage = ref(1)

const channels = computed(() => {
  let list = rawChannels.value
  if (providerFilter.value) list = list.filter(c => normalizeProviderAdapter(c.provider) === providerFilter.value)
  if (statusFilter.value) list = list.filter(c => c.status === statusFilter.value)
  return list
})
const channelPageCount = computed(() => Math.max(1, Math.ceil(channels.value.length / channelPageSize)))
const pagedChannels = computed(() => {
  const start = (channelPage.value - 1) * channelPageSize
  return channels.value.slice(start, start + channelPageSize)
})

const providerFilterOptions = computed(() => {
  const set = new Set(rawChannels.value.map(c => normalizeProviderAdapter(c.provider)))
  return [
    { value: '', label: '全部连接类型' },
    ...Array.from(set).sort().map(p => ({ value: p, label: adapterLabel(p) })),
  ]
})
const statusFilterOptions = [
  { value: '', label: '全部状态' },
  { value: 'active', label: '正常' },
  { value: 'degraded', label: '不稳定' },
  { value: 'down', label: '离线' },
]
const loading = ref(false)
const dialogVisible = ref(false)
const modelsVisible = ref(false)
const saving = ref(false)
const editing = ref(false)
const editingId = ref('')
const editingChannel = ref(null)
const currentChannel = ref(null)
const addModelVisible = ref(false)
const addingModel = ref(false)
const editingModel = ref(false)
const syncing = ref(false)
const catalogPreviewVisible = ref(false)
const catalogPreviewLoading = ref(false)
const catalogPreviewImporting = ref(false)
const catalogPreview = ref(null)
const catalogPreviewSearch = ref('')
const catalogPreviewSelected = ref([])
const catalogPreviewPage = ref(1)
const catalogPreviewPageSize = 20
const availabilityUpdatingId = ref('')
const testingModelSkuId = ref('')
const refreshingBalanceId = ref('')
const channelModelsWithBindings = ref([])
const channelModelSearch = ref('')
const channelModelPublishFilter = ref('')
const channelModelPublishFilterOptions = [
  { value: '', label: '全部发布状态' },
  { value: 'published', label: '已发布' },
  { value: 'unpublished', label: '未发布' },
]
const filteredChannelModels = computed(() => {
  const keyword = channelModelSearch.value.trim().toLowerCase()
  const publishFilter = channelModelPublishFilter.value
  return channelModelsWithBindings.value.filter((model) => {
    if (publishFilter === 'published' && !model.bound_to) return false
    if (publishFilter === 'unpublished' && model.bound_to) return false
    if (!keyword) return true
    const searchable = [model.upstream_model, model.model_name, model.public_model_key, model.bound_to, model.bound_display_name]
      .filter(Boolean)
      .join(' ')
      .toLowerCase()
    return searchable.includes(keyword)
  })
})
const channelModelPageCount = computed(() => Math.max(1, Math.ceil(filteredChannelModels.value.length / channelModelPageSize)))
const pagedChannelModels = computed(() => {
  const start = (channelModelPage.value - 1) * channelModelPageSize
  return filteredChannelModels.value.slice(start, start + channelModelPageSize)
})
const filteredCatalogCandidates = computed(() => {
  const keyword = catalogPreviewSearch.value.trim().toLowerCase()
  const candidates = catalogPreview.value?.candidates || []
  return keyword ? candidates.filter(id => String(id).toLowerCase().includes(keyword)) : candidates
})
const catalogPreviewPageCount = computed(() => Math.max(1, Math.ceil(filteredCatalogCandidates.value.length / catalogPreviewPageSize)))
const pagedCatalogCandidates = computed(() => {
  const start = (catalogPreviewPage.value - 1) * catalogPreviewPageSize
  return filteredCatalogCandidates.value.slice(start, start + catalogPreviewPageSize)
})
const newModel = reactive({
  id: '', model_name: '', upstream_model: '', input_price: 0, output_price: 0,
  public_model_key: '',
  cache_creation_price: 0, cache_read_price: 0,
  price_per_request: 0, price_per_second: 0, pricing_mode: 'token', endpoint_type: 'chat_completions', protocol_profile: '',
  fixed_parameters: {}, allowed_parameters: {}, sku_resolution: '', duration_min: 1, duration_max: 16, duration_default: 5,
})

const balanceAccountTypeOptions = [
  { value: 'third_party', label: '第三方付费账户', desc: '可选择官方同步或人工维护账户余额' },
  { value: 'self_hosted', label: '自建资源 / 不适用', desc: '不维护上游余额，不参与余额风控' },
]
const balanceMonitoringModeOptions = [
  { value: 'disabled', label: '不监控', desc: '不读取或维护上游账户余额' },
  { value: 'manual', label: '人工维护', desc: '管理员录入并确认上游实际余额' },
  { value: 'api_sync', label: '官方 API 自动同步', desc: '仅适用于已完成正式接口适配的渠道' },
]

function isDmxChannel(channel) {
  const baseUrl = String(channel?.base_url || '').toLowerCase()
  return baseUrl.includes('dmxapi.cn') || baseUrl.includes('dmxapi.com')
}

// DMX 在数据库中仍使用 OpenAI 兼容供应商类型；这里根据渠道地址识别其已实现
// 的媒体适配方式，避免把选项错误暴露给其他 OpenAI 兼容渠道。
const currentAdapter = computed(() => (
  isDmxChannel(currentChannel.value)
    ? 'dmxapi'
    : normalizeProviderAdapter(currentChannel.value?.provider)
))
const canCurrentChannelSyncBalance = computed(() => {
  const baseUrl = String(form.base_url || '').toLowerCase()
  const adapter = normalizeProviderAdapter(form.provider)
  return form.balance_account_type !== 'self_hosted' && (
    baseUrl.includes('dmxapi.cn') || baseUrl.includes('dmxapi.com') || adapter === 'vidu' || baseUrl.includes('api.vidu.cn')
  )
})
const isDmxBalanceChannel = computed(() => {
  const baseUrl = String(form.base_url || '').toLowerCase()
  return baseUrl.includes('dmxapi.cn') || baseUrl.includes('dmxapi.com')
})
const dmxCredentialsConfigured = computed(() => Boolean(editingChannel.value?.dmx_balance_credentials_configured))
const isViduBalanceChannel = computed(() => {
  const baseUrl = String(form.base_url || '').toLowerCase()
  return normalizeProviderAdapter(form.provider) === 'vidu' || baseUrl.includes('api.vidu.cn')
})
const availableBalanceMonitoringModeOptions = computed(() => balanceMonitoringModeOptions.map(option => ({
  ...option,
  disabled: option.value === 'api_sync' && !canCurrentChannelSyncBalance.value,
})))
const balanceSyncIntervalMinutes = computed({
  get: () => Math.max(5, Math.round(Number(form.balance_sync_interval_seconds || 1800) / 60)),
  set: value => { form.balance_sync_interval_seconds = Math.max(300, Number(value || 30) * 60) },
})
const availableEndpointOptions = computed(() => getEndpointOptions(currentAdapter.value))
const availableCapabilityOptions = computed(() => getCapabilityOptions(currentAdapter.value))
const capabilityReadonlyLabel = computed(() => (
  availableCapabilityOptions.value.find(option => option.value === newModel.endpoint_type)?.label
  || (availableCapabilityOptions.value.length === 1 ? availableCapabilityOptions.value[0].label : '')
  || capabilityTypeLabel(newModel.endpoint_type)
))
const availableProtocolProfileOptions = computed(() => {
  const options = getProtocolProfileOptions(currentAdapter.value, newModel.endpoint_type)
  if (newModel.protocol_profile && !options.some(option => option.value === newModel.protocol_profile)) {
    return [{ value: newModel.protocol_profile, label: `已保存：${adapterProtocolProfileLabel(newModel.protocol_profile)}` }, ...options]
  }
  return options
})
const protocolProfileReadonlyLabel = computed(() => (
  availableProtocolProfileOptions.value.find(option => option.value === newModel.protocol_profile)?.label
  || (availableProtocolProfileOptions.value.length === 1 ? availableProtocolProfileOptions.value[0].label : '')
  || adapterProtocolProfileLabel(newModel.protocol_profile)
))
const effectiveProtocolProfile = computed(() => (
  newModel.protocol_profile
  || (availableProtocolProfileOptions.value.length === 1 ? availableProtocolProfileOptions.value[0].value : '')
))
const adapterGuide = computed(() => (
  adapterGuidance(currentAdapter.value, newModel.endpoint_type, effectiveProtocolProfile.value)
))
const skuSpecification = computed(() => getSkuSpecification(effectiveProtocolProfile.value))
const skuResolutionOptions = computed(() => (
  (skuSpecification.value?.resolutionOptions || []).map(value => ({ value, label: value }))
))

const defaultForm = () => ({
  name: '', provider: 'openai', base_url: '', api_key: '', priority: 0,
  max_concurrency: 0, timeout_seconds: 30,
  error_rate_threshold: 0.5, cooldown_seconds: 300,
  max_failures: 3,
  balance_account_type: 'third_party', balance_monitoring_mode: 'disabled',
  model_catalog_enabled: true,
  balance_unit: 'CNY', balance_sync_interval_seconds: 1800,
  reported_balance: null, reported_balance_currency: 'CNY',
  low_balance_threshold: 200,
  dmx_system_token: '', dmx_user_id: '',
  // 渠道模型必须依赖已保存的供应商 ID 创建，新增供应商时先显示空状态。
  models: [],
})
const form = reactive(defaultForm())

function statusLabel(s) { return { active: '正常', degraded: '不稳定', down: '离线' }[s] || s }
function balanceStatusLabel(s) { return { normal: '正常', low: '偏低', exhausted: '耗尽', unknown: '待确认', not_applicable: '不适用' }[s] || '待确认' }
function freshnessLabel(s) { return { fresh: '已更新', stale: '待复核', expired: '数据过期', unknown: '待确认', not_applicable: '不适用' }[s] || '待确认' }
function isSelfHostedBalance(row) { return row.balance_account_type === 'self_hosted' }
function isCurrencyBalanceUnit(unitOrRow) {
  const unit = typeof unitOrRow === 'string'
    ? unitOrRow
    : (unitOrRow?.balance_unit || unitOrRow?.reported_balance_currency || '')
  return ['CNY', 'RMB', '人民币', '¥', 'USD', 'EUR'].includes(String(unit).trim().toUpperCase())
}
function formatBalance(row) {
  if (row.reported_balance == null) return '尚无余额数据'
  const isCurrency = isCurrencyBalanceUnit(row)
  const value = Number(row.reported_balance).toLocaleString('zh-CN', isCurrency
    ? { minimumFractionDigits: 2, maximumFractionDigits: 2 }
    : { maximumFractionDigits: 6 })
  return `${value} ${row.balance_unit || row.reported_balance_currency || ''}`.trim()
}
function hasBalanceBreakdown(row) {
  return row.balance_unit === '积分'
    && row.balance_breakdown
    && typeof row.balance_breakdown === 'object'
    && Object.values(row.balance_breakdown).some(value => Number(value) >= 0)
}
function formatBalanceBreakdown(row) {
  const labels = { metered: '付费积分', test: '测试积分', concurrent: '并发资源', other: '其他积分' }
  const order = ['metered', 'test', 'concurrent', 'other']
  const breakdown = row.balance_breakdown || {}
  return order
    .filter(key => breakdown[key] != null)
    .map(key => ({
      key,
      label: labels[key],
      value: Number(breakdown[key]).toLocaleString('zh-CN', { maximumFractionDigits: 6 }),
    }))
}
function balanceBreakdownAriaLabel(row) {
  return `积分构成：${formatBalanceBreakdown(row).map(item => `${item.label}${item.value}积分`).join('，')}`
}
function balanceSourceLabel(row) {
  return row.reported_balance_source === 'api_sync' ? '官方同步' : '人工确认'
}
function balanceUpdatedLabel(row) {
  return row.reported_balance_updated_at ? formatServerDateTime(row.reported_balance_updated_at) : '尚未确认'
}
function availabilityStatusMeta(model) {
  const status = String(model?.availability_status || '').toLowerCase()
  const missing = Number(model?.missing_sync_count || 0)
  if (status === 'isolated' || !model?.is_active) {
    return { label: '已隔离', tone: 'isolated', detail: '当前渠道不路由' }
  }
  if (status === 'suspect') {
    return { label: '待核对', tone: 'suspect', detail: `连续缺失 ${missing} 次` }
  }
  if (!model?.availability_tracking || status === 'manual') {
    return { label: '手工维护', tone: 'manual', detail: '不校验目录' }
  }
  return { label: '目录已发现', tone: 'active', detail: model?.last_seen_at ? '已核对' : '待首次同步' }
}

function availabilityStatusHint(model) {
  const meta = availabilityStatusMeta(model)
  const lines = [meta.label]
  if (model?.availability_reason) lines.push(model.availability_reason)
  if (model?.last_seen_at) lines.push(`最近发现：${formatServerDateTime(model.last_seen_at)}`)
  if (model?.missing_since) lines.push(`首次缺失：${formatServerDateTime(model.missing_since)}`)
  if (model?.availability_tracking) {
    lines.push('目录缺失首次、第二次仅提示；连续 3 次成功同步未发现才隔离当前渠道。')
  } else {
    lines.push('由管理员手工维护，不会因通用模型目录缺失而自动隔离。')
  }
  return lines.join('\n')
}

function endpointTypeLabel(value) { return endpointLabel(value) }
function capabilityTypeLabel(value) { return capabilityLabel(value) }
function protocolProfileLabel(value) {
  return adapterProtocolProfileLabel(value)
}
function isNativeAdapter(provider) { return ['vidu', 'kling'].includes(normalizeProviderAdapter(provider)) }
function modelCostLabel(model) {
  return channelCostLabel({ ...model, pricing_mode: editableChannelPricingMode(model) })
}
function channelCostSourceMeta(source) {
  if (source === 'manual') return { label: '人工已确认', tone: 'confirmed' }
  if (source === 'synced') return { label: '同步参考 · 待确认', tone: 'reference' }
  return { label: '待人工确认', tone: 'pending' }
}
function channelCostSourceHint(source) {
  if (source === 'manual') {
    return '管理员已在后台按渠道实际结算口径录入并保存；后续价格变化仍需人工复核。'
  }
  if (source === 'synced') {
    return '历史或接口同步得到的参考价格，可能未包含专属折扣、税费、媒体规格或最新生效规则；请编辑核对后保存。'
  }
  return '尚未录入人工确认成本。请编辑该模型，按实际计费单位填写并保存。'
}
function skuTestStatusMeta(model) {
  const status = String(model?.test_status || '').toLowerCase()
  if (status === 'ok') return { label: '测试通过', tone: 'ok' }
  if (status === 'error' || status === 'failed') return { label: '测试失败', tone: 'error' }
  return { label: '待测试', tone: 'pending' }
}
function skuTestStatusHint(model) {
  const meta = skuTestStatusMeta(model)
  const lines = [meta.label]
  if (Number.isFinite(Number(model?.test_latency_ms))) lines.push(`耗时：${Number(model.test_latency_ms)}ms`)
  if (model?.tested_at) lines.push(`时间：${formatServerDateTime(model.tested_at)}`)
  if (model?.test_error) lines.push(`原因：${model.test_error}`)
  if (meta.tone === 'pending') lines.push('发布前需要先完成一次调用测试。')
  return lines.join('\n')
}
function channelModelDisplayName(model) {
  const displayName = String(model?.bound_display_name || '').trim()
  const publishedModelId = String(model?.bound_to || '').trim()
  // 新建发布模型时，旧数据会将 display_name 默认复制为 model_id。
  // 这不代表管理员单独设置过展示名称，应继续以渠道 SKU 作为默认展示名。
  const hasCustomDisplayName = displayName && displayName !== publishedModelId
  return (hasCustomDisplayName ? displayName : '') || model?.model_name || publishedModelId || model?.upstream_model || '-'
}
function channelModelDisplayTooltip(model) {
  const displayName = channelModelDisplayName(model)
  const details = [`对外展示名称：${displayName}`]
  const hasCustomDisplayName = model?.bound_display_name && model.bound_display_name !== model.bound_to
  if (hasCustomDisplayName) details.push(`已设置发布展示名：${model.bound_display_name}`)
  if (model?.bound_to && model.bound_to !== displayName) details.push(`对外调用名（API Model ID）：${model.bound_to}`)
  if (model?.upstream_model) details.push(`上游真实模型名：${model.upstream_model}`)
  if (model?.model_name && model.model_name !== displayName) details.push(`渠道 SKU：${model.model_name}`)
  if (model?.public_model_key) details.push(`建议聚合名：${model.public_model_key}`)
  return details.join('；')
}
function normalizeChannelModels(models = []) {
  return (models || []).map(m => ({
    id: m.id,
    model_name: m.model_name || m.upstream_model,
    upstream_model: m.upstream_model || m.model_name,
    public_model_key: m.public_model_key || '',
    bound_to: m.bound_to || '',
    bound_display_name: m.bound_display_name || '',
    input_price: Number(m.input_price || 0),
    output_price: Number(m.output_price || 0),
    price_per_request: Number(m.price_per_request || 0),
    price_per_second: Number(m.price_per_second || 0),
    pricing_mode: normalizeChannelPricingMode(m),
    endpoint_type: m.endpoint_type || 'chat_completions',
    protocol_profile: m.protocol_profile || '',
    price_source: m.price_source || null,
    test_status: m.test_status || '',
    test_latency_ms: m.test_latency_ms ?? null,
    test_error: m.test_error || '',
    tested_at: m.tested_at || null,
    is_active: m.is_active !== false,
  }))
}

async function load() {
  loading.value = true
  try {
    rawChannels.value = await getChannels()
  } finally { loading.value = false }
}

function showAdd() {
  editing.value = false
  editingChannel.value = null
  Object.assign(form, defaultForm())
  dialogVisible.value = true
}
function showEdit(row) {
  editing.value = true
  editingId.value = row.id
  editingChannel.value = row
  Object.assign(form, {
    name: row.name, provider: normalizeProviderAdapter(row.provider), base_url: row.base_url, api_key: '',
    priority: row.priority,
    max_concurrency: row.max_concurrency || 0, timeout_seconds: row.timeout_seconds || 30,
    error_rate_threshold: row.error_rate_threshold ?? 0.5, cooldown_seconds: row.cooldown_seconds || 300,
    max_failures: row.max_failures || 3,
    balance_account_type: row.balance_account_type || 'third_party',
    model_catalog_enabled: row.model_catalog_enabled !== false,
    balance_monitoring_mode: row.balance_monitoring_mode || 'disabled',
    balance_unit: row.balance_unit || row.reported_balance_currency || 'CNY',
    balance_sync_interval_seconds: row.balance_sync_interval_seconds || 1800,
    reported_balance: row.reported_balance,
    reported_balance_currency: row.reported_balance_currency || 'CNY',
    low_balance_threshold: row.low_balance_threshold ?? 200,
    // 敏感的 DMX 凭证不从后端回传；留空表示保持已保存值，不表示清空。
    dmx_system_token: '',
    dmx_user_id: '',
    models: normalizeChannelModels(row.models),
  })
  dialogVisible.value = true
}

async function handleSave({ keepDialogOpen = false, silent = false } = {}) {
  saving.value = true
  try {
    // 敏感凭证不回传页面。只有实际填写新值时才提交补丁；空字段始终表示保留
    // 服务器已有凭证，避免仅修改优先级/并发等普通配置时误清空同步凭证。
    const dmxCredentialPatch = {}
    if (isDmxBalanceChannel.value) {
      if (form.dmx_system_token?.trim()) dmxCredentialPatch.dmx_system_token = form.dmx_system_token.trim()
      if (form.dmx_user_id?.trim()) dmxCredentialPatch.dmx_user_id = form.dmx_user_id.trim()
    }
    if (editing.value) {
      const data = {
        name: form.name, base_url: form.base_url, priority: form.priority,
        max_concurrency: form.max_concurrency, timeout_seconds: form.timeout_seconds,
        error_rate_threshold: form.error_rate_threshold, cooldown_seconds: form.cooldown_seconds,
        max_failures: form.max_failures || 3,
        balance_account_type: form.balance_account_type,
        model_catalog_enabled: form.model_catalog_enabled,
        balance_monitoring_mode: form.balance_monitoring_mode,
        balance_unit: form.balance_unit || 'CNY',
        balance_sync_interval_seconds: form.balance_sync_interval_seconds || 1800,
        reported_balance: form.reported_balance,
        reported_balance_currency: form.balance_unit || 'CNY',
        low_balance_threshold: form.low_balance_threshold ?? 200,
      }
      if (Object.keys(dmxCredentialPatch).length) data.extra_config = dmxCredentialPatch
      if (form.api_key) data.api_key = form.api_key
      await updateChannel(editingId.value, data)
    } else {
      const payload = { ...form }
      delete payload.dmx_system_token
      delete payload.dmx_user_id
      if (Object.keys(dmxCredentialPatch).length) payload.extra_config = dmxCredentialPatch
      payload.reported_balance_currency = payload.balance_unit || 'CNY'
      // model_name 自动等于 upstream_model（对外名由 PublishedModel 管理）
      payload.models = isNativeAdapter(payload.provider) ? [] : payload.models
        .filter(m => m.upstream_model?.trim())
        .map(m => ({
        ...m,
        model_name: m.model_name || m.upstream_model,
        upstream_model: m.upstream_model,
      }))
      await createChannel(payload)
    }
    if (!silent) ElMessage.success('保存成功')
    if (!keepDialogOpen) dialogVisible.value = false
    await load()
    if (editing.value && editingId.value) {
      editingChannel.value = rawChannels.value.find(item => item.id === editingId.value) || editingChannel.value
    }
    return true
  } finally { saving.value = false }
}

async function handleBalanceRefresh(row) {
  refreshingBalanceId.value = row.id
  try {
    const result = await getChannelBalance(row.id, { suppressErrorMessage: true })
    if (result.status === 'ok') ElMessage.success(`官方余额已更新：${Number(result.balance).toLocaleString('zh-CN', { maximumFractionDigits: 6 })} ${result.unit || row.balance_unit || 'CNY'}`)
    else ElMessage.error(result.message || '余额同步失败')
    await load()
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '余额同步失败')
  } finally {
    refreshingBalanceId.value = ''
  }
}

async function handleEditingBalanceRefresh() {
  if (!editing.value || !editingId.value) return
  if (isDmxBalanceChannel.value) {
    const hasNewToken = Boolean(form.dmx_system_token?.trim())
    const hasNewUserId = Boolean(form.dmx_user_id?.trim())
    if (!dmxCredentialsConfigured.value && (!hasNewToken || !hasNewUserId)) {
      ElMessage.warning('请先填写 DMX 系统令牌和 DMX 用户 ID')
      return
    }
    if (!dmxCredentialsConfigured.value && (hasNewToken !== hasNewUserId)) {
      ElMessage.warning('首次配置 DMX 余额同步时，请同时填写系统令牌和用户 ID')
      return
    }
  }
  const channelId = editingId.value
  // 余额接口读取的是已保存的渠道配置。先保存弹窗内刚填写的系统令牌、用户 ID
  // 与同步模式，再触发查询；同步完成后保留弹窗，便于管理员核对最新余额。
  await handleSave({ keepDialogOpen: true, silent: true })
  const row = rawChannels.value.find(item => item.id === channelId)
  if (!row || row.balance_monitoring_mode !== 'api_sync') {
    ElMessage.error('余额同步配置尚未保存，请确认选择“官方 API 自动同步”后重试')
    return
  }
  refreshingBalanceId.value = channelId
  try {
    const result = await getChannelBalance(channelId, { suppressErrorMessage: true })
    if (result.status !== 'ok') {
      ElMessage.error(result.message || '余额同步失败；配置已保存')
      return
    }
    form.reported_balance = Number(result.balance)
    form.balance_unit = result.unit || form.balance_unit || 'CNY'
    ElMessage.success(`配置已保存，官方余额已同步：${Number(result.balance).toLocaleString('zh-CN', { maximumFractionDigits: 6 })} ${form.balance_unit}`)
    await load()
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '余额同步失败；配置已保存')
  } finally {
    refreshingBalanceId.value = ''
  }
}

async function handleToggle(row) {
  await updateChannel(row.id, { is_active: row.is_active })
}

async function handleTest(row) {
  row._testing = true
  try {
    const res = await testChannel(row.id)
    if (res.status === 'ok') ElMessage.success(`连通成功，延迟 ${res.latency_ms}ms`)
    else ElMessage.error(`失败: ${res.message}`)
  } finally { row._testing = false }
}

async function handleTestChannelModel(model) {
  const channelId = currentChannel.value?.id
  if (!channelId) return
  testingModelSkuId.value = model.id
  try {
    const res = await smartTest({
      channel_id: channelId,
      channel_model_id: model.id,
      upstream_model: model.upstream_model || model.model_name,
    })
    if (res.status === 'ok') ElMessage.success(`SKU 测试通过，延迟 ${res.latency_ms}ms`)
    else ElMessage.error(res.error || res.message || 'SKU 调用测试失败')
    await refreshCurrentChannel()
  } finally {
    testingModelSkuId.value = ''
  }
}

async function handleReset(row) {
  row._resetting = true
  try {
    await resetChannelStatus(row.id)
    ElMessage.success('供应商状态已重置为正常')
    load()
  } finally { row._resetting = false }
}

async function handleDelete(row) {
  await ElMessageBox.confirm(`确定删除供应商「${row.name}」？此操作不可撤销。`, '删除供应商', { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' })
  await deleteChannel(row.id)
  ElMessage.success('已删除')
  load()
}

async function showModels(row) {
  currentChannel.value = row
  channelModelPage.value = 1
  channelModelSearch.value = ''
  channelModelPublishFilter.value = ''
  modelsVisible.value = true
  try {
    const res = await getChannelModelsWithBindings(row.id)
    channelModelsWithBindings.value = res.models || []
  } catch { channelModelsWithBindings.value = [] }
}

function resetNewModel() {
  const endpointType = getEndpointOptions(currentAdapter.value)[0]?.value || 'chat_completions'
  const protocolProfile = getDefaultProtocolProfile(currentAdapter.value, endpointType)
  Object.assign(newModel, {
    id: '', model_name: '', upstream_model: '', public_model_key: '', input_price: 0, output_price: 0,
    cache_creation_price: 0, cache_read_price: 0,
    price_per_request: 0, price_per_second: 0, pricing_mode: defaultChannelPricingMode(protocolProfile), endpoint_type: endpointType,
    protocol_profile: protocolProfile,
    fixed_parameters: {}, allowed_parameters: {}, sku_resolution: '', duration_min: 1, duration_max: 16, duration_default: 5,
  })
}

function skuParameterPayload() {
  const fixedParameters = { ...(newModel.fixed_parameters || {}) }
  const allowedParameters = { ...(newModel.allowed_parameters || {}) }
  if (skuSpecification.value?.resolutionOptions) {
    if (newModel.sku_resolution) fixedParameters.resolution = newModel.sku_resolution
    else delete fixedParameters.resolution
  }
  if (skuSpecification.value?.duration) {
    allowedParameters.duration = {
      min: Number(newModel.duration_min),
      max: Number(newModel.duration_max),
      step: skuSpecification.value.duration.step,
      default: Number(newModel.duration_default),
    }
  } else {
    delete allowedParameters.duration
  }
  return { fixed_parameters: fixedParameters, allowed_parameters: allowedParameters }
}

function startAddModel() {
  editingModel.value = false
  resetNewModel()
  addModelVisible.value = true
}

async function handleAddModel() {
  if (!newModel.upstream_model) return ElMessage.warning('请填写上游模型名')
  if (!newModel.model_name) return ElMessage.warning('请填写渠道 SKU 名称')
  if (adapterGuide.value.state === 'needs_adapter') return ElMessage.warning('当前平台能力没有可用的上游实现方式，请先新增并验证连接实现')
  if (skuSpecification.value?.resolutionOptions && !newModel.sku_resolution) return ElMessage.warning('请选择固定清晰度')
  if (skuSpecification.value?.duration) {
    const min = Number(newModel.duration_min)
    const max = Number(newModel.duration_max)
    const fallback = Number(newModel.duration_default)
    const limit = skuSpecification.value.duration
    if (min > max || fallback < min || fallback > max || min < limit.min || max > limit.max) return ElMessage.warning(`请将时长限制在 ${limit.min}–${limit.max} 秒内，并检查默认值`)
  }
  const skuParameters = skuParameterPayload()
  addingModel.value = true
  try {
    if (editingModel.value && newModel.id) {
      await updateChannelModel(currentChannel.value.id, newModel.id, {
        model_name: newModel.model_name,
        upstream_model: newModel.upstream_model,
        public_model_key: newModel.public_model_key?.trim() || null,
        input_price: newModel.input_price,
        output_price: newModel.output_price,
        cache_creation_price: newModel.pricing_mode === 'token' ? newModel.cache_creation_price : 0,
        cache_read_price: newModel.pricing_mode === 'token' ? newModel.cache_read_price : 0,
        price_per_request: newModel.pricing_mode === 'request' ? newModel.price_per_request : 0,
        price_per_second: newModel.pricing_mode === 'second' ? newModel.price_per_second : 0,
        pricing_mode: newModel.pricing_mode,
        price_source: 'manual',
        endpoint_type: newModel.endpoint_type,
        protocol_profile: effectiveProtocolProfile.value || undefined,
        ...skuParameters,
      })
      ElMessage.success('模型已更新')
    } else {
      await addChannelModels(currentChannel.value.id, [{
        model_name: newModel.model_name,
        upstream_model: newModel.upstream_model,
        public_model_key: newModel.public_model_key?.trim() || null,
        input_price: newModel.input_price,
        output_price: newModel.output_price,
        cache_creation_price: newModel.pricing_mode === 'token' ? newModel.cache_creation_price : 0,
        cache_read_price: newModel.pricing_mode === 'token' ? newModel.cache_read_price : 0,
        price_per_request: newModel.pricing_mode === 'request' ? newModel.price_per_request : 0,
        price_per_second: newModel.pricing_mode === 'second' ? newModel.price_per_second : 0,
        pricing_mode: newModel.pricing_mode,
        price_source: 'manual',
        endpoint_type: newModel.endpoint_type,
        protocol_profile: effectiveProtocolProfile.value || undefined,
        ...skuParameters,
      }])
      ElMessage.success('模型已添加')
    }
    resetNewModel()
    addModelVisible.value = false
    editingModel.value = false
    await refreshCurrentChannel()
  } finally { addingModel.value = false }
}

function showEditModel(model) {
  editingModel.value = true
  Object.assign(newModel, {
    id: model.id,
    model_name: model.model_name || model.upstream_model,
    upstream_model: model.upstream_model,
    public_model_key: model.public_model_key || '',
    input_price: model.input_price || 0,
    output_price: model.output_price || 0,
    cache_creation_price: model.cache_creation_price || 0,
    cache_read_price: model.cache_read_price || 0,
    price_per_request: model.price_per_request || 0,
    price_per_second: model.price_per_second || 0,
    pricing_mode: editableChannelPricingMode(model),
    endpoint_type: model.endpoint_type || 'chat_completions',
    protocol_profile: model.protocol_profile || '',
    fixed_parameters: { ...(model.fixed_parameters || {}) },
    allowed_parameters: { ...(model.allowed_parameters || {}) },
    sku_resolution: model.fixed_parameters?.resolution || '',
    duration_min: Number(model.allowed_parameters?.duration?.min || 1),
    duration_max: Number(model.allowed_parameters?.duration?.max || 16),
    duration_default: Number(model.allowed_parameters?.duration?.default || 5),
  })
  addModelVisible.value = true
}

watch(() => newModel.endpoint_type, (endpointType) => {
  const options = getProtocolProfileOptions(currentAdapter.value, endpointType)
  const hasMatchingProfile = options.some(option => option.value === newModel.protocol_profile)
  if (!hasMatchingProfile) newModel.protocol_profile = getDefaultProtocolProfile(currentAdapter.value, endpointType)
  if (!editingModel.value) newModel.pricing_mode = defaultChannelPricingMode(newModel.protocol_profile)
})

watch(() => newModel.protocol_profile, (profile) => {
  if (!editingModel.value) newModel.pricing_mode = defaultChannelPricingMode(profile)
  const specification = getSkuSpecification(profile)
  if (specification?.resolutionOptions && !specification.resolutionOptions.includes(newModel.sku_resolution)) {
    newModel.sku_resolution = ''
  }
})

watch(() => form.balance_account_type, (accountType) => {
  if (accountType === 'self_hosted') {
    form.balance_monitoring_mode = 'disabled'
  }
})

watch(() => form.provider, (provider) => {
  if (!supportsModelAutoSync(provider, true)) form.model_catalog_enabled = false
})

watch([providerFilter, statusFilter], () => {
  channelPage.value = 1
})

watch(() => channels.value.length, () => {
  channelPage.value = Math.min(channelPage.value, channelPageCount.value)
})

watch(() => channelModelsWithBindings.value.length, () => {
  channelModelPage.value = Math.min(channelModelPage.value, channelModelPageCount.value)
})

watch([channelModelSearch, channelModelPublishFilter], () => {
  channelModelPage.value = 1
})

watch(() => filteredChannelModels.value.length, () => {
  channelModelPage.value = Math.min(channelModelPage.value, channelModelPageCount.value)
})

watch(catalogPreviewSearch, () => {
  catalogPreviewPage.value = 1
})

watch(() => filteredCatalogCandidates.value.length, () => {
  catalogPreviewPage.value = Math.min(catalogPreviewPage.value, catalogPreviewPageCount.value)
})

async function handleDeleteModel(m) {
  await ElMessageBox.confirm(`确定删除模型「${m.model_name}」？`, '删除模型', { type: 'warning' })
  await deleteChannelModel(currentChannel.value.id, m.id)
  ElMessage.success('已删除')
  await refreshCurrentChannel()
}

async function handleAvailabilityAction(model, action) {
  const actionText = {
    isolate: '隔离当前渠道映射',
    restore: '恢复当前渠道映射',
    manual: '改为手工维护',
    track: '纳入上游目录管理',
  }[action]
  if (action === 'isolate') {
    await ElMessageBox.confirm(
      `确定${actionText}「${model.upstream_model}」吗？它将不再通过当前供应商路由，但不会删除模型或影响其他渠道。`,
      '隔离渠道模型',
      { type: 'warning', confirmButtonText: '确认隔离', cancelButtonText: '取消' },
    )
  }
  availabilityUpdatingId.value = model.id
  try {
    const res = await updateChannelModelAvailability(currentChannel.value.id, model.id, action)
    ElMessage.success(res.message || `${actionText}成功`)
    await refreshCurrentChannel()
  } finally {
    availabilityUpdatingId.value = ''
  }
}

async function handleSyncNow() {
  if (!supportsModelAutoSync(currentChannel.value?.provider, currentChannel.value?.model_catalog_enabled)) {
    return ElMessage.info('当前渠道未启用上游模型目录，请手动维护渠道模型')
  }
  syncing.value = true
  try {
    const res = await syncChannel(currentChannel.value.id)
    if (res.error) ElMessage.error(`目录校验失败: ${res.error}`)
    else ElMessage.success(`校验完成：已校验 ${res.checked || 0}，待核对 ${res.suspected || 0}，隔离 ${res.isolated || res.deactivated || 0}，恢复 ${res.reactivated || 0}`)
    await refreshCurrentChannel()
  } finally { syncing.value = false }
}

async function handlePreviewUpstreamCatalog() {
  if (!supportsModelAutoSync(currentChannel.value?.provider, currentChannel.value?.model_catalog_enabled)) {
    return ElMessage.info('当前渠道未启用上游模型目录，请手动维护模型')
  }
  catalogPreviewLoading.value = true
  try {
    const result = await previewChannelModelCatalog(currentChannel.value.id)
    catalogPreview.value = result
    catalogPreviewSearch.value = ''
    catalogPreviewSelected.value = []
    catalogPreviewPage.value = 1
    catalogPreviewVisible.value = true
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '读取上游模型目录失败')
  } finally {
    catalogPreviewLoading.value = false
  }
}

async function handleImportCatalogModels() {
  const selected = catalogPreviewSelected.value.slice()
  if (!selected.length) return
  if (selected.length > 100) return ElMessage.warning('每次最多导入 100 个模型，请分批确认')
  catalogPreviewImporting.value = true
  try {
    const result = await importChannelModelsFromCatalog(currentChannel.value.id, selected)
    ElMessage.success(result.message || `已导入 ${result.imported || 0} 个模型`)
    const imported = new Set(result.models || selected)
    if (catalogPreview.value) {
      catalogPreview.value = {
        ...catalogPreview.value,
        recorded_total: Number(catalogPreview.value.recorded_total || 0) + Number(result.imported || 0),
        tracked_total: Number(catalogPreview.value.tracked_total || 0) + Number(result.imported || 0),
        candidate_total: Math.max(0, Number(catalogPreview.value.candidate_total || 0) - Number(result.imported || 0)),
        candidates: (catalogPreview.value.candidates || []).filter(id => !imported.has(id)),
      }
    }
    catalogPreviewSelected.value = []
    catalogPreviewPage.value = 1
    await refreshCurrentChannel()
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '导入模型失败')
  } finally {
    catalogPreviewImporting.value = false
  }
}

async function refreshCurrentChannel() {
  const id = currentChannel.value?.id
  await load()
  if (id) {
    currentChannel.value = rawChannels.value.find(c => c.id === id) || currentChannel.value
    // Reload bindings data if models dialog is open
    if (modelsVisible.value) {
      try {
        const res = await getChannelModelsWithBindings(id)
        channelModelsWithBindings.value = res.models || []
      } catch(e) { console.warn("Operation failed:", e) }
    }
  }
}

onMounted(() => { load() })
</script>

<style scoped>
/* ── Channels — Light Theme ── */

.channels-page { font-family: var(--font-sans); }

/* Actions bar */
.ch-actions { display: flex; gap: 10px; flex-wrap: wrap; }

.ch-primary-btn {
  display: flex; align-items: center; gap: 6px;
  padding: 8px 16px; border-radius: 6px; border: none;
  background: var(--color-primary); color: #fff;
  font-size: 13px; font-weight: 600; cursor: pointer;
  font-family: var(--font-sans); transition: all 0.15s;
}
.ch-primary-btn:hover { opacity: 0.9; }

/* Filter */
.ch-filter-bar { margin-bottom: 12px; display: flex; align-items: center; justify-content: space-between; gap: 12px; }
.ch-filter-controls { display: flex; align-items: center; gap: 8px; min-width: 0; }
.ch-filter-label { font-size: 11px; color: var(--color-text-muted); text-transform: uppercase; letter-spacing: 0.05em; }

.ch-table-skeleton { padding: 0 32px; }
.ch-skeleton-head,
.ch-skeleton-row {
  display: grid;
  grid-template-columns: 36% 20% 9% 9% 10% 16%;
  align-items: center;
  gap: 14px;
}
.ch-skeleton-head { height: 46px; border-bottom: 1px solid var(--color-border); }
.ch-skeleton-head .ch-skeleton-bar { width: 42%; }
.ch-skeleton-row { height: 64px; border-bottom: 1px solid var(--color-border-light); }
.ch-skeleton-row:last-child { border-bottom: 0; }
.ch-skeleton-bar {
  display: block;
  height: 11px;
  border-radius: 5px;
  background: linear-gradient(90deg, #f1eef7 25%, #e8e2f4 37%, #f1eef7 63%);
  background-size: 400% 100%;
  animation: ch-skeleton-shimmer 1.3s ease infinite;
}
.ch-skeleton-bar--sm { height: 8px; opacity: .8; }
.ch-skeleton-name { display: flex; align-items: center; gap: 10px; min-width: 0; }
.ch-skeleton-dot { width: 8px; height: 8px; flex: 0 0 8px; border-radius: 50%; background: #e8e2f4; }
.ch-skeleton-lines { display: flex; flex: 1; flex-direction: column; gap: 7px; min-width: 0; }
@keyframes ch-skeleton-shimmer { 0% { background-position: 100% 50%; } 100% { background-position: 0 50%; } }

.ch-channels-table {
  min-width: 1120px;
  table-layout: fixed;
}

.ch-channels-table th:first-child,
.ch-channels-table td:first-child {
  padding-left: 32px;
}

.ch-channels-table th:last-child,
.ch-channels-table td:last-child {
  padding-right: 32px;
}

.ch-col-supplier { width: 36%; }
.ch-col-models { width: 9%; }
.ch-col-priority { width: 9%; }
.ch-col-balance { width: 20%; }
.ch-col-enabled { width: 10%; }
.ch-col-actions { width: 16%; }

.ch-model-count {
  color: var(--color-primary);
  font-weight: 600;
}

.ch-row-actions {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 6px;
  min-width: 0;
}

.ch-row-actions .btn-action {
  display: inline-flex;
  width: 100%;
  min-width: 0;
  justify-content: center;
  align-items: center;
  padding-inline: 4px;
}

.ch-table-pagination {
  min-height: 50px;
  align-items: center;
}

/* Status dot small */
.status-dot-sm {
  width: 6px; height: 6px; border-radius: 50%; flex-shrink: 0;
}
.status-dot-sm.active { background: var(--color-primary); }
.status-dot-sm.degraded { background: #d97706; }
.status-dot-sm.down { background: #dc2626; }

.ch-channel-name-line {
  display: flex;
  align-items: center;
  gap: 7px;
  min-width: 0;
}

.ch-channel-name-line .cell-name {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.ch-channel-name-line .provider-tag {
  flex: 0 0 auto;
  white-space: nowrap;
}

.ch-channel-meta {
  display: flex;
  align-items: center;
  min-width: 0;
}

.ch-base-url {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

/* Upload area */
.ch-upload-area {
  border: 1px dashed var(--color-border); border-radius: 8px;
  padding: 32px 24px; text-align: center; cursor: pointer;
  transition: all 0.15s; background: var(--color-bg-hover);
}
.ch-upload-area:hover { border-color: var(--color-primary); background: var(--color-primary-bg); }

/* Import result */
.ch-import-result { max-height: 420px; overflow-y: auto; }
.ch-result-summary {
  display: flex; gap: 12px; padding: 12px 0;
  border-bottom: 1px solid var(--color-border-light);
}
.ch-result-stat {
  text-align: center; flex: 1;
  background: var(--color-bg-hover); border: 1px solid var(--color-border-light);
  border-radius: 8px; padding: 14px 12px;
}
.ch-result-stat.success { border-color: rgba(5,150,105,0.2); background: rgba(5,150,105,0.04); }
.ch-result-stat.warning { border-color: rgba(217,119,6,0.2); background: rgba(217,119,6,0.04); }
.ch-result-stat.danger { border-color: rgba(220,38,38,0.2); background: rgba(220,38,38,0.04); }
.ch-stat-num {
  font-size: 24px; font-weight: 700; line-height: 1; color: var(--color-text-primary);
  font-family: var(--font-sans);
}
.ch-stat-label { font-size: 11px; color: var(--color-text-muted); margin-top: 6px; }

.ch-result-section-title {
  font-size: 11px; font-weight: 600; text-transform: uppercase;
  letter-spacing: 0.05em; color: var(--color-text-muted); margin-bottom: 8px;
}
.ch-result-item {
  display: flex; flex-wrap: wrap; align-items: center; gap: 8px;
  padding: 8px 12px; border-radius: 8px; margin-bottom: 6px;
  border: 1px solid var(--color-border-light); background: #fff;
}
.ch-result-item.success { border-color: rgba(5,150,105,0.15); background: rgba(5,150,105,0.03); }
.ch-result-item.warning { border-color: rgba(217,119,6,0.15); background: rgba(217,119,6,0.03); }
.ch-result-item.error { border-color: rgba(220,38,38,0.15); background: rgba(220,38,38,0.03); }
.ch-result-name { font-size: 13px; font-weight: 500; color: var(--color-text-primary); }
.ch-result-meta { font-size: 11px; color: var(--color-text-muted); }
.ch-result-models { width: 100%; font-size: 11px; color: var(--color-text-muted); margin-top: 2px; overflow-wrap: break-word; }
.ch-result-errors { width: 100%; font-size: 11px; color: var(--color-danger); margin-top: 2px; }

/* Loading spinner */
.btn-loading {
  display: inline-block; width: 12px; height: 12px;
  border: 2px solid var(--color-border); border-top-color: var(--color-primary);
  border-radius: 50%; animation: spin 0.6s linear infinite;
}
@keyframes spin { to { transform: rotate(360deg); } }

/* Responsive */
@media (max-width: 768px) {
  .ch-filter-bar { align-items: flex-start; flex-wrap: wrap; }
  .ch-filter-controls { flex-wrap: wrap; }
  .ch-result-summary { flex-direction: column; gap: 8px; }
  .ch-upload-area { padding: 24px 16px; }
}

.ch-balance-cell {
  display: flex;
  flex-direction: column;
  gap: 4px;
  align-items: center;
}

.ch-balance-meta {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
  justify-content: center;
}

.ch-balance-state,
.ch-balance-freshness {
  font-size: 10px;
  font-weight: 700;
  padding: 2px 8px;
  border-radius: 999px;
}

.ch-balance-state.normal { background: rgba(5,150,105,0.08); color: #059669; }
.ch-balance-state.low { background: rgba(217,119,6,0.08); color: #d97706; }
.ch-balance-state.exhausted { background: rgba(220,38,38,0.08); color: #dc2626; }
.ch-balance-state.unknown { background: rgba(100,116,139,0.08); color: #64748b; }

.ch-balance-freshness.fresh { background: rgba(5,150,105,0.08); color: #059669; }
.ch-balance-freshness.stale { background: rgba(217,119,6,0.08); color: #d97706; }
.ch-balance-freshness.expired,
.ch-balance-freshness.unknown { background: rgba(100,116,139,0.08); color: #64748b; }

.ch-balance-refresh {
  padding: 2px 7px;
  font-size: 10px;
  line-height: 1.2;
}

.ch-balance-error {
  max-width: 170px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--color-danger);
  font-size: 10px;
}

.ch-balance-summary {
  display: inline-block;
  cursor: help;
  border-bottom: 1px dashed rgba(100, 116, 139, 0.55);
}

.ch-balance-summary:focus-visible {
  outline: 2px solid var(--color-primary);
  outline-offset: 3px;
  border-radius: 2px;
}

.ch-balance-breakdown-tooltip {
  min-width: 136px;
  line-height: 1.8;
  white-space: nowrap;
}

.ch-balance-config {
  margin-bottom: 12px;
}

.ch-balance-config-hint,
.ch-balance-config-warning {
  margin-top: -4px;
  padding: 10px 12px;
  border-radius: 6px;
  font-size: 12px;
  line-height: 1.65;
}

.ch-balance-config-hint {
  border: 1px solid rgba(124, 58, 237, 0.18);
  background: var(--color-primary-bg);
  color: var(--color-text-secondary);
}

.ch-balance-config-warning {
  border: 1px solid rgba(217, 119, 6, 0.24);
  background: rgba(217, 119, 6, 0.06);
  color: #a16207;
}

.ch-dmx-balance-sync-action {
  grid-column: span 2;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin: -2px 0 8px;
  padding: 10px 12px;
  border: 1px solid var(--color-border);
  border-radius: 6px;
  background: #fff;
  color: var(--color-text-secondary);
  font-size: 12px;
  line-height: 1.55;
}

.ch-dmx-balance-sync-copy {
  min-width: 0;
  display: flex;
  align-items: baseline;
  gap: 8px;
}

.ch-dmx-balance-sync-copy strong {
  flex: 0 0 auto;
  color: var(--color-text-primary);
  font-weight: 600;
}

.ch-dmx-balance-sync-copy span {
  color: var(--color-text-muted);
}

.ch-dmx-balance-sync-button.el-button--primary.is-plain {
  flex: 0 0 auto;
  min-height: 32px;
  color: var(--color-primary);
  border-color: rgba(124, 58, 237, 0.32);
  background: #fff;
}

.ch-dmx-balance-sync-button.el-button--primary.is-plain:hover,
.ch-dmx-balance-sync-button.el-button--primary.is-plain:focus-visible {
  color: #6d28d9;
  border-color: var(--color-primary);
  background: #fff;
}

@media (max-width: 768px) {
  .ch-dmx-balance-sync-action {
    flex-direction: column;
    align-items: flex-start;
  }

  .ch-dmx-balance-sync-copy {
    align-items: flex-start;
    flex-direction: column;
    gap: 2px;
  }
}

.ch-models-table-wrap {
  width: 100%;
  overflow-x: auto;
}

.ch-models-table {
  width: 100%;
  min-width: 980px;
  table-layout: fixed;
}

.ch-models-toolbar {
  display: flex;
  align-items: center;
}

.ch-models-toolbar {
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 10px;
}

.ch-models-toolbar-actions {
  display: flex;
  flex: 0 0 auto;
  align-items: center;
  gap: 8px;
}

.ch-model-search {
  width: 210px;
}

.ch-model-publish-filter {
  width: 132px;
}

.ch-model-publish-filter :deep(.ds-trigger) {
  box-sizing: border-box;
  min-height: 34px;
  height: 34px;
  padding: 0 9px;
}

.ch-model-search :deep(.el-input__wrapper) {
  min-height: 34px;
  box-shadow: 0 0 0 1px var(--color-border) inset;
}

.ch-model-search :deep(.el-input__wrapper.is-focus) {
  box-shadow: 0 0 0 1px var(--color-primary) inset;
}

.ch-models-toolbar .btn-action {
  box-sizing: border-box;
  min-height: 34px;
  height: 34px;
  padding: 0 10px;
}

.ch-catalog-intro {
  margin-bottom: 12px;
  padding: 10px 12px;
  border: 1px solid rgba(59, 130, 246, 0.18);
  border-radius: 6px;
  background: rgba(59, 130, 246, 0.045);
  color: var(--color-text-secondary);
  font-size: 12px;
  line-height: 1.7;
}

.ch-catalog-intro strong {
  color: var(--color-text-primary);
}

.ch-catalog-stats {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 12px;
}

.ch-catalog-stats span {
  padding: 5px 8px;
  border: 1px solid var(--color-border);
  border-radius: 4px;
  color: var(--color-text-muted);
  font-size: 12px;
  background: #fff;
}

.ch-catalog-stats b {
  margin-left: 3px;
  color: var(--color-text-primary);
  font-family: var(--font-mono);
}

.ch-catalog-warning {
  margin: -4px 0 10px;
  color: #92400e;
  font-size: 12px;
  line-height: 1.5;
}

.ch-catalog-tools {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 10px;
}

.ch-catalog-tools :deep(.el-input) {
  flex: 1;
}

.ch-catalog-tools :deep(.el-input__wrapper) {
  min-height: 34px;
  box-shadow: 0 0 0 1px var(--color-border) inset;
}

.ch-catalog-selected {
  flex: 0 0 auto;
  color: var(--color-text-muted);
  font-size: 12px;
}

.ch-catalog-list {
  min-height: 280px;
  max-height: 400px;
  overflow: auto;
  border: 1px solid var(--color-border);
  border-radius: 6px;
  background: #fff;
}

.ch-catalog-checkboxes {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  padding: 6px;
}

.ch-catalog-checkboxes :deep(.el-checkbox) {
  display: flex;
  align-items: center;
  min-width: 0;
  height: 34px;
  margin: 0;
  padding: 0 8px;
  border-radius: 4px;
}

.ch-catalog-checkboxes :deep(.el-checkbox:hover) {
  background: var(--color-primary-bg);
}

.ch-catalog-checkboxes :deep(.el-checkbox__label) {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.ch-catalog-checkboxes code {
  color: var(--color-text-primary);
  font-family: var(--font-mono);
  font-size: 12px;
}

.ch-catalog-empty {
  display: grid;
  min-height: 280px;
  place-items: center;
  color: var(--color-text-muted);
  font-size: 12px;
}

.ch-catalog-pagination {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: 10px;
  color: var(--color-text-muted);
  font-size: 12px;
}

.ch-catalog-footer-note {
  float: left;
  max-width: 420px;
  color: var(--color-text-muted);
  font-size: 12px;
  line-height: 32px;
  text-align: left;
}

.ch-catalog-import-btn {
  margin-left: 8px;
  color: var(--color-primary);
  border-color: rgba(124, 58, 237, 0.3);
}

.ch-model-status-tooltip {
  max-width: 320px;
  line-height: 1.65;
}

.el-popper code {
  padding: 1px 4px;
  border-radius: 3px;
  background: rgba(124, 58, 237, 0.12);
  color: #6d28d9;
  font-family: var(--font-mono);
}

@media (max-width: 900px) {
  .ch-models-toolbar {
    align-items: flex-start;
    flex-direction: column;
  }

  .ch-models-toolbar-actions {
    flex-wrap: wrap;
  }

  .ch-catalog-checkboxes {
    grid-template-columns: 1fr;
  }

  .ch-catalog-footer-note {
    display: block;
    float: none;
    max-width: none;
    margin-bottom: 8px;
    line-height: 1.5;
  }
}

.ch-models-scope-hint {
  margin: 0 0 12px;
  padding: 9px 12px;
  border: 1px solid rgba(124, 58, 237, 0.18);
  border-radius: 6px;
  background: var(--color-primary-bg);
  color: var(--color-text-secondary);
  font-size: 12px;
  line-height: 1.6;
}

.ch-truncate {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.ch-public-model-name {
  display: inline-block;
  width: 100%;
  min-width: 0;
  max-width: 100%;
  font-family: var(--font-mono);
  font-size: 12px;
  font-weight: 600;
  color: var(--color-text-primary);
}

.ch-model-actions {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 6px;
  justify-content: center;
  width: 100%;
}

.ch-model-actions .btn-action {
  display: inline-flex;
  width: 100%;
  min-width: 0;
  align-items: center;
  justify-content: center;
  padding: 3px 5px !important;
  text-align: center;
}

.ch-models-footer {
  display: flex;
  min-height: 44px;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 12px 0 0;
  color: var(--color-text-muted);
  font-size: 11px;
}

@media (max-width: 768px) {
  .ch-models-toolbar {
    align-items: stretch;
    flex-direction: column;
  }

  .ch-models-toolbar-actions,
  .ch-model-search,
  .ch-model-publish-filter {
    width: 100%;
  }

  .ch-models-toolbar-actions .btn-action {
    flex: 0 0 auto;
  }
}

.ch-model-cost {
  display: inline-flex;
  min-width: 0;
  flex-direction: column;
  align-items: center;
  gap: 4px;
}

.ch-availability-cell {
  display: inline-flex;
  min-width: 0;
  flex-direction: column;
  align-items: center;
  gap: 4px;
  cursor: help;
}

.ch-availability-badge {
  display: inline-flex;
  align-items: center;
  min-height: 20px;
  padding: 2px 7px;
  border: 1px solid transparent;
  border-radius: 10px;
  font-size: 10px;
  font-weight: 600;
  line-height: 1.35;
  white-space: nowrap;
}

.ch-availability-badge.is-active {
  color: #047857;
  border-color: rgba(16, 185, 129, 0.2);
  background: rgba(16, 185, 129, 0.09);
}

.ch-availability-badge.is-suspect {
  color: #a16207;
  border-color: rgba(217, 119, 6, 0.24);
  background: rgba(217, 119, 6, 0.08);
}

.ch-availability-badge.is-isolated {
  color: #b91c1c;
  border-color: rgba(220, 38, 38, 0.2);
  background: rgba(220, 38, 38, 0.07);
}

.ch-availability-badge.is-manual {
  color: #475569;
  border-color: rgba(100, 116, 139, 0.2);
  background: rgba(100, 116, 139, 0.07);
}

.ch-availability-detail {
  max-width: 100%;
  overflow: hidden;
  color: var(--color-text-muted);
  font-size: 10px;
  line-height: 1.35;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.ch-publish-test-cell {
  display: inline-flex;
  min-width: 0;
  flex-direction: column;
  align-items: center;
  gap: 4px;
}

.ch-sku-test-badge {
  display: inline-flex;
  align-items: center;
  min-height: 18px;
  padding: 1px 6px;
  border: 1px solid transparent;
  border-radius: 9px;
  font-size: 10px;
  font-weight: 600;
  line-height: 1.35;
  white-space: nowrap;
}

.ch-sku-test-badge.is-ok {
  color: #047857;
  border-color: rgba(16, 185, 129, 0.2);
  background: rgba(16, 185, 129, 0.09);
}

.ch-sku-test-badge.is-error {
  color: #b91c1c;
  border-color: rgba(220, 38, 38, 0.2);
  background: rgba(220, 38, 38, 0.07);
}

.ch-sku-test-badge.is-pending {
  color: #6d28d9;
  border-color: rgba(124, 58, 237, 0.18);
  background: rgba(124, 58, 237, 0.07);
}

.ch-model-inactive {
  display: inline-flex;
  margin-left: 6px;
  padding: 1px 6px;
  border-radius: 8px;
  background: rgba(100, 116, 139, 0.1);
  color: var(--color-text-muted);
  font-size: 10px;
  font-weight: 600;
  line-height: 1.45;
  vertical-align: middle;
}

.ch-cost-source {
  display: inline-flex;
  max-width: 100%;
  align-items: center;
  min-height: 18px;
  padding: 1px 6px;
  border: 1px solid transparent;
  border-radius: 9px;
  font-size: 10px;
  font-weight: 600;
  line-height: 1.35;
  white-space: nowrap;
  cursor: help;
}

.ch-cost-source.is-confirmed {
  border-color: rgba(16, 185, 129, 0.22);
  background: rgba(16, 185, 129, 0.09);
  color: #047857;
}

.ch-cost-source.is-reference {
  border-color: rgba(217, 119, 6, 0.22);
  background: rgba(217, 119, 6, 0.08);
  color: #a16207;
}

.ch-cost-source.is-pending {
  border-color: rgba(100, 116, 139, 0.18);
  background: rgba(100, 116, 139, 0.07);
  color: #64748b;
}

.ch-form-hint {
  margin-top: 5px;
  color: var(--color-text-muted);
  font-size: 11px;
  line-height: 1.55;
}

.ch-sku-config {
  margin: 2px 0 16px;
  padding: 12px;
  border: 1px solid rgba(124, 58, 237, 0.22);
  border-radius: 8px;
  background: var(--color-primary-bg);
}

.ch-sku-config-title {
  margin-bottom: 10px;
  color: var(--color-text-primary);
  font-size: 12px;
  font-weight: 700;
}

.ch-sku-config-title.is-subtitle {
  margin-top: 2px;
}

.ch-sku-duration-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 0 10px;
}

@media (max-width: 560px) {
  .ch-sku-duration-grid { grid-template-columns: 1fr; }
}

.ch-model-cost-confirm-note {
  margin-top: 4px;
  padding: 9px 10px;
  border: 1px solid rgba(16, 185, 129, 0.2);
  border-radius: 6px;
  background: rgba(16, 185, 129, 0.055);
  color: var(--color-text-secondary);
  font-size: 11px;
  line-height: 1.65;
}

.ch-model-cost-confirm-note strong {
  color: #047857;
}

.ch-form-section-hint {
  margin: -8px 0 16px;
}

.ch-channel-form-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 0 20px;
}

.ch-form-label-title {
  display: inline-flex;
  align-items: center;
  min-height: 18px;
  white-space: nowrap;
  gap: 5px;
}

.ch-form-label-tooltip {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 15px;
  height: 15px;
  border: 1px solid var(--color-border-hover);
  border-radius: 50%;
  color: var(--color-text-muted);
  font-size: 10px;
  font-weight: 700;
  line-height: 1;
  cursor: help;
  outline: none;
}

.ch-form-label-tooltip:focus-visible {
  border-color: var(--color-primary);
  box-shadow: 0 0 0 2px var(--color-primary-bg);
}

:global(.ch-connection-type-tooltip .ch-connection-type-help) {
  max-width: 420px;
  white-space: normal;
  line-height: 1.6;
}

:global(.ch-connection-type-tooltip .ch-connection-type-help p) {
  margin: 0;
}

:global(.ch-connection-type-tooltip .ch-connection-type-help p + p) {
  margin-top: 4px;
}

.ch-adapter-select :deep(.ds-trigger) {
  box-sizing: border-box;
  min-height: 36px;
  height: 36px;
  padding: 0 10px;
}

.ch-native-model-hint,
.ch-profile-readonly {
  border: 1px solid rgba(124, 58, 237, 0.18);
  border-radius: 6px;
  background: var(--color-primary-bg);
  color: var(--color-text-secondary);
  font-size: 12px;
  line-height: 1.65;
}

.ch-native-model-hint {
  padding: 10px 12px;
}

.ch-profile-readonly {
  min-height: 34px;
  box-sizing: border-box;
  display: flex;
  align-items: center;
  padding: 6px 10px;
  color: var(--color-primary);
  font-weight: 600;
}

.ch-auto-choice {
  justify-content: space-between;
  gap: 10px;
}

.ch-auto-choice small {
  flex: 0 0 auto;
  color: var(--color-text-muted);
  font-size: 11px;
  font-weight: 500;
}

.ch-user-entry {
  gap: 8px;
  color: var(--color-text-primary);
  font-weight: 500;
}

.ch-user-entry span {
  padding: 2px 6px;
  border-radius: 4px;
  background: rgba(124, 58, 237, 0.12);
  color: var(--color-primary);
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.03em;
}

.ch-user-entry code {
  color: var(--color-text-primary);
  font-size: 12px;
}

.ch-adapter-guide {
  display: grid;
  gap: 3px;
  margin: -4px 0 16px;
  padding: 9px 10px;
  border: 1px solid rgba(100, 116, 139, 0.18);
  border-radius: 7px;
  background: rgba(100, 116, 139, 0.045);
  color: var(--color-text-secondary);
  font-size: 11px;
  line-height: 1.55;
}

.ch-adapter-guide-title {
  color: var(--color-text-primary);
  font-weight: 700;
}

.ch-adapter-guide.is-ready {
  border-color: rgba(16, 185, 129, 0.22);
  background: rgba(16, 185, 129, 0.055);
}

.ch-adapter-guide.is-ready .ch-adapter-guide-title { color: #047857; }

.ch-adapter-guide.is-needs_adapter {
  border-color: rgba(217, 119, 6, 0.25);
  background: rgba(217, 119, 6, 0.055);
}

.ch-adapter-guide.is-needs_adapter .ch-adapter-guide-title { color: #b45309; }

.ds-tag-inline {
  display: inline-flex; align-items: center; gap: 4px;
  padding: 2px 10px; border-radius: 6px;
  background: var(--color-primary-bg); color: var(--color-primary);
  font-size: 12px; font-weight: 600;
}
.ds-tag-inline-close {
  cursor: pointer; font-size: 14px; line-height: 1; opacity: 0.6;
  transition: opacity 150ms;
}
.ds-tag-inline-close:hover { opacity: 1; }
</style>
