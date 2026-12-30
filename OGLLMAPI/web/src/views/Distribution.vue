<template>
  <div class="dark-page distribution-page">
    <div class="page-header distribution-header">
      <div>
        <h2 class="page-title">{{ t('distribution.title') }}</h2>
        <p class="page-desc">{{ t('distribution.subtitle') }}</p>
      </div>
    </div>

    <div class="overview-grid" :class="{ 'owner-overview-grid': isOwnerWorkspace }">
      <div v-for="card in overviewCards" :key="card.key" class="metric-card distribution-metric">
        <div class="metric-label">{{ card.label }}</div>
        <div class="metric-value">{{ card.value }}</div>
        <div class="metric-sub">{{ card.sub }}</div>
      </div>
    </div>

    <div class="content-card distribution-tabs" :class="{ 'owner-tabs': isOwnerWorkspace }">
      <button
        v-for="tab in tabs"
        :key="tab.value"
        :class="['tab-btn', { active: activeTab === tab.value }]"
        @click="activeTab = tab.value"
      >
        <el-icon><component :is="tab.icon" /></el-icon>
        <span>{{ tab.label }}</span>
        <b>{{ tabBadge(tab.value) }}</b>
      </button>
    </div>

    <section v-if="activeTab === 'sources'" class="tab-panel">
      <div v-if="!isOwnerWorkspace" class="content-card filter-card">
        <div class="card-body-pad">
          <div class="filters">
            <el-input
              v-model="sourceFilters.q"
              :placeholder="t('distribution.sources.searchPlaceholder')"
              clearable
              class="filter-item keyword"
              @keyup.enter="searchSources"
            />
            <DarkSelect v-model="sourceFilters.type" :options="sourceTypeOptions" :placeholder="t('distribution.fields.sourceType')" class="filter-item" />
            <DarkSelect v-model="sourceFilters.status" :options="statusOptions" :placeholder="t('distribution.fields.status')" class="filter-item" />
            <div class="filter-actions">
              <button class="filter-btn primary" @click="searchSources">
                <el-icon><Search /></el-icon>
                <span>{{ t('distribution.actions.query') }}</span>
              </button>
              <button class="filter-btn" @click="resetSourceFilters">{{ t('common.reset') }}</button>
            </div>
          </div>
        </div>
      </div>

      <div v-if="isOwnerWorkspace" class="owner-source-list">
        <div v-if="sourcesLoading" class="page-loading-skeleton" aria-busy="true" aria-label="正在加载推广来源">
          <el-skeleton :rows="5" animated />
        </div>
        <template v-else>
        <article v-for="row in sources" :key="row.id" class="owner-source-card">
          <div class="owner-source-head">
            <div class="source-avatar" :class="row.type">{{ sourceInitial(row) }}</div>
            <div class="owner-source-title">
              <h3 class="text-clip" :title="sourceName(row)">{{ sourceName(row) }}</h3>
              <div class="row-secondary">
                <span class="type-pill" :class="row.type">{{ typeText(row.type) }}</span>
                <span>{{ statusText(row.status) }}</span>
              </div>
            </div>
          </div>
          <div class="owner-source-code">
            <div>
              <span class="owner-source-label">{{ t('distribution.columns.refCode') }}</span>
              <strong class="cell-mono">{{ row.code?.ref_code || '-' }}</strong>
            </div>
            <div>
              <span class="owner-source-label">{{ t('distribution.columns.boundUsers') }}</span>
              <strong class="cell-mono">{{ row.bound_user_count || 0 }}</strong>
            </div>
            <div>
              <span class="owner-source-label">{{ t('distribution.columns.createdAt') }}</span>
              <strong class="cell-mono">{{ formatDateTime(row.created_at) || '-' }}</strong>
            </div>
          </div>
          <div class="owner-source-link text-clip" :title="row.code?.referral_link || t('distribution.messages.noReferralLink')">
            {{ row.code?.referral_link || t('distribution.messages.noReferralLink') }}
          </div>
          <div class="owner-source-actions">
            <button
              class="filter-btn primary"
              :disabled="row.status !== 'active' || !row.code?.referral_link"
              @click="copyLink(row)"
            >
              <el-icon><CopyDocument /></el-icon>
              <span>{{ t('distribution.actions.copyLink') }}</span>
            </button>
            <button
              class="filter-btn"
              :disabled="row.status !== 'active' || !row.code?.referral_link"
              @click="openQr(row)"
            >
              <el-icon><Grid /></el-icon>
              <span>{{ t('distribution.actions.qrCode') }}</span>
            </button>
          </div>
        </article>
        <div v-if="!sources.length" class="content-card owner-empty">
          {{ t('distribution.empty.sources') }}
        </div>
        </template>
      </div>

      <div v-else class="content-card">
        <div class="card-header">
          <div>
            <h3>{{ t('distribution.sources.title') }}</h3>
            <div class="card-sub">{{ t('distribution.sources.subtitle') }}</div>
          </div>
          <button v-if="canManageSources" class="filter-btn primary card-primary-action" @click="openSourceDialog()">
            <el-icon><Plus /></el-icon>
            <span>{{ t('distribution.sources.create') }}</span>
          </button>
        </div>
        <div class="card-body">
          <TableSkeleton v-if="sourcesLoading" :rows="6" :columns="[2, 1.4, 1, 1, 1.2, 1.4]" />
          <div v-else class="table-scroll">
            <table class="data-table distribution-table sources-table">
              <colgroup>
                <col class="col-source">
                <col class="col-code">
                <col class="col-bound">
                <col class="col-status">
                <col class="col-time">
                <col class="col-actions">
              </colgroup>
              <thead>
                <tr>
                  <th>{{ t('distribution.columns.source') }}</th>
                  <th>{{ t('distribution.columns.refCode') }}</th>
                  <th class="center">{{ t('distribution.columns.boundUsers') }}</th>
                  <th class="center">{{ t('distribution.columns.status') }}</th>
                  <th class="center">{{ t('distribution.columns.createdAt') }}</th>
                  <th class="center">{{ t('distribution.columns.actions') }}</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="row in pagedSources" :key="row.id" class="data-row">
                  <td>
                    <div class="source-cell">
                      <div class="source-avatar" :class="row.type">{{ sourceInitial(row) }}</div>
                      <div class="source-main">
                        <div class="row-primary text-clip" :title="sourceName(row)">{{ sourceName(row) }}</div>
                        <div class="row-secondary">
                          <span class="type-pill" :class="row.type">{{ typeText(row.type) }}</span>
                          <span class="text-clip" :title="sourceContact(row)">{{ sourceContact(row) }}</span>
                        </div>
                        <div class="row-secondary owner-line" :title="sourceOwnerText(row)">
                          {{ sourceOwnerText(row) }}
                        </div>
                      </div>
                    </div>
                  </td>
                  <td>
                    <div v-if="row.code" class="code-stack">
                      <div class="code-line">
                        <span class="cell-mono code-chip">{{ row.code.ref_code }}</span>
                      </div>
                    </div>
                    <button
                      v-if="!row.code && canManageSources"
                      class="btn-action"
                      :disabled="row.status !== 'active'"
                      :title="row.status === 'active' ? t('distribution.actions.generateCode') : t('distribution.messages.enableSourceBeforeActions')"
                      @click="createCode(row)"
                    >
                      <el-icon><Key /></el-icon>
                      <span>{{ t('distribution.actions.generateCode') }}</span>
                    </button>
                  </td>
                  <td class="center cell-mono">{{ row.bound_user_count || 0 }}</td>
                  <td class="center"><span class="status-pill" :class="row.status">{{ statusText(row.status) }}</span></td>
                  <td class="center cell-mono time-cell">{{ formatDateTime(row.created_at) || '-' }}</td>
                  <td class="center source-actions-cell">
                    <div class="row-actions source-row-actions">
                      <button
                        class="btn-action source-action"
                        :title="sourceQrActionTitle(row)"
                        :aria-label="sourceQrActionTitle(row)"
                        :disabled="row.status !== 'active' || !row.code?.referral_link"
                        @click="openQr(row)"
                      >
                        <el-icon><Grid /></el-icon>
                        <span>{{ t('distribution.actions.qrCode') }}</span>
                      </button>
                      <button
                        v-if="canManageSources"
                        class="btn-action source-action"
                        :title="row.status === 'active' ? t('distribution.actions.editSource') : t('distribution.messages.enableSourceBeforeActions')"
                        :aria-label="row.status === 'active' ? t('distribution.actions.editSource') : t('distribution.messages.enableSourceBeforeActions')"
                        :disabled="row.status !== 'active'"
                        @click="openSourceDialog(row)"
                      >
                        <el-icon><Edit /></el-icon>
                        <span>{{ t('common.edit') }}</span>
                      </button>
                      <button v-if="canManageSources && row.status === 'active'" class="btn-action source-action danger" @click="toggleSource(row, false)">
                        <el-icon><SwitchButton /></el-icon>
                        <span>{{ t('common.disable') }}</span>
                      </button>
                      <button v-else-if="canManageSources" class="btn-action source-action success" @click="toggleSource(row, true)">
                        <el-icon><SwitchButton /></el-icon>
                        <span>{{ t('common.enable') }}</span>
                      </button>
                      <span v-if="canManageSources" class="source-delete-wrap">
                        <button
                          :class="['btn-action source-action danger', { blocked: Boolean(sourceDeleteBlockedReason(row)) }]"
                          :aria-disabled="Boolean(sourceDeleteBlockedReason(row))"
                          :title="sourceDeleteBlockedReason(row) || t('common.delete')"
                          @click="deleteSource(row)"
                        >
                          <el-icon><Delete /></el-icon>
                          <span>{{ t('common.delete') }}</span>
                        </button>
                      </span>
                    </div>
                  </td>
                </tr>
                <tr v-if="!sources.length && !sourcesLoading">
                  <td colspan="6" class="table-empty">
                    <div class="empty-box">
                      <div class="empty-title">{{ t('distribution.empty.sources') }}</div>
                      <button v-if="canManageSources" class="filter-btn primary" @click="openSourceDialog()">{{ t('distribution.sources.createFirst') }}</button>
                    </div>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
          <div v-if="sourceTotalPages > 1" class="page-nav">
            <el-pagination
              v-model:current-page="sourcePage"
              :page-size="PAGE_SIZE"
              :total="sources.length"
              :pager-count="7"
              layout="total, prev, pager, next"
              small
              @current-change="changeSourcePage"
            />
          </div>
        </div>
      </div>
    </section>

    <section v-else-if="activeTab === 'attributions'" class="tab-panel">
      <div v-if="showAttributionFilters" class="content-card filter-card">
        <div class="card-body-pad">
          <div class="filters" :class="{ 'owner-user-filters': isOwnerWorkspace && !showAttributionSourceFilter }">
            <el-input
              v-model="attributionFilters.q"
              :placeholder="t('distribution.attributions.searchPlaceholder')"
              clearable
              class="filter-item keyword"
              @keyup.enter="loadAttributions(1)"
            />
            <DarkSelect v-if="showAttributionSourceFilter" v-model="attributionFilters.source_id" :options="sourceOptions" :placeholder="t('distribution.fields.source')" class="filter-item wide" />
            <div class="filter-actions">
              <button class="filter-btn primary" @click="loadAttributions(1)">
                <el-icon><Search /></el-icon>
                <span>{{ t('distribution.actions.query') }}</span>
              </button>
              <button class="filter-btn" @click="resetAttributionFilters">{{ t('common.reset') }}</button>
            </div>
          </div>
        </div>
      </div>

      <div class="content-card">
        <div class="card-header">
          <div>
            <h3>{{ attributionTitle }}</h3>
            <div class="card-sub">{{ attributionSubtitle }}</div>
          </div>
          <div class="card-count">{{ attributionCountText }}</div>
        </div>
        <div class="card-body">
          <TableSkeleton v-if="attributionsLoading" :rows="6" :columns="[1.6, 1.4, 1.2, 1.2, 1.4, 1.2]" />
          <div v-else class="table-scroll">
            <table :class="['data-table', 'distribution-table', 'attributions-table', { 'owner-attributions-table': isOwnerWorkspace }]">
              <colgroup v-if="isOwnerWorkspace">
                <col class="col-user">
                <col v-if="showAttributionSourceFilter" class="col-source">
                <col class="col-time">
                <col class="col-note">
                <col class="col-actions-sm">
              </colgroup>
              <colgroup v-else>
                <col class="col-user">
                <col class="col-source">
                <col class="col-ref">
                <col class="col-time">
                <col class="col-note">
                <col class="col-actions-sm">
              </colgroup>
              <thead>
                <tr v-if="isOwnerWorkspace">
                  <th>{{ t('distribution.columns.user') }}</th>
                  <th v-if="showAttributionSourceFilter">{{ t('distribution.columns.source') }}</th>
                  <th>{{ t('distribution.columns.joinedAt') }}</th>
                  <th>{{ t('distribution.columns.joinedBy') }}</th>
                  <th class="right">{{ t('distribution.columns.actions') }}</th>
                </tr>
                <tr v-else>
                  <th>{{ t('distribution.columns.user') }}</th>
                  <th>{{ t('distribution.columns.currentAttribution') }}</th>
                  <th>{{ t('distribution.columns.refCode') }}</th>
                  <th>{{ t('distribution.columns.effectiveAt') }}</th>
                  <th>{{ t('distribution.columns.lastAction') }}</th>
                  <th class="right">{{ t('distribution.columns.actions') }}</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="row in attributions" :key="row.user_id" class="data-row">
                  <td>
                    <div class="row-primary text-clip" :title="row.username || '-'">{{ row.username || '-' }}</div>
                    <div class="row-secondary text-clip" :title="row.email || '-'">{{ row.email || '-' }}</div>
                  </td>
                  <template v-if="isOwnerWorkspace">
                    <td v-if="showAttributionSourceFilter">
                      <div class="row-primary text-clip" :title="row.current_source_name || '-'">{{ row.current_source_name || '-' }}</div>
                      <div class="row-secondary text-clip" :title="row.current_ref_code || '-'">{{ row.current_ref_code || '-' }}</div>
                    </td>
                    <td class="cell-mono time-cell">{{ formatDateTime(ownerAttributionTime(row)) || '-' }}</td>
                    <td>
                      <div class="row-primary text-clip" :title="ownerAttributionMethod(row)">{{ ownerAttributionMethod(row) }}</div>
                      <div class="row-secondary note-line" :title="remarkText(row.remark)">{{ remarkText(row.remark) }}</div>
                    </td>
                  </template>
                  <td v-else>
                    <div class="row-primary text-clip" :title="row.current_source_name || t('distribution.common.unattributed')">{{ row.current_source_name || t('distribution.common.unattributed') }}</div>
                    <div class="row-secondary text-clip" :title="typeText(row.current_source_type)">{{ typeText(row.current_source_type) }}</div>
                  </td>
                  <td v-if="!isOwnerWorkspace" class="cell-mono">{{ row.current_ref_code || '-' }}</td>
                  <td v-if="!isOwnerWorkspace" class="cell-mono time-cell">{{ formatDateTime(row.current_effective_from) || '-' }}</td>
                  <td v-if="!isOwnerWorkspace">
                    <div class="row-primary text-clip" :title="operatorText(row.updated_by)">{{ operatorText(row.updated_by) }}</div>
                    <div class="row-secondary note-line" :title="remarkText(row.remark)">{{ remarkText(row.remark) }}</div>
                  </td>
                  <td class="right">
                    <div class="row-actions">
                      <button v-if="canManageAttributions" class="btn-action" @click="openBindDialog(row)">
                        <el-icon><Connection /></el-icon>
                        <span>{{ row.current_source_id ? t('distribution.actions.rebind') : t('distribution.actions.bind') }}</span>
                      </button>
                      <button class="btn-action" @click="openHistory(row)">
                        <el-icon><Clock /></el-icon>
                        <span>{{ t('distribution.actions.history') }}</span>
                      </button>
                      <button v-if="canManageAttributions && row.current_source_id" class="btn-action danger" @click="deleteAttribution(row)">
                        <el-icon><Delete /></el-icon>
                        <span>{{ t('common.delete') }}</span>
                      </button>
                    </div>
                  </td>
                </tr>
                <tr v-if="!attributions.length && !attributionsLoading">
                  <td colspan="6" class="table-empty">{{ t('distribution.empty.users') }}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <div v-if="attributionTotalPages > 1" class="page-nav">
            <el-pagination
              v-model:current-page="attributionPage"
              :page-size="PAGE_SIZE"
              :total="attributionTotal"
              :pager-count="7"
              layout="total, prev, pager, next"
              small
              @current-change="loadAttributions"
            />
          </div>
        </div>
      </div>
    </section>

    <section v-else-if="activeTab === 'sales'" class="tab-panel">
      <ReportFilters
        :filters="salesFilters"
        :sources="salesSourceOptions"
        :show-source-filter="showSalesSourceFilter"
        mode="sales"
        @search="searchSalesReport"
        @reset="resetSalesFilters"
        @export="exportSales"
      />
      <ReportSummary :items="salesSummary" :rows="salesItems" mode="sales" />
      <RevenueTable
        :items="pagedSalesItems"
        :loading="salesLoading"
        :page="salesPage"
        :page-size="PAGE_SIZE"
        :total="salesItems.length"
        mode="sales"
        @page-change="changeSalesPage"
      />
    </section>

    <section v-else-if="activeTab === 'partner'" class="tab-panel">
      <ReportFilters
        :filters="partnerFilters"
        :sources="partnerSourceOptions"
        :event-options="partnerEventOptions"
        :show-source-filter="showPartnerSourceFilter"
        mode="partner"
        @search="searchPartnerReport"
        @reset="resetPartnerFilters"
        @export="exportPartner"
      />
      <ReportSummary :items="partnerSummary" :rows="partnerItems" mode="partner" />
    </section>

    <section v-else-if="activeTab === 'settlements'" class="tab-panel">
      <div class="content-card filter-card settlement-filter-card">
        <div class="card-body-pad">
          <div class="filters settlement-filters" :class="{ 'without-source': !showSettlementSourceFilter }">
            <DarkSelect v-if="showSettlementSourceFilter" v-model="settlementFilters.source_id" :options="partnerSourceOptions" :placeholder="t('distribution.fields.partnerSource')" class="filter-item wide" />
            <el-date-picker v-model="settlementFilters.period" type="month" value-format="YYYY-MM" :placeholder="t('distribution.fields.settlementMonth')" class="filter-item" />
            <DarkSelect v-model="settlementFilters.status" :options="settlementStatusOptions" :placeholder="t('distribution.fields.settlementStatus')" class="filter-item" />
            <div class="filter-actions settlement-filter-actions">
              <button class="filter-btn primary" @click="searchSettlements">
                <el-icon><Search /></el-icon>
                <span>{{ t('distribution.actions.query') }}</span>
              </button>
              <button class="filter-btn" @click="resetSettlementFilters">{{ t('common.reset') }}</button>
            </div>
          </div>
        </div>
      </div>

      <div class="content-card">
        <div class="card-header">
          <div>
            <h3>{{ t('distribution.settlements.title') }}</h3>
            <div class="card-sub">{{ t('distribution.settlements.subtitle') }}</div>
          </div>
          <button v-if="canManageSettlements" class="filter-btn primary card-primary-action" @click="openGenerateSettlement">
            <el-icon><Tickets /></el-icon>
            <span>{{ t('distribution.settlements.generate') }}</span>
          </button>
        </div>
        <div class="card-body">
          <TableSkeleton v-if="settlementsLoading" :rows="6" :columns="[1.6, 1.2, 1.2, 1.2, 1.2, 1.2, 1, 1.2, 1.2]" />
          <div v-else class="table-scroll">
            <table class="data-table distribution-table settlements-table">
              <colgroup>
                <col class="col-source">
                <col class="col-period">
                <col class="col-money">
                <col class="col-money">
                <col class="col-money">
                <col class="col-money">
                <col class="col-status">
                <col class="col-time">
                <col class="col-actions">
              </colgroup>
              <thead>
                <tr>
                  <th>{{ t('distribution.columns.channel') }}</th>
                  <th>{{ t('distribution.columns.period') }}</th>
                  <th class="right">{{ t('distribution.columns.commissionableIncome') }}</th>
                  <th class="right">{{ t('distribution.columns.payableCommission') }}</th>
                  <th class="right">{{ t('distribution.columns.carryIn') }}</th>
                  <th class="right">{{ t('distribution.columns.payableAmount') }}</th>
                  <th>{{ t('distribution.columns.status') }}</th>
                  <th>{{ t('distribution.columns.generatedAt') }}</th>
                  <th class="right">{{ t('distribution.columns.actions') }}</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="row in pagedSettlements" :key="row.id" class="data-row">
                  <td>
                    <div class="row-primary text-clip" :title="row.source_name || row.source_id">{{ row.source_name || row.source_id }}</div>
                    <div class="row-secondary">{{ percentText(row.commission_rate) }}</div>
                  </td>
                  <td class="cell-mono">{{ row.period }}</td>
                  <td class="right cell-mono">¥{{ money(row.revenue_amount) }}</td>
                  <td class="right cell-mono amount-strong">¥{{ money(row.final_amount) }}</td>
                  <td class="right cell-mono">¥{{ money(row.carry_in_amount) }}</td>
                  <td class="right cell-mono amount-strong">¥{{ money(row.payable_amount || row.final_amount) }}</td>
                  <td><span class="status-pill" :class="row.status">{{ settlementStatusText(row.status) }}</span></td>
                  <td class="cell-mono time-cell">{{ formatDateTime(row.generated_at) || '-' }}</td>
                  <td class="right">
                    <div class="row-actions">
                      <button class="btn-action" @click="openSettlementDetail(row)">
                        <el-icon><View /></el-icon>
                        <span>{{ t('distribution.actions.details') }}</span>
                      </button>
                      <button v-if="canManageSettlements && row.status === 'draft'" class="btn-action" @click="confirmSettlement(row)">{{ t('distribution.actions.confirm') }}</button>
                      <button v-if="canDeferSettlement(row)" class="btn-action" @click="deferSettlement(row)">{{ t('distribution.actions.defer') }}</button>
                      <button v-if="canPaySettlement(row)" class="btn-action" @click="markPaid(row)">{{ t('distribution.actions.markPaid') }}</button>
                      <button v-if="canManageSettlements && row.status === 'draft'" class="btn-action danger" @click="voidSettlement(row)">{{ t('distribution.actions.void') }}</button>
                      <button v-if="canManageSettlements && row.status === 'void'" class="btn-action danger" @click="deleteSettlement(row)">
                        <el-icon><Delete /></el-icon>
                        <span>{{ t('common.delete') }}</span>
                      </button>
                      <button class="btn-action" @click="exportDistributionSettlement(row.id)">
                        <el-icon><Download /></el-icon>
                        <span>{{ t('distribution.actions.export') }}</span>
                      </button>
                    </div>
                  </td>
                </tr>
              </tbody>
            </table>
            <div v-if="!settlements.length && !settlementsLoading" class="settlement-empty-state">{{ t('distribution.empty.settlements') }}</div>
          </div>
          <div v-if="settlementTotalPages > 1" class="page-nav">
            <el-pagination
              v-model:current-page="settlementPage"
              :page-size="PAGE_SIZE"
              :total="settlements.length"
              :pager-count="7"
              layout="total, prev, pager, next"
              small
              @current-change="changeSettlementPage"
            />
          </div>
        </div>
      </div>
    </section>

    <el-dialog v-model="sourceDialogVisible" :title="editingSource ? t('distribution.dialogs.editSource') : t('distribution.dialogs.createSource')" width="720px" destroy-on-close>
      <el-form :model="sourceForm" label-position="top" class="dialog-form">
        <div class="form-grid">
          <el-form-item :label="t('distribution.fields.sourceType')">
            <DarkSelect v-model="sourceForm.type" :options="sourceTypeOptions" :disabled="Boolean(editingSource)" :filterable="false" style="width:100%" />
          </el-form-item>
          <el-form-item :label="t('distribution.fields.name')">
            <el-input v-model="sourceForm.name" :placeholder="t('distribution.sources.namePlaceholder')" maxlength="100" show-word-limit />
          </el-form-item>
        </div>
        <el-form-item :label="t('distribution.fields.owner')">
          <DarkSelect v-model="sourceForm.owner_user_id" :options="sourceOwnerOptions" style="width:100%" />
          <div class="form-hint">{{ sourceOwnerHint }}</div>
        </el-form-item>
        <div class="form-section-title">{{ t('distribution.sources.backupContactTitle') }}</div>
        <div class="form-hint contact-section-hint">{{ t('distribution.sources.backupContactHint') }}</div>
        <div class="form-grid">
          <el-form-item :label="t('distribution.fields.backupContactName')">
            <el-input v-model="sourceForm.contact_name" :placeholder="t('distribution.sources.backupContactNamePlaceholder')" />
          </el-form-item>
          <el-form-item :label="t('distribution.fields.backupContactPhone')">
            <el-input v-model="sourceForm.contact_phone" :placeholder="t('distribution.sources.backupContactPhonePlaceholder')" />
          </el-form-item>
        </div>
        <div class="form-grid">
          <el-form-item :label="t('distribution.fields.backupContactEmail')">
            <el-input v-model="sourceForm.contact_email" :placeholder="t('distribution.sources.backupContactEmailPlaceholder')" />
          </el-form-item>
          <el-form-item :label="t('distribution.fields.partnerCommissionRate')">
            <div class="readonly-field control-height">
              <span>{{ sourceForm.type === 'partner_channel' ? t('distribution.common.modelRule') : t('distribution.common.notRequired') }}</span>
            </div>
          </el-form-item>
        </div>
        <template v-if="sourceForm.type === 'partner_channel'">
          <div class="optional-section-card">
            <button type="button" class="optional-section-toggle" @click="toggleSourcePayoutPanel">
              <span>
                <strong>{{ t('distribution.payout.title') }}</strong>
                <small>{{ t('distribution.payout.optionalHint') }}</small>
              </span>
              <b>{{ payoutPanelOpen ? t('distribution.actions.collapse') : t('distribution.actions.expand') }}</b>
            </button>
            <div v-if="payoutPanelOpen" class="optional-section-body">
              <div class="form-grid">
                <el-form-item :label="t('distribution.payout.recipientType')">
                  <DarkSelect v-model="sourceForm.payout_recipient_type" :options="payoutRecipientOptions" style="width:100%" />
                </el-form-item>
                <el-form-item :label="t('distribution.payout.recipientName')">
                  <el-input v-model="sourceForm.payout_recipient_name" maxlength="120" />
                </el-form-item>
              </div>
              <div class="form-grid payout-method-grid">
                <el-form-item :label="t('distribution.payout.accountType')">
                  <div class="readonly-field control-height">
                    <span>{{ t('distribution.payout.accountBank') }}</span>
                  </div>
                </el-form-item>
                <el-form-item :label="t('distribution.payout.bankName')">
                  <el-input v-model="sourceForm.payout_bank_name" maxlength="120" />
                </el-form-item>
                <div class="form-hint payout-method-hint">{{ t('distribution.payout.bankOnlyHint') }}</div>
              </div>
              <div class="form-grid">
                <el-form-item :label="t('distribution.payout.accountNo')">
                  <el-input v-model="sourceForm.payout_account_no" maxlength="120" />
                </el-form-item>
                <el-form-item :label="t('distribution.payout.taxId')">
                  <el-input v-model="sourceForm.payout_tax_id" maxlength="100" />
                </el-form-item>
              </div>
              <div v-if="sourceForm.payout_recipient_type === 'individual'" class="form-grid">
                <el-form-item :label="t('distribution.payout.identityType')">
                  <DarkSelect v-model="sourceForm.payout_identity_type" :options="identityTypeOptions" style="width:100%" />
                </el-form-item>
                <el-form-item :label="t('distribution.payout.identityNo')">
                  <el-input v-model="sourceForm.payout_identity_no" maxlength="120" />
                </el-form-item>
              </div>
              <div class="form-grid">
                <el-form-item :label="t('distribution.payout.invoiceRequired')">
                  <el-checkbox v-model="sourceForm.invoice_required">{{ t('distribution.payout.invoiceRequiredHint') }}</el-checkbox>
                </el-form-item>
                <el-form-item v-if="sourceForm.payout_recipient_type === 'individual'" :label="t('distribution.payout.identityVerified')">
                  <el-checkbox v-model="sourceForm.payout_identity_verified">{{ t('distribution.payout.identityVerifiedHint') }}</el-checkbox>
                </el-form-item>
              </div>
              <el-form-item :label="t('distribution.payout.note')">
                <el-input v-model="sourceForm.payout_note" type="textarea" :rows="2" maxlength="500" show-word-limit />
              </el-form-item>
            </div>
          </div>
        </template>
        <el-form-item :label="t('distribution.fields.status')">
          <DarkSelect v-model="sourceForm.status" :options="statusOptions" :filterable="false" style="width:100%" />
        </el-form-item>
        <el-form-item :label="t('distribution.fields.remark')">
          <el-input v-model="sourceForm.remark" type="textarea" :rows="3" maxlength="500" show-word-limit />
        </el-form-item>
      </el-form>
      <template #footer>
        <button class="filter-btn" @click="sourceDialogVisible = false">{{ t('common.cancel') }}</button>
        <button class="filter-btn primary" :disabled="sourceSaving" @click="saveSource">
          {{ sourceSaving ? t('distribution.actions.saving') : t('common.save') }}
        </button>
      </template>
    </el-dialog>

    <el-dialog v-model="qrDialogVisible" :title="t('distribution.dialogs.qrCode')" width="560px" destroy-on-close @opened="renderPoster">
      <div class="poster-preview">
        <div class="poster-frame"><canvas ref="posterCanvas"></canvas></div>
        <div class="poster-code-text cell-mono">{{ qrTarget?.code?.ref_code }}</div>
        <div class="poster-link">{{ qrTarget?.code?.referral_link }}</div>
      </div>
      <template #footer>
        <button class="filter-btn" @click="copyLink(qrTarget)">
          <el-icon><CopyDocument /></el-icon>
          <span>{{ t('distribution.actions.copyLink') }}</span>
        </button>
        <button class="filter-btn primary" @click="downloadQr">
          <el-icon><Download /></el-icon>
          <span>{{ t('distribution.actions.downloadPng') }}</span>
        </button>
      </template>
    </el-dialog>

    <el-dialog v-model="bindDialogVisible" :title="bindTarget?.current_source_id ? t('distribution.dialogs.rebind') : t('distribution.dialogs.bind')" width="560px" destroy-on-close>
      <el-form :model="bindForm" label-position="top" class="dialog-form">
        <el-form-item :label="t('distribution.columns.user')">
          <div class="readonly-field">
            <span>{{ bindTarget?.username || '-' }}</span>
            <span>{{ bindTarget?.email || '-' }}</span>
          </div>
        </el-form-item>
        <el-form-item :label="t('distribution.fields.source')">
          <DarkSelect v-model="bindForm.source_id" :options="sourceOptions" style="width:100%" />
        </el-form-item>
        <el-form-item :label="t('distribution.fields.reason')">
          <el-input v-model="bindForm.reason" type="textarea" :rows="3" maxlength="500" show-word-limit :placeholder="t('distribution.attributions.reasonPlaceholder')" />
        </el-form-item>
      </el-form>
      <template #footer>
        <button class="filter-btn" @click="bindDialogVisible = false">{{ t('common.cancel') }}</button>
        <button class="filter-btn primary" :disabled="bindSaving" @click="saveBind">{{ bindSaving ? t('distribution.actions.submitting') : t('distribution.actions.submit') }}</button>
      </template>
    </el-dialog>

    <el-dialog v-model="historyVisible" :title="t('distribution.dialogs.history')" width="820px" destroy-on-close>
      <div class="table-scroll dialog-table">
        <table class="data-table compact">
          <thead><tr><th>{{ t('distribution.columns.type') }}</th><th>{{ t('distribution.columns.oldSource') }}</th><th>{{ t('distribution.columns.newSource') }}</th><th>{{ t('distribution.columns.operator') }}</th><th>{{ t('distribution.fields.reason') }}</th><th>{{ t('distribution.columns.time') }}</th></tr></thead>
          <tbody>
            <tr v-for="row in histories" :key="row.id" class="data-row">
              <td>{{ changeTypeText(row.change_type) }}</td>
              <td>{{ row.old_source_name || '-' }}</td>
              <td>{{ row.new_source_name || '-' }}</td>
              <td>{{ operatorText(row.operator) }}</td>
              <td class="note-line" :title="remarkText(row.reason)">{{ remarkText(row.reason) }}</td>
              <td class="cell-mono">{{ formatDateTime(row.created_at) || '-' }}</td>
            </tr>
            <tr v-if="!histories.length"><td colspan="6" class="table-empty">{{ t('distribution.empty.history') }}</td></tr>
          </tbody>
        </table>
      </div>
    </el-dialog>

    <el-dialog v-model="generateVisible" :title="t('distribution.dialogs.generateSettlement')" width="520px" destroy-on-close>
      <el-form :model="generateForm" label-position="top" class="dialog-form">
        <el-form-item :label="t('distribution.fields.partnerSource')">
          <DarkSelect v-model="generateForm.source_id" :options="partnerSourceOptions" style="width:100%" />
        </el-form-item>
        <el-form-item :label="t('distribution.fields.settlementMonth')">
          <el-date-picker v-model="generateForm.period" type="month" value-format="YYYY-MM" style="width:100%" />
        </el-form-item>
        <el-form-item :label="t('distribution.fields.remark')">
          <el-input v-model="generateForm.remark" type="textarea" :rows="3" maxlength="500" show-word-limit />
        </el-form-item>
      </el-form>
      <template #footer>
        <button class="filter-btn" @click="generateVisible = false">{{ t('common.cancel') }}</button>
        <button class="filter-btn primary" :disabled="generateSaving" @click="generateSettlement">{{ generateSaving ? t('distribution.actions.generating') : t('distribution.actions.generate') }}</button>
      </template>
    </el-dialog>

    <el-dialog v-model="settlementDetailVisible" :title="t('distribution.dialogs.settlementDetail')" width="940px" destroy-on-close>
      <div v-if="settlementDetail" class="settlement-meta">
        <div><span>{{ t('distribution.columns.channel') }}</span><strong>{{ settlementDetail.source_name }}</strong></div>
        <div><span>{{ t('distribution.columns.period') }}</span><strong>{{ settlementDetail.period }}</strong></div>
        <div><span>{{ t('distribution.columns.commissionableIncome') }}</span><strong>¥{{ money(settlementDetail.revenue_amount) }}</strong></div>
        <div><span>{{ t('distribution.columns.payableCommission') }}</span><strong>¥{{ money(settlementDetail.final_amount) }}</strong></div>
        <div><span>{{ t('distribution.columns.carryIn') }}</span><strong>¥{{ money(settlementDetail.carry_in_amount) }}</strong></div>
        <div><span>{{ t('distribution.columns.payableAmount') }}</span><strong>¥{{ money(settlementDetail.payable_amount || settlementDetail.final_amount) }}</strong></div>
        <div><span>{{ t('distribution.columns.taxWithholding') }}</span><strong>¥{{ money(settlementDetail.tax_withholding_amount) }}</strong></div>
        <div><span>{{ t('distribution.columns.actualPaid') }}</span><strong>¥{{ money(settlementDetail.actual_paid_amount) }}</strong></div>
        <div><span>{{ t('distribution.payment.referenceNo') }}</span><strong>{{ settlementDetail.payment_reference_no || '-' }}</strong></div>
        <div><span>{{ t('distribution.invoice.status') }}</span><strong>{{ invoiceStatusText(settlementDetail.invoice_status) }}</strong></div>
      </div>
      <div v-if="settlementDetail && settlementFlowHint(settlementDetail)" class="settlement-flow-hint" :class="settlementDetail.status">
        {{ settlementFlowHint(settlementDetail) }}
      </div>
      <div v-if="settlementDetail" class="attachment-panel">
        <div class="attachment-panel-header">
          <strong>{{ t('distribution.attachment.title') }}</strong>
          <div v-if="canUploadSettlementAttachment(settlementDetail)" class="attachment-actions">
            <label class="upload-chip">
              <input type="file" accept=".pdf,image/png,image/jpeg" @change="uploadSettlementAttachment($event, 'payment_voucher', 'detail')" />
              {{ t('distribution.attachment.uploadVoucher') }}
            </label>
            <label class="upload-chip">
              <input type="file" accept=".pdf,image/png,image/jpeg" @change="uploadSettlementAttachment($event, 'invoice', 'detail')" />
              {{ t('distribution.attachment.uploadInvoice') }}
            </label>
          </div>
        </div>
        <div v-if="settlementDetail.attachments?.length" class="attachment-list">
          <div v-for="attachment in settlementDetail.attachments" :key="attachment.id" class="attachment-item">
            <span>{{ attachmentTypeText(attachment.attachment_type) }}</span>
            <button class="attachment-name" @click="downloadSettlementAttachment(attachment)">{{ attachment.file_name }}</button>
            <button v-if="canManageSettlements && settlementDetail.status !== 'paid'" class="btn-action danger" @click="removeSettlementAttachment(attachment)">{{ t('common.delete') }}</button>
          </div>
        </div>
        <div v-else class="attachment-empty">{{ t('distribution.attachment.empty') }}</div>
      </div>
      <div class="table-scroll dialog-table">
        <table class="data-table compact">
          <thead><tr><th>{{ t('distribution.columns.user') }}</th><th>{{ t('distribution.columns.event') }}</th><th>{{ t('distribution.columns.referenceNo') }}</th><th class="right">{{ t('distribution.columns.commissionable') }}</th><th>{{ t('distribution.columns.rate') }}</th><th class="right">{{ t('distribution.columns.commission') }}</th><th>{{ t('distribution.columns.occurredAt') }}</th></tr></thead>
          <tbody>
            <tr v-for="line in settlementDetail?.lines || []" :key="line.id" class="data-row">
              <td>
                <div class="row-primary text-clip" :title="line.username || line.user_id">{{ line.username || line.user_id }}</div>
                <div class="row-secondary text-clip" :title="line.email || ''">{{ line.email || '' }}</div>
              </td>
              <td>{{ eventText(line.event_type) }}</td>
              <td class="cell-mono subtle-id" :title="line.reference_no || '-'">{{ shortReferenceNo(line.reference_no) }}</td>
              <td class="right cell-mono">¥{{ money(line.commissionable_amount) }}</td>
              <td>{{ percentText(line.commission_rate) }}</td>
              <td class="right cell-mono">¥{{ money(line.commission_amount) }}</td>
              <td class="cell-mono">{{ formatDateTime(line.occurred_at) || '-' }}</td>
            </tr>
            <tr v-if="!(settlementDetail?.lines || []).length"><td colspan="7" class="table-empty">{{ t('distribution.empty.details') }}</td></tr>
          </tbody>
        </table>
      </div>
    </el-dialog>

    <el-dialog v-model="paymentVisible" :title="t('distribution.dialogs.markPaid')" width="720px" destroy-on-close>
      <div v-if="paymentTarget" class="payment-dialog">
        <div class="settlement-meta compact">
          <div><span>{{ t('distribution.columns.channel') }}</span><strong>{{ paymentTarget.source_name }}</strong></div>
          <div><span>{{ t('distribution.columns.period') }}</span><strong>{{ paymentTarget.period }}</strong></div>
          <div><span>{{ t('distribution.columns.payableAmount') }}</span><strong>¥{{ money(paymentPayableAmount()) }}</strong></div>
          <div><span>{{ t('distribution.columns.actualPaid') }}</span><strong>¥{{ money(paymentActualAmount()) }}</strong></div>
        </div>
        <el-form :model="paymentForm" label-position="top" class="dialog-form">
          <div class="form-grid">
            <el-form-item :label="t('distribution.columns.taxWithholding')">
              <el-input-number v-model="paymentForm.tax_withholding_amount" :min="0" :max="paymentPayableAmount()" :precision="2" style="width:100%" />
            </el-form-item>
            <el-form-item :label="t('distribution.payment.method')">
              <DarkSelect v-model="paymentForm.payment_method" :options="paymentMethodOptions" :filterable="false" style="width:100%" />
            </el-form-item>
          </div>
          <div class="form-grid">
            <el-form-item :label="t('distribution.payment.referenceNo')">
              <el-input v-model="paymentForm.payment_reference_no" maxlength="120" />
            </el-form-item>
            <el-form-item :label="t('distribution.invoice.status')">
              <DarkSelect v-model="paymentForm.invoice_status" :options="invoiceStatusOptions" :filterable="false" style="width:100%" />
            </el-form-item>
          </div>
          <div class="form-grid">
            <el-form-item :label="t('distribution.invoice.no')">
              <el-input v-model="paymentForm.invoice_no" maxlength="120" />
            </el-form-item>
            <el-form-item :label="t('distribution.payment.remark')">
              <el-input v-model="paymentForm.payment_remark" maxlength="300" />
            </el-form-item>
          </div>
        </el-form>
        <div class="attachment-panel">
          <div class="attachment-panel-header">
            <strong>{{ t('distribution.attachment.requiredTitle') }}</strong>
            <div class="attachment-actions">
              <label class="upload-chip" :class="{ missing: !hasAttachment(paymentTarget, 'payment_voucher') }">
                <input type="file" accept=".pdf,image/png,image/jpeg" @change="uploadSettlementAttachment($event, 'payment_voucher', 'payment')" />
                {{ hasAttachment(paymentTarget, 'payment_voucher') ? t('distribution.attachment.replaceVoucher') : t('distribution.attachment.uploadVoucher') }}
              </label>
              <label v-if="settlementRequiresInvoice(paymentTarget)" class="upload-chip" :class="{ missing: !hasAttachment(paymentTarget, 'invoice') }">
                <input type="file" accept=".pdf,image/png,image/jpeg" @change="uploadSettlementAttachment($event, 'invoice', 'payment')" />
                {{ hasAttachment(paymentTarget, 'invoice') ? t('distribution.attachment.replaceInvoice') : t('distribution.attachment.uploadInvoice') }}
              </label>
            </div>
          </div>
          <div v-if="paymentTarget.attachments?.length" class="attachment-list">
            <div v-for="attachment in paymentTarget.attachments" :key="attachment.id" class="attachment-item">
              <span>{{ attachmentTypeText(attachment.attachment_type) }}</span>
              <button class="attachment-name" @click="downloadSettlementAttachment(attachment)">{{ attachment.file_name }}</button>
            </div>
          </div>
          <div v-else class="attachment-empty">{{ t('distribution.attachment.empty') }}</div>
        </div>
      </div>
      <template #footer>
        <button class="filter-btn" @click="paymentVisible = false">{{ t('common.cancel') }}</button>
        <button class="filter-btn primary" :disabled="paymentSaving || attachmentUploading" @click="submitPayment">
          {{ paymentSaving ? t('distribution.actions.submitting') : t('distribution.actions.markPaid') }}
        </button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import TableSkeleton from '../components/TableSkeleton.vue'
import { computed, defineComponent, h, nextTick, onMounted, reactive, ref, resolveComponent, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage, ElMessageBox } from 'element-plus'
import { ArrowDown, ArrowRight, CopyDocument, Download, RefreshLeft, Search } from '@element-plus/icons-vue'
import DarkSelect from '../components/DarkSelect.vue'
import { formatServerDateTime } from '../utils/datetime'
import { downloadReferralPoster, REFERRAL_POSTER_TYPES, renderReferralPoster } from '../utils/referral-poster'
import {
  bindDistributionAttribution,
  confirmDistributionSettlement,
  createDistributionCode,
  createDistributionSource,
  deleteDistributionAttribution,
  deleteDistributionSettlementAttachment,
  deleteDistributionSettlement,
  deleteDistributionSource,
  deferDistributionSettlement,
  disableDistributionSource,
  downloadDistributionSettlementAttachment,
  enableDistributionSource,
  exportDistributionSettlement,
  exportPartnerRevenueReport,
  exportSalesPerformanceReport,
  generateDistributionSettlement,
  getApiErrorMessage,
  getDistributionAttributionHistory,
  getDistributionAttributions,
  getDistributionSettlementDetail,
  getDistributionSettlements,
  getDistributionSources,
  getUsers,
  getPartnerRevenueReport,
  getSalesPerformanceReport,
  markDistributionSettlementPaid,
  rebindDistributionAttribution,
  updateDistributionSource,
  uploadDistributionSettlementAttachment,
  voidDistributionSettlement,
} from '../api'
import { useUserStore } from '../stores/user'

const PAGE_SIZE = 10
const { t } = useI18n()
const userStore = useUserStore()

const permissions = computed(() => userStore.distributionPermissions || {})
const canViewSales = computed(() => userStore.isSuperAdmin || Boolean(permissions.value.can_view_sales))
const canViewPartner = computed(() => userStore.isSuperAdmin || Boolean(permissions.value.can_view_partner))
const canViewSettlements = computed(() => userStore.isSuperAdmin || Boolean(permissions.value.can_view_settlements))
const canManageSources = computed(() => userStore.isSuperAdmin || Boolean(permissions.value.can_manage_sources))
const canManageAttributions = computed(() => userStore.isSuperAdmin || Boolean(permissions.value.can_manage_attributions))
const canManageSettlements = computed(() => userStore.isSuperAdmin || Boolean(permissions.value.can_manage_settlements))
const canExportDistribution = computed(() => userStore.isSuperAdmin || Boolean(permissions.value.can_export))
const distributionRole = computed(() => userStore.user?.distribution_role || '')
const isOwnerWorkspace = computed(() => (
  !userStore.isSuperAdmin
  && ['sales_rep', 'channel_owner'].includes(distributionRole.value)
))

function distributionTabLabel(value) {
  if (!isOwnerWorkspace.value) {
    return {
      sources: t('distribution.tabs.sources'),
      attributions: t('distribution.tabs.attributions'),
      sales: t('distribution.tabs.sales'),
      partner: t('distribution.tabs.partner'),
      settlements: t('distribution.tabs.settlements'),
    }[value]
  }
  return {
    sources: distributionRole.value === 'channel_owner' ? t('distribution.tabs.myChannel') : t('distribution.tabs.mySources'),
    attributions: distributionRole.value === 'channel_owner' ? t('distribution.tabs.channelUsers') : t('distribution.tabs.myUsers'),
    sales: t('distribution.tabs.mySales'),
    partner: t('distribution.tabs.channelRevenue'),
    settlements: t('distribution.tabs.settlements'),
  }[value]
}

const tabs = computed(() => [
  { value: 'sources', label: distributionTabLabel('sources'), icon: 'Share', visible: true },
  { value: 'attributions', label: distributionTabLabel('attributions'), icon: 'UserFilled', visible: true },
  { value: 'sales', label: distributionTabLabel('sales'), icon: 'TrendCharts', visible: canViewSales.value },
  { value: 'partner', label: distributionTabLabel('partner'), icon: 'Money', visible: canViewPartner.value },
  { value: 'settlements', label: distributionTabLabel('settlements'), icon: 'Tickets', visible: canViewSettlements.value },
].filter(tab => tab.visible))
const sourceTypeOptions = computed(() => [
  { value: 'sales_rep', label: t('distribution.sourceTypes.salesRep') },
  { value: 'partner_channel', label: t('distribution.sourceTypes.partnerChannel') },
])
const statusOptions = computed(() => [
  { value: 'active', label: t('distribution.status.active') },
  { value: 'inactive', label: t('distribution.status.inactive') },
])
const settlementStatusOptions = computed(() => [
  { value: 'draft', label: t('distribution.settlementStatus.draft') },
  { value: 'confirmed', label: t('distribution.settlementStatus.confirmed') },
  { value: 'deferred', label: t('distribution.settlementStatus.deferred') },
  { value: 'paid', label: t('distribution.settlementStatus.paid') },
  { value: 'void', label: t('distribution.settlementStatus.void') },
])
const payoutRecipientOptions = computed(() => [
  { value: 'company', label: t('distribution.payout.recipientCompany') },
  { value: 'individual', label: t('distribution.payout.recipientIndividual') },
])
const identityTypeOptions = computed(() => [
  { value: 'id_card', label: t('distribution.payout.identityIdCard') },
  { value: 'passport', label: t('distribution.payout.identityPassport') },
  { value: 'other', label: t('distribution.payout.identityOther') },
])
const paymentMethodOptions = computed(() => [
  { value: 'bank_transfer', label: t('distribution.payment.methodBank') },
  { value: 'alipay', label: t('distribution.payment.methodAlipay') },
  { value: 'wechat', label: t('distribution.payment.methodWechat') },
  { value: 'other', label: t('distribution.payment.methodOther') },
])
const invoiceStatusOptions = computed(() => [
  { value: 'not_required', label: t('distribution.invoice.notRequired') },
  { value: 'pending', label: t('distribution.invoice.pending') },
  { value: 'received', label: t('distribution.invoice.received') },
  { value: 'exception', label: t('distribution.invoice.exception') },
])

const activeTab = ref('sources')
const sources = ref([])
const sourcesLoading = ref(false)
const sourcePage = ref(1)
const sourceFilters = reactive({ q: '', type: '', status: '' })
const sourceDialogVisible = ref(false)
const sourceSaving = ref(false)
const editingSource = ref(null)
const payoutPanelOpen = ref(false)
const sourceForm = reactive(defaultSourceForm())
const qrDialogVisible = ref(false)
const qrTarget = ref(null)
const posterCanvas = ref(null)

const attributions = ref([])
const attributionsLoading = ref(false)
const attributionFilters = reactive({ q: '', source_id: '' })
const attributionPage = ref(1)
const attributionTotal = ref(0)
const bindDialogVisible = ref(false)
const bindSaving = ref(false)
const bindTarget = ref(null)
const bindForm = reactive({ source_id: '', reason: '' })
const historyVisible = ref(false)
const histories = ref([])

const salesFilters = reactive({ dateRange: [], source_id: '', user_id: '', user_q: '', event_type: '' })
const salesLoading = ref(false)
const salesSummary = ref([])
const salesItems = ref([])
const salesPage = ref(1)
const partnerFilters = reactive({ month: currentMonthValue(), source_id: '', user_id: '', user_q: '', event_type: '' })
const partnerLoading = ref(false)
const partnerSummary = ref([])
const partnerItems = ref([])
const partnerEventOptions = computed(() => {
  const options = [
    { value: 'api_usage', label: t('distribution.events.apiUsage') },
    { value: 'subscription', label: t('distribution.events.subscription') },
    { value: 'subscription_refund', label: t('distribution.events.subscriptionRefund') },
  ]
  const hasManualAdjustment = partnerItems.value.some(row => row.event_type === 'manual_adjustment')
  if (!isOwnerWorkspace.value || hasManualAdjustment) {
    options.push({ value: 'manual_adjustment', label: t('distribution.events.manualAdjustment') })
  }
  return options
})

const settlements = ref([])
const settlementsLoading = ref(false)
const settlementFilters = reactive({ source_id: '', period: '', status: '' })
const settlementPage = ref(1)
const generateVisible = ref(false)
const generateSaving = ref(false)
const generateForm = reactive({ source_id: '', period: '', remark: '' })
const settlementDetailVisible = ref(false)
const settlementDetail = ref(null)
const paymentVisible = ref(false)
const paymentSaving = ref(false)
const paymentTarget = ref(null)
const paymentForm = reactive(defaultPaymentForm())
const attachmentUploading = ref(false)

const assignableUsers = ref([])

const sourceStats = computed(() => {
  const list = Array.isArray(sources.value) ? sources.value : []
  return {
    total: list.length,
    active: list.filter(row => row.status === 'active').length,
    sales: list.filter(row => row.type === 'sales_rep').length,
    partners: list.filter(row => row.type === 'partner_channel').length,
    boundUsers: list.reduce((sum, row) => sum + Number(row.bound_user_count || 0), 0),
  }
})
const salesNetAmount = computed(() => salesSummary.value.reduce((sum, item) => sum + Number(item.net_amount || 0), 0))
const partnerCommissionAmount = computed(() => partnerSummary.value.reduce((sum, item) => sum + Number(item.commission_amount || 0), 0))
const overviewCards = computed(() => {
  if (isOwnerWorkspace.value && distributionRole.value === 'sales_rep') {
    return [
      { key: 'my-sources', label: t('distribution.metrics.mySources'), value: sourceStats.value.total, sub: t('distribution.metrics.activeSources', { count: sourceStats.value.active }) },
      { key: 'my-users', label: t('distribution.metrics.myUsers'), value: attributionTotal.value, sub: t('distribution.metrics.myUsersSub') },
      { key: 'sales-events', label: t('distribution.metrics.salesEvents'), value: salesItems.value.length, sub: t('distribution.metrics.salesEventsSub') },
      { key: 'sales-net', label: t('distribution.metrics.salesNet'), value: `¥${money(salesNetAmount.value)}`, sub: t('distribution.metrics.salesSub') },
    ]
  }
  if (isOwnerWorkspace.value && distributionRole.value === 'channel_owner') {
    return [
      { key: 'my-channel', label: t('distribution.metrics.myChannel'), value: sourceStats.value.total, sub: t('distribution.metrics.activeSources', { count: sourceStats.value.active }) },
      { key: 'channel-users', label: t('distribution.metrics.channelUsers'), value: attributionTotal.value, sub: t('distribution.metrics.channelUsersSub') },
      { key: 'partner-events', label: t('distribution.metrics.partnerEvents'), value: partnerItems.value.length, sub: t('distribution.metrics.partnerEventsSub') },
      { key: 'partner-commission', label: t('distribution.metrics.partnerCommission'), value: `¥${money(partnerCommissionAmount.value)}`, sub: t('distribution.summary.payableCommission') },
    ]
  }
  return [
    { key: 'sources', label: t('distribution.metrics.sources'), value: sourceStats.value.total, sub: t('distribution.metrics.activeSources', { count: sourceStats.value.active }) },
    { key: 'sales', label: t('distribution.metrics.sales'), value: sourceStats.value.sales, sub: t('distribution.metrics.salesSub') },
    { key: 'partners', label: t('distribution.metrics.partners'), value: sourceStats.value.partners, sub: t('distribution.metrics.partnersSub', { count: partnerSummary.value.length }) },
    { key: 'bound-users', label: t('distribution.metrics.boundUsers'), value: sourceStats.value.boundUsers, sub: t('distribution.metrics.boundUsersSub') },
  ]
})
const sourceOptions = computed(() => sources.value.map(row => ({
  value: row.id,
  label: `${typeText(row.type)} · ${sourceName(row)}`,
  desc: row.code?.ref_code || '',
  disabled: row.status !== 'active' || !row.code,
})))
const salesSourceOptions = computed(() => sourceOptions.value.filter(opt => sources.value.find(s => s.id === opt.value)?.type === 'sales_rep'))
const partnerSourceOptions = computed(() => sourceOptions.value.filter(opt => sources.value.find(s => s.id === opt.value)?.type === 'partner_channel'))
const showSalesSourceFilter = computed(() => !isOwnerWorkspace.value || salesSourceOptions.value.length > 1)
const showPartnerSourceFilter = computed(() => !isOwnerWorkspace.value || partnerSourceOptions.value.length > 1)
const showSettlementSourceFilter = computed(() => !isOwnerWorkspace.value || partnerSourceOptions.value.length > 1)
const sourceOwnerRole = computed(() => sourceForm.type === 'partner_channel' ? 'channel_owner' : 'sales_rep')
const sourceOwnerOptions = computed(() => userList(assignableUsers.value)
  .filter(row => row.distribution_role === sourceOwnerRole.value)
  .map(row => ({
    value: row.id,
    label: row.username,
    desc: row.email || '',
    disabled: !row.is_active,
  })))
const sourceOwnerHint = computed(() => (
  sourceForm.type === 'partner_channel'
    ? t('distribution.sources.partnerOwnerHint')
    : t('distribution.sources.salesOwnerHint')
))
const sourceTotalPages = computed(() => pageCount(sources.value.length))
const attributionTotalPages = computed(() => Math.max(1, Math.ceil(attributionTotal.value / PAGE_SIZE)))
const showAttributionSourceFilter = computed(() => !isOwnerWorkspace.value || sourceStats.value.total > 1)
const showAttributionFilters = computed(() => !isOwnerWorkspace.value || attributionTotal.value > PAGE_SIZE || showAttributionSourceFilter.value)
const attributionTitle = computed(() => {
  if (!isOwnerWorkspace.value) return t('distribution.attributions.title')
  return distributionRole.value === 'channel_owner'
    ? t('distribution.attributions.channelUsersTitle')
    : t('distribution.attributions.myUsersTitle')
})
const attributionSubtitle = computed(() => {
  if (!isOwnerWorkspace.value) return t('distribution.attributions.subtitle')
  return distributionRole.value === 'channel_owner'
    ? t('distribution.attributions.channelUsersSubtitle')
    : t('distribution.attributions.myUsersSubtitle')
})
const attributionCountText = computed(() => (
  isOwnerWorkspace.value
    ? t('distribution.attributions.myUsersTotal', { count: attributionTotal.value })
    : t('distribution.attributions.totalUsers', { count: attributionTotal.value })
))
const pagedSources = computed(() => pagedItems(sources.value, sourcePage.value))
const pagedSalesItems = computed(() => pagedItems(salesItems.value, salesPage.value))
const settlementTotalPages = computed(() => pageCount(settlements.value.length))
const pagedSettlements = computed(() => pagedItems(settlements.value, settlementPage.value))

watch(activeTab, (tab) => {
  if (!tabs.value.some(item => item.value === tab)) {
    activeTab.value = defaultActiveTab()
    return
  }
  if (tab === 'attributions') loadAttributions()
  if (tab === 'sales') loadSalesReport()
  if (tab === 'partner') loadPartnerReport()
  if (tab === 'settlements') loadSettlements()
})
watch(() => sourceForm.type, () => {
  sourceForm.commission_rate = null
  if (sourceForm.type !== 'partner_channel') {
    payoutPanelOpen.value = false
  } else if (payoutPanelOpen.value && !sourceForm.payout_account_type) {
    sourceForm.payout_account_type = 'bank'
  }
  if (!sourceOwnerOptions.value.some(option => option.value === sourceForm.owner_user_id)) {
    sourceForm.owner_user_id = ''
  }
})
watch(tabs, () => {
  if (!tabs.value.some(item => item.value === activeTab.value)) {
    activeTab.value = defaultActiveTab()
  }
}, { immediate: true })
watch(showSalesSourceFilter, (visible) => {
  if (!visible) salesFilters.source_id = ''
}, { immediate: true })
watch(showPartnerSourceFilter, (visible) => {
  if (!visible) partnerFilters.source_id = ''
}, { immediate: true })
watch(showSettlementSourceFilter, (visible) => {
  if (!visible) settlementFilters.source_id = ''
}, { immediate: true })
watch(partnerEventOptions, (options) => {
  if (partnerFilters.event_type && !options.some(option => option.value === partnerFilters.event_type)) {
    partnerFilters.event_type = ''
  }
}, { immediate: true })

onMounted(async () => {
  await loadInitialData()
})

function defaultSourceForm() {
  return {
    type: 'sales_rep',
    name: '',
    owner_user_id: '',
    contact_name: '',
    contact_phone: '',
    contact_email: '',
    commission_rate: null,
    payout_recipient_type: '',
    payout_recipient_name: '',
    payout_account_type: '',
    payout_bank_name: '',
    payout_account_no: '',
    payout_tax_id: '',
    payout_identity_type: '',
    payout_identity_no: '',
    payout_identity_verified: false,
    invoice_required: false,
    payout_note: '',
    status: 'active',
    remark: '',
  }
}
function defaultPaymentForm(settlement = null) {
  const tax = Number(settlement?.suggested_tax_amount || settlement?.tax_withholding_amount || 0)
  return {
    tax_withholding_amount: tax,
    payment_method: 'bank_transfer',
    payment_reference_no: '',
    payment_remark: '',
    invoice_status: settlementRequiresInvoice(settlement) ? 'received' : 'not_required',
    invoice_no: settlement?.invoice_no || '',
    invoice_remark: settlement?.invoice_remark || '',
    tax_status: tax > 0 ? 'confirmed' : 'not_required',
    tax_policy: settlement?.tax_policy || '',
  }
}
const sourceOptionalTextFields = [
  'contact_name',
  'contact_phone',
  'contact_email',
  'payout_recipient_type',
  'payout_recipient_name',
  'payout_account_type',
  'payout_bank_name',
  'payout_account_no',
  'payout_tax_id',
  'payout_identity_type',
  'payout_identity_no',
  'payout_note',
  'remark',
]
const sourcePayoutFields = [
  'payout_recipient_type',
  'payout_recipient_name',
  'payout_account_type',
  'payout_bank_name',
  'payout_account_no',
  'payout_tax_id',
  'payout_identity_type',
  'payout_identity_no',
  'payout_identity_verified',
  'invoice_required',
  'payout_note',
]
function hasSourcePayoutData(row) {
  if (!row) return false
  return sourcePayoutFields.some(field => {
    const value = row[field]
    return typeof value === 'boolean' ? value : Boolean(value)
  })
}
function toggleSourcePayoutPanel() {
  payoutPanelOpen.value = !payoutPanelOpen.value
  if (payoutPanelOpen.value && !sourceForm.payout_account_type) {
    sourceForm.payout_account_type = 'bank'
  }
}
function normalizedSourcePayload(name) {
  const payload = { ...sourceForm, name, commission_rate: null }
  sourceOptionalTextFields.forEach(field => {
    if (typeof payload[field] === 'string') {
      const value = payload[field].trim()
      payload[field] = value || null
    }
  })
  if (payload.type !== 'partner_channel') {
    sourcePayoutFields.forEach(field => {
      payload[field] = typeof payload[field] === 'boolean' ? false : null
    })
  } else if (payload.payout_account_no || payload.payout_bank_name || payload.payout_recipient_name) {
    payload.payout_account_type = 'bank'
  }
  if (payload.type === 'partner_channel' && payload.payout_recipient_type !== 'individual') {
    payload.payout_identity_type = null
    payload.payout_identity_no = null
    payload.payout_identity_verified = false
  }
  return payload
}
function cleanParams(obj) {
  return Object.fromEntries(Object.entries(obj).filter(([, value]) => value !== undefined && value !== null && value !== ''))
}
function pageCount(total) {
  return Math.max(1, Math.ceil(Number(total || 0) / PAGE_SIZE))
}
function pagedItems(list, page) {
  const items = Array.isArray(list) ? list : []
  const start = (Math.max(1, Number(page || 1)) - 1) * PAGE_SIZE
  return items.slice(start, start + PAGE_SIZE)
}
function userList(value) {
  if (Array.isArray(value)) return value
  if (Array.isArray(value?.items)) return value.items
  return []
}
function defaultActiveTab() {
  if (isOwnerWorkspace.value) return 'sources'
  if (canViewSales.value && !canViewPartner.value) return 'sales'
  if (canViewPartner.value && !canViewSales.value) return 'partner'
  return tabs.value[0]?.value || 'sources'
}
function clampPage(pageRef, total) {
  pageRef.value = Math.min(Math.max(1, pageRef.value), pageCount(total))
}
function currentMonthValue() {
  const now = new Date()
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}`
}
function monthDateRange(month) {
  const match = /^(\d{4})-(\d{2})$/.exec(month || '')
  if (!match) return {}
  const year = Number(match[1])
  const monthNumber = Number(match[2])
  const lastDay = new Date(year, monthNumber, 0).getDate()
  return {
    start_date: `${month}-01`,
    end_date: `${month}-${String(lastDay).padStart(2, '0')}`,
  }
}
function reportParams(filters) {
  const monthRange = monthDateRange(filters.month)
  return cleanParams({
    start_date: monthRange.start_date || filters.dateRange?.[0],
    end_date: monthRange.end_date || filters.dateRange?.[1],
    source_id: filters.source_id,
    user_id: filters.user_id,
    user_q: filters.user_q,
    event_type: filters.event_type,
  })
}
function money(value) {
  return Number(value || 0).toFixed(2)
}
function amountNumber(value) {
  const num = Number(value || 0)
  return Number.isFinite(num) ? num : 0
}
function sourceForSettlement(settlement) {
  return sources.value.find(item => item.id === settlement?.source_id) || null
}
function settlementRequiresInvoice(settlement) {
  return Boolean(sourceForSettlement(settlement)?.invoice_required || settlement?.invoice_status === 'received')
}
function settlementPayable(row) {
  return amountNumber(row?.payable_amount ?? row?.final_amount)
}
function settlementMinimum(row) {
  return amountNumber(row?.minimum_payout_amount || 100)
}
function canDeferSettlement(row) {
  return canManageSettlements.value && row?.status === 'confirmed' && settlementPayable(row) < settlementMinimum(row)
}
function canPaySettlement(row) {
  return canManageSettlements.value && row?.status === 'confirmed' && settlementPayable(row) >= settlementMinimum(row)
}
function canUploadSettlementAttachment(row) {
  return canPaySettlement(row)
}
function settlementFlowHint(row) {
  if (!row) return ''
  if (row.status === 'draft') return t('distribution.messages.settlementDraftHint')
  if (row.status === 'confirmed' && settlementPayable(row) < settlementMinimum(row)) {
    return t('distribution.messages.settlementBelowMinimumHint', {
      amount: money(settlementPayable(row)),
      minimum: money(settlementMinimum(row)),
    })
  }
  if (row.status === 'confirmed') return t('distribution.messages.settlementReadyToPayHint')
  if (row.status === 'deferred') return t('distribution.messages.settlementDeferredHint')
  if (row.status === 'paid') return t('distribution.messages.settlementPaidHint')
  return ''
}
function paymentPayableAmount() {
  return settlementPayable(paymentTarget.value)
}
function paymentActualAmount() {
  return Math.max(0, paymentPayableAmount() - amountNumber(paymentForm.tax_withholding_amount))
}
function hasAttachment(settlement, type) {
  return Array.isArray(settlement?.attachments) && settlement.attachments.some(item => item.attachment_type === type)
}
function attachmentTypeText(type) {
  return {
    payment_voucher: t('distribution.attachment.paymentVoucher'),
    invoice: t('distribution.attachment.invoice'),
    other: t('distribution.attachment.other'),
  }[type] || type
}
function percentText(value) {
  if (value === null || value === undefined || value === '') return '-'
  return `${(Number(value || 0) * 100).toFixed(2)}%`
}
function giftRemainingAfter(row) {
  return row?.non_commissionable_credit_remaining_after ?? row?.non_commissionable_credit_remaining ?? 0
}
function modelRateText(row) {
  if (!row || row.model_commission_configured === false || row.model_commission_cap_rate === null || row.model_commission_cap_rate === undefined) {
    return t('distribution.common.notConfigured')
  }
  return percentText(row.model_commission_cap_rate)
}
function effectiveRateText(row) {
  return percentText(row?.commission_rate)
}
function rateBreakdownText(row) {
  if (!row || row.source_commission_rate === undefined) return effectiveRateText(row)
  const target = eventDetailMeta(row)
  const prefix = target ? `${target.label} ${target.value}；` : ''
  if (row.model_commission_configured === false || row.model_commission_cap_rate === null || row.model_commission_cap_rate === undefined) {
    return `${prefix}${t('distribution.partner.rateUnconfigured')} / ${t('distribution.columns.effectiveRate')} ${effectiveRateText(row)}`
  }
  return `${prefix}模型发布分成 ${modelRateText(row)} / 本次保本上限 ${percentText(row.runtime_margin_rate)} / ${t('distribution.columns.effectiveRate')} ${effectiveRateText(row)}`
}
function partnerFormulaText(row) {
  if (!row) return ''
  return t('distribution.partner.formulaDetail', {
    gross: money(row.gross_amount),
    excluded: money(row.excluded_amount),
    base: money(row.commissionable_amount),
    rate: modelRateText(row),
    effectiveRate: effectiveRateText(row),
    commission: money(row.commission_amount),
    remaining: money(giftRemainingAfter(row)),
  })
}
function creditRemainingShortText(row) {
  return t('distribution.partner.remainingCreditShort', { amount: money(giftRemainingAfter(row)) })
}
function sourceQrActionTitle(row) {
  if (row?.status !== 'active') return t('distribution.messages.enableSourceBeforeActions')
  if (!row?.code?.referral_link) return t('distribution.messages.noReferralLink')
  return t('distribution.actions.viewQr')
}
function formatDateTime(value) {
  return formatServerDateTime(value) || ''
}
function typeText(type) {
  if (type === 'sales_rep') return t('distribution.sourceTypes.salesRep')
  if (type === 'partner_channel') return t('distribution.sourceTypes.partnerChannel')
  return '-'
}
function statusText(status) {
  return status === 'active' ? t('distribution.status.active') : status === 'inactive' ? t('distribution.status.inactive') : status || '-'
}
function settlementStatusText(status) {
  return {
    draft: t('distribution.settlementStatus.draft'),
    confirmed: t('distribution.settlementStatus.confirmed'),
    deferred: t('distribution.settlementStatus.deferred'),
    paid: t('distribution.settlementStatus.paid'),
    void: t('distribution.settlementStatus.void'),
  }[status] || status
}
function invoiceStatusText(status) {
  return {
    not_required: t('distribution.invoice.notRequired'),
    pending: t('distribution.invoice.pending'),
    received: t('distribution.invoice.received'),
    exception: t('distribution.invoice.exception'),
  }[status] || status || '-'
}
function eventText(type) {
  return {
    recharge: t('distribution.events.recharge'),
    recharge_refund: t('distribution.events.rechargeRefund'),
    api_usage: t('distribution.events.apiUsage'),
    subscription: t('distribution.events.subscription'),
    subscription_refund: t('distribution.events.subscriptionRefund'),
    manual_adjustment: t('distribution.events.manualAdjustment'),
  }[type] || type
}
function ownerAttributionTime(row) {
  return row?.current_effective_from || row?.bound_at || row?.updated_at || null
}
function ownerAttributionMethod(row) {
  if (row?.updated_by === 'self_register') return t('distribution.attributions.methodSelfRegister')
  const remark = String(row?.remark || '')
  if (remark.includes('自助注册') || remark.includes('推广链接')) return t('distribution.attributions.methodSelfRegister')
  if (row?.current_ref_code) return t('distribution.attributions.methodReferralCode')
  return t('distribution.attributions.methodManual')
}
function eventDetailMeta(row) {
  const detail = row?.event_detail || {}
  if (row?.event_type === 'api_usage') {
    const value = detail.model_name || row.model_name || row.model || ''
    return value ? { label: t('distribution.eventTargets.model'), value } : null
  }
  if (row?.event_type === 'subscription' || row?.event_type === 'subscription_refund') {
    const value = detail.plan_name || row.plan_name || ''
    return value ? { label: t('distribution.eventTargets.plan'), value } : null
  }
  return detail.label ? { label: t('distribution.eventTargets.target'), value: detail.label } : null
}
function eventCell(row) {
  const label = eventText(row.event_type)
  const detail = eventDetailMeta(row)
  const title = detail ? `${label} · ${detail.label}: ${detail.value}` : label
  return h('div', { class: 'event-detail-cell', title }, [
    h('div', { class: 'row-primary text-clip' }, label),
    detail ? h('div', { class: 'event-detail-meta' }, [
      h('span', { class: 'event-detail-label' }, detail.label),
      h('span', { class: 'event-detail-value text-clip' }, detail.value),
    ]) : null,
  ])
}
function changeTypeText(type) {
  return {
    auto_register: t('distribution.changeTypes.autoRegister'),
    manual_bind: t('distribution.changeTypes.manualBind'),
    manual_rebind: t('distribution.changeTypes.manualRebind'),
    manual_unbind: t('distribution.changeTypes.manualUnbind'),
  }[type] || type
}
function sourceName(row) {
  return row?.name || t('distribution.common.unnamedSource')
}
function sourceInitial(row) {
  return sourceName(row).slice(0, 1).toUpperCase()
}
function sourceContact(row) {
  return row?.contact_name || row?.contact_phone || row?.contact_email || t('distribution.common.noContact')
}
function sourceOwnerText(row) {
  return row?.owner_username
    ? `${t('distribution.fields.owner')}：${row.owner_username}`
    : t('distribution.sources.ownerMissing')
}
function isAttributionHistoryBlocker(item) {
  const label = String(item?.label || '').toLowerCase()
  return item?.key === 'attribution_history' || label === '归因历史' || label === 'attribution history'
}
function sourceDeleteBlockers(row) {
  return Array.isArray(row?.delete_blockers)
    ? row.delete_blockers.filter(item => !isAttributionHistoryBlocker(item))
    : []
}
function sourceDeleteCleanups(row) {
  return Array.isArray(row?.delete_cleanups) ? row.delete_cleanups : []
}
function blockerSummary(blockers) {
  return blockers.map(item => `${item.count} 个${item.label}`).join('、')
}
function sourceDeleteBlockedReason(row) {
  const blockers = sourceDeleteBlockers(row)
  if (blockers.length) {
    return `该推广来源暂不能删除：已有 ${blockerSummary(blockers)}。点击删除可查看处理入口。`
  }
  if (row?.can_delete === false && row?.delete_block_reason) {
    const reason = String(row.delete_block_reason)
    if (!reason.includes('归因历史') || /当前归因|收入|结算|current attribution|revenue|settlement/i.test(reason)) {
      return reason
    }
  }
  if (Number(row?.bound_user_count || 0) > 0) return t('distribution.messages.sourceHasUsers')
  return ''
}
function sourceDeleteConfirmContent(row) {
  const cleanupItems = sourceDeleteCleanups(row)
  const cleanupSummary = blockerSummary(cleanupItems)
  return h('div', { class: 'source-delete-confirm' }, [
    h('p', null, t('distribution.messages.confirmDeleteSourceMain', { name: sourceName(row) })),
    h('p', null, t('distribution.messages.confirmDeleteSourceCodes')),
    cleanupSummary ? h('p', { class: 'source-delete-cleanup' }, t('distribution.messages.confirmDeleteSourceCleanup', { summary: cleanupSummary })) : null,
    h('p', { class: 'source-delete-note' }, t('distribution.messages.confirmDeleteSourceBlockedRule')),
  ].filter(Boolean))
}
function sourceDeleteBlockedContent(row, blockers) {
  return h('div', { class: 'source-delete-block-content' }, [
    h('p', null, `「${sourceName(row)}」暂不能删除，下面是实际阻塞原因：`),
    h('ul', null, blockers.map(item => h('li', { key: item.key || item.label }, [
      h('strong', null, `${item.count} 个${item.label}`),
      h('span', null, item.action ? `：${item.action}` : ''),
    ]))),
    h('p', { class: 'source-delete-note' }, '只存在归因历史时会自动清理，不会阻止删除。'),
  ])
}
function primaryBlockerAction(row, blockers) {
  const blocker = blockers[0]
  const key = blocker?.key || ''
  if (key === 'current_attributions') {
    return {
      text: '去用户归因处理',
      run: () => {
        activeTab.value = 'attributions'
        Object.assign(attributionFilters, { q: '', source_id: row.id })
        loadAttributions(1)
      },
    }
  }
  if (key === 'revenue_events') {
    if (row?.type === 'partner_channel') {
      return {
        text: '去渠道分成查看',
        run: () => {
          activeTab.value = 'partner'
          Object.assign(partnerFilters, { month: currentMonthValue(), source_id: row.id, user_id: '', user_q: '', event_type: '' })
          loadPartnerReport()
        },
      }
    }
    return {
      text: '去销售绩效查看',
      run: () => {
        activeTab.value = 'sales'
        Object.assign(salesFilters, { dateRange: [], source_id: row.id, user_id: '', user_q: '', event_type: '' })
        salesPage.value = 1
        loadSalesReport()
      },
    }
  }
  if (key === 'settlements') {
    return {
      text: '去渠道结算单处理',
      run: () => {
        activeTab.value = 'settlements'
        Object.assign(settlementFilters, { source_id: row.id, period: '', status: '' })
        settlementPage.value = 1
        loadSettlements()
      },
    }
  }
  return null
}
async function showSourceDeleteBlocked(row, blockers) {
  const action = primaryBlockerAction(row, blockers)
  try {
    await ElMessageBox.confirm(
      sourceDeleteBlockedContent(row, blockers),
      t('distribution.dialogs.deleteSource'),
      {
        type: 'warning',
        customClass: 'source-delete-block-dialog',
        confirmButtonText: action?.text || t('common.confirm'),
        cancelButtonText: t('common.close'),
      },
    )
  } catch {
    return
  }
  action?.run()
}
function sourceDeleteErrorDetail(error) {
  const detail = error?.response?.data?.detail
  if (detail && typeof detail === 'object' && !Array.isArray(detail)) return detail
  return null
}
function operatorText(value) {
  if (!value) return '-'
  if (value === 'self_register') return t('distribution.operators.selfRegister')
  return value
}
function remarkText(value) {
  if (!value) return '-'
  if (value === '用户通过推广链接自助注册' || value === '用户通过推广链接注册并自动归因') return t('distribution.remarks.selfRegister')
  return value
}
function shortReferenceNo(value) {
  const text = String(value || '')
  if (!text) return '-'
  if (text.length <= 14) return text
  return `${text.slice(0, 4)}...${text.slice(-6)}`
}
function tabBadge(tab) {
  if (tab === 'sources') return sourceStats.value.total
  if (tab === 'attributions') return attributionTotal.value
  if (tab === 'sales') return salesItems.value.length
  if (tab === 'partner') return partnerSummary.value.length
  if (tab === 'settlements') return settlements.value.length
  return 0
}

async function loadInitialData() {
  activeTab.value = defaultActiveTab()
  const loaders = [loadSources(), loadAttributions(1)]
  if (canViewSales.value) loaders.push(loadSalesReport())
  if (canViewPartner.value) loaders.push(loadPartnerReport())
  if (canViewSettlements.value) loaders.push(loadSettlements())
  if (canManageSources.value) loaders.push(loadAssignableUsers())
  const results = await Promise.allSettled(loaders)
  const firstError = results.find(result => result.status === 'rejected')
  if (firstError) {
    console.warn('Failed to preload distribution tab counts:', firstError.reason)
  }
}

async function loadSources() {
  sourcesLoading.value = true
  try {
    const res = await getDistributionSources(cleanParams(sourceFilters))
    sources.value = Array.isArray(res) ? res : (res?.items || [])
    clampPage(sourcePage, sources.value.length)
  } finally {
    sourcesLoading.value = false
  }
}
function searchSources() {
  sourcePage.value = 1
  loadSources()
}
function changeSourcePage(nextPage) {
  sourcePage.value = nextPage
  clampPage(sourcePage, sources.value.length)
}
function resetSourceFilters() {
  Object.assign(sourceFilters, { q: '', type: '', status: '' })
  sourcePage.value = 1
  loadSources()
}
function openSourceDialog(row = null) {
  editingSource.value = row
  payoutPanelOpen.value = row?.type === 'partner_channel' && hasSourcePayoutData(row)
  if (!assignableUsers.value.length) loadAssignableUsers()
  Object.assign(sourceForm, defaultSourceForm(), row ? {
    type: row.type,
    name: row.name || '',
    owner_user_id: row.owner_user_id || '',
    contact_name: row.contact_name || '',
    contact_phone: row.contact_phone || '',
    contact_email: row.contact_email || '',
    commission_rate: null,
    payout_recipient_type: row.payout_recipient_type || '',
    payout_recipient_name: row.payout_recipient_name || '',
    payout_account_type: row.payout_account_type || '',
    payout_bank_name: row.payout_bank_name || '',
    payout_account_no: row.payout_account_no || '',
    payout_tax_id: row.payout_tax_id || '',
    payout_identity_type: row.payout_identity_type || '',
    payout_identity_no: row.payout_identity_no || '',
    payout_identity_verified: Boolean(row.payout_identity_verified),
    invoice_required: Boolean(row.invoice_required),
    payout_note: row.payout_note || '',
    status: row.status || 'active',
    remark: row.remark || '',
  } : {})
  if (payoutPanelOpen.value && !sourceForm.payout_account_type) {
    sourceForm.payout_account_type = 'bank'
  }
  sourceDialogVisible.value = true
}
async function saveSource() {
  const name = String(sourceForm.name || '').trim()
  if (!name) return ElMessage.warning(t('distribution.messages.sourceNameRequired'))
  if (!sourceForm.owner_user_id) return ElMessage.warning(t('distribution.messages.ownerRequired'))
  if (sourceForm.type === 'partner_channel' && sourceForm.payout_account_no && (!sourceForm.payout_recipient_name || !sourceForm.payout_account_type)) {
    return ElMessage.warning(t('distribution.messages.payoutAccountIncomplete'))
  }
  if (sourceForm.type === 'partner_channel' && sourceForm.payout_recipient_type === 'individual' && (!sourceForm.payout_identity_type || !sourceForm.payout_identity_no)) {
    return ElMessage.warning(t('distribution.messages.identityRequired'))
  }
  sourceSaving.value = true
  try {
    const payload = normalizedSourcePayload(name)
    if (editingSource.value) await updateDistributionSource(editingSource.value.id, payload)
    else await createDistributionSource(payload)
    ElMessage.success(t('distribution.messages.saved'))
    sourceDialogVisible.value = false
    await loadSources()
  } finally {
    sourceSaving.value = false
  }
}
async function toggleSource(row, enable) {
  const title = enable ? t('distribution.dialogs.enableSource') : t('distribution.dialogs.disableSource')
  const message = enable
    ? t('distribution.messages.confirmEnableSource', { name: sourceName(row) })
    : t('distribution.messages.confirmDisableSource', { name: sourceName(row) })
  try {
    await ElMessageBox.confirm(message, title, { type: enable ? 'info' : 'warning', confirmButtonText: t('common.confirm'), cancelButtonText: t('common.cancel') })
  } catch {
    return
  }
  await (enable ? enableDistributionSource(row.id) : disableDistributionSource(row.id))
  ElMessage.success(enable ? t('distribution.messages.enabled') : t('distribution.messages.disabled'))
  await loadSources()
}
async function deleteSource(row) {
  const blockers = sourceDeleteBlockers(row)
  if (blockers.length) {
    return showSourceDeleteBlocked(row, blockers)
  }
  const blockReason = sourceDeleteBlockedReason(row)
  if (blockReason) {
    return ElMessageBox.alert(blockReason, t('distribution.dialogs.deleteSource'), {
      type: 'warning',
      confirmButtonText: t('common.confirm'),
    })
  }
  try {
    await ElMessageBox.confirm(sourceDeleteConfirmContent(row), t('distribution.dialogs.deleteSource'), {
      type: 'warning',
      confirmButtonText: t('common.delete'),
      cancelButtonText: t('common.cancel'),
    })
  } catch {
    return
  }
  try {
    await deleteDistributionSource(row.id)
    ElMessage.success(t('distribution.messages.deleted'))
    await loadSources()
  } catch (error) {
    const detail = sourceDeleteErrorDetail(error)
    if (detail?.blockers?.length) {
      await loadSources()
      return showSourceDeleteBlocked(row, detail.blockers)
    }
    ElMessage.error(getApiErrorMessage(error, t('distribution.messages.deleteFailed')))
  }
}
async function createCode(row) {
  await createDistributionCode(row.id)
  ElMessage.success(t('distribution.messages.codeGenerated'))
  await loadSources()
}
async function copyLink(row) {
  const link = row?.code?.referral_link
  if (!link) return ElMessage.warning(t('distribution.messages.noReferralLink'))
  await copyText(link, t('distribution.messages.referralLinkCopied'))
}
async function copyText(value, message = t('distribution.messages.copied')) {
  const text = String(value || '')
  if (!text) return ElMessage.warning(t('distribution.messages.noCopyContent'))
  if (navigator.clipboard?.writeText) {
    await navigator.clipboard.writeText(text)
  } else {
    const input = document.createElement('textarea')
    input.value = text
    input.style.position = 'fixed'
    input.style.opacity = '0'
    document.body.appendChild(input)
    input.select()
    document.execCommand('copy')
    document.body.removeChild(input)
  }
  ElMessage.success(message)
}
function openQr(row) {
  if (!row?.code?.referral_link) return ElMessage.warning(t('distribution.messages.noReferralLink'))
  qrTarget.value = row
  qrDialogVisible.value = true
}

function sourcePosterType(row) {
  return row?.type === 'partner_channel' ? REFERRAL_POSTER_TYPES.CHANNEL : REFERRAL_POSTER_TYPES.SALES
}

function sourcePosterDescription(row) {
  return row?.type === 'partner_channel'
    ? '适合企业、团队和开发者注册使用。扫码后即可进入平台注册流程。'
    : '注册后可体验模型市场、在线调试。适合快速试用和项目接入。'
}

function sourcePosterOptions(row = qrTarget.value) {
  return {
    type: sourcePosterType(row),
    link: row?.code?.referral_link || '',
    code: row?.code?.ref_code || '',
    description: sourcePosterDescription(row),
  }
}

async function renderPoster() {
  await nextTick()
  const link = qrTarget.value?.code?.referral_link
  if (posterCanvas.value && link) {
    await renderReferralPoster(posterCanvas.value, sourcePosterOptions())
  }
}
async function downloadQr() {
  const link = qrTarget.value?.code?.referral_link
  if (!link) return
  await downloadReferralPoster(sourcePosterOptions(), `${qrTarget.value.code.ref_code}-poster.png`)
}

async function loadAttributions(page = attributionPage.value) {
  attributionPage.value = page
  attributionsLoading.value = true
  try {
    const res = await getDistributionAttributions(cleanParams({ ...attributionFilters, page, page_size: PAGE_SIZE }))
    attributions.value = res.items || []
    attributionTotal.value = Number(res.total || 0)
  } finally {
    attributionsLoading.value = false
  }
}
function resetAttributionFilters() {
  Object.assign(attributionFilters, { q: '', source_id: '' })
  loadAttributions(1)
}
function openBindDialog(row) {
  bindTarget.value = row
  bindForm.source_id = row.current_source_id || ''
  bindForm.reason = ''
  bindDialogVisible.value = true
}
async function saveBind() {
  if (!bindForm.source_id) return ElMessage.warning(t('distribution.messages.sourceRequired'))
  if (!String(bindForm.reason || '').trim()) return ElMessage.warning(t('distribution.messages.reasonRequired'))
  bindSaving.value = true
  try {
    const payload = { user_id: bindTarget.value.user_id, source_id: bindForm.source_id, reason: bindForm.reason.trim() }
    if (bindTarget.value.current_source_id) await rebindDistributionAttribution(payload)
    else await bindDistributionAttribution(payload)
    ElMessage.success(t('distribution.messages.submitted'))
    bindDialogVisible.value = false
    await loadAttributions()
    await loadSources()
  } finally {
    bindSaving.value = false
  }
}
async function deleteAttribution(row) {
  if (!row?.current_source_id) return
  try {
    await ElMessageBox.confirm(
      t('distribution.messages.confirmDeleteAttribution', { name: row.username || row.email || row.user_id }),
      t('distribution.dialogs.deleteAttribution'),
      {
        type: 'warning',
        confirmButtonText: t('common.delete'),
        cancelButtonText: t('common.cancel'),
      },
    )
  } catch {
    return
  }
  try {
    await deleteDistributionAttribution(row.user_id)
    ElMessage.success(t('distribution.messages.attributionDeleted'))
    await loadAttributions()
    await loadSources()
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || error?.message || t('distribution.messages.deleteAttributionFailed'))
  }
}
async function openHistory(row) {
  histories.value = await getDistributionAttributionHistory(row.user_id)
  historyVisible.value = true
}

async function loadSalesReport() {
  salesLoading.value = true
  try {
    const res = await getSalesPerformanceReport(reportParams(salesFilters))
    salesSummary.value = res.summary || []
    salesItems.value = res.items || []
    clampPage(salesPage, salesItems.value.length)
  } finally {
    salesLoading.value = false
  }
}
function searchSalesReport() {
  salesPage.value = 1
  loadSalesReport()
}
function changeSalesPage(nextPage) {
  salesPage.value = nextPage
  clampPage(salesPage, salesItems.value.length)
}
function resetSalesFilters() {
  Object.assign(salesFilters, { dateRange: [], source_id: '', user_id: '', user_q: '', event_type: '' })
  salesPage.value = 1
  loadSalesReport()
}
function exportSales() {
  exportSalesPerformanceReport(reportParams(salesFilters))
}
async function loadPartnerReport() {
  partnerLoading.value = true
  try {
    const params = reportParams(partnerFilters)
    const res = await getPartnerRevenueReport(params)
    partnerSummary.value = res.summary || []
    partnerItems.value = res.items || []
  } finally {
    partnerLoading.value = false
  }
}
function searchPartnerReport() {
  loadPartnerReport()
}
function resetPartnerFilters() {
  Object.assign(partnerFilters, { month: currentMonthValue(), source_id: '', user_id: '', user_q: '', event_type: '' })
  loadPartnerReport()
}
function exportPartner() {
  exportPartnerRevenueReport(reportParams(partnerFilters))
}

async function loadSettlements() {
  settlementsLoading.value = true
  try {
    settlements.value = await getDistributionSettlements(cleanParams(settlementFilters))
    clampPage(settlementPage, settlements.value.length)
  } finally {
    settlementsLoading.value = false
  }
}
function searchSettlements() {
  settlementPage.value = 1
  loadSettlements()
}
function changeSettlementPage(nextPage) {
  settlementPage.value = nextPage
  clampPage(settlementPage, settlements.value.length)
}
function resetSettlementFilters() {
  Object.assign(settlementFilters, { source_id: '', period: '', status: '' })
  settlementPage.value = 1
  loadSettlements()
}
function openGenerateSettlement() {
  const defaultSourceId = settlementFilters.source_id || (!showSettlementSourceFilter.value ? partnerSourceOptions.value[0]?.value || '' : '')
  Object.assign(generateForm, { source_id: defaultSourceId, period: settlementFilters.period || new Date().toISOString().slice(0, 7), remark: '' })
  generateVisible.value = true
}
async function generateSettlement() {
  if (!generateForm.source_id || !generateForm.period) return ElMessage.warning(t('distribution.messages.sourceAndMonthRequired'))
  generateSaving.value = true
  try {
    await generateDistributionSettlement(cleanParams(generateForm))
    ElMessage.success(t('distribution.messages.settlementGenerated'))
    generateVisible.value = false
    await loadSettlements()
  } finally {
    generateSaving.value = false
  }
}
async function openSettlementDetail(row) {
  settlementDetail.value = await getDistributionSettlementDetail(row.id)
  settlementDetailVisible.value = true
}
async function reloadSettlementDetail(id) {
  const detail = await getDistributionSettlementDetail(id)
  if (settlementDetail.value?.id === id) settlementDetail.value = detail
  if (paymentTarget.value?.id === id) {
    const currentPaymentForm = { ...paymentForm }
    paymentTarget.value = detail
    Object.assign(paymentForm, defaultPaymentForm(detail), currentPaymentForm)
  }
  return detail
}
async function confirmSettlement(row) {
  try {
    await ElMessageBox.confirm(t('distribution.messages.confirmSettlement', { period: row.period }), t('distribution.dialogs.confirmSettlement'), {
      type: 'warning',
      confirmButtonText: t('distribution.actions.confirm'),
      cancelButtonText: t('common.cancel'),
    })
  } catch {
    return
  }
  await confirmDistributionSettlement(row.id)
  ElMessage.success(t('distribution.messages.confirmed'))
  await loadSettlements()
}
async function markPaid(row) {
  paymentTarget.value = await getDistributionSettlementDetail(row.id)
  Object.assign(paymentForm, defaultPaymentForm(paymentTarget.value))
  paymentVisible.value = true
}
async function submitPayment() {
  if (!paymentTarget.value) return
  if (paymentPayableAmount() < settlementMinimum(paymentTarget.value)) {
    return ElMessage.warning(t('distribution.messages.belowMinimumPayout', { amount: money(settlementMinimum(paymentTarget.value)) }))
  }
  if (!paymentForm.payment_reference_no) return ElMessage.warning(t('distribution.messages.paymentReferenceRequired'))
  if (!hasAttachment(paymentTarget.value, 'payment_voucher')) return ElMessage.warning(t('distribution.messages.paymentVoucherRequired'))
  if (settlementRequiresInvoice(paymentTarget.value) && !hasAttachment(paymentTarget.value, 'invoice')) return ElMessage.warning(t('distribution.messages.invoiceAttachmentRequired'))
  paymentSaving.value = true
  try {
    await markDistributionSettlementPaid(paymentTarget.value.id, {
      tax_withholding_amount: amountNumber(paymentForm.tax_withholding_amount),
      actual_paid_amount: paymentActualAmount(),
      payment_method: paymentForm.payment_method,
      payment_reference_no: paymentForm.payment_reference_no,
      payment_remark: paymentForm.payment_remark,
      invoice_status: paymentForm.invoice_status,
      invoice_no: paymentForm.invoice_no,
      invoice_remark: paymentForm.invoice_remark,
      tax_status: paymentForm.tax_status,
      tax_policy: paymentForm.tax_policy || undefined,
    })
    ElMessage.success(t('distribution.messages.paymentMarked'))
    paymentVisible.value = false
    await loadSettlements()
    if (settlementDetailVisible.value) await reloadSettlementDetail(paymentTarget.value.id)
  } finally {
    paymentSaving.value = false
  }
}
async function deferSettlement(row) {
  try {
    await ElMessageBox.confirm(
      t('distribution.messages.confirmDeferSettlement', { period: row.period, amount: money(settlementPayable(row)) }),
      t('distribution.dialogs.deferSettlement'),
      {
        type: 'warning',
        confirmButtonText: t('distribution.actions.defer'),
        cancelButtonText: t('common.cancel'),
      }
    )
  } catch {
    return
  }
  await deferDistributionSettlement(row.id)
  ElMessage.success(t('distribution.messages.deferred'))
  await loadSettlements()
}
async function uploadSettlementAttachment(event, type, target = 'detail') {
  const file = event?.target?.files?.[0]
  if (event?.target) event.target.value = ''
  const settlement = target === 'payment' ? paymentTarget.value : settlementDetail.value
  if (!file || !settlement?.id) return
  attachmentUploading.value = true
  try {
    await uploadDistributionSettlementAttachment(settlement.id, { file, attachment_type: type })
    ElMessage.success(t('distribution.messages.attachmentUploaded'))
    await reloadSettlementDetail(settlement.id)
  } finally {
    attachmentUploading.value = false
  }
}
async function removeSettlementAttachment(attachment) {
  const settlement = [settlementDetail.value, paymentTarget.value].find(item => item?.id === attachment?.settlement_id) || settlementDetail.value || paymentTarget.value
  if (!settlement?.id || !attachment?.id) return
  await deleteDistributionSettlementAttachment(settlement.id, attachment.id)
  ElMessage.success(t('distribution.messages.attachmentDeleted'))
  await reloadSettlementDetail(settlement.id)
}
async function downloadSettlementAttachment(attachment) {
  const settlement = [settlementDetail.value, paymentTarget.value].find(item => item?.id === attachment?.settlement_id) || settlementDetail.value || paymentTarget.value
  if (!settlement?.id || !attachment?.id) return
  await downloadDistributionSettlementAttachment(settlement.id, attachment)
}
async function voidSettlement(row) {
  try {
    await ElMessageBox.confirm(t('distribution.messages.confirmVoidSettlement'), t('distribution.dialogs.voidSettlement'), {
      type: 'warning',
      confirmButtonText: t('distribution.actions.void'),
      cancelButtonText: t('common.cancel'),
    })
  } catch {
    return
  }
  await voidDistributionSettlement(row.id)
  ElMessage.success(t('distribution.messages.voided'))
  await loadSettlements()
}
async function deleteSettlement(row) {
  try {
    await ElMessageBox.confirm(t('distribution.messages.confirmDeleteSettlement', { period: row.period }), t('distribution.dialogs.deleteSettlement'), {
      type: 'warning',
      confirmButtonText: t('common.delete'),
      cancelButtonText: t('common.cancel'),
      confirmButtonClass: 'el-button--danger',
    })
  } catch {
    return
  }
  await deleteDistributionSettlement(row.id)
  ElMessage.success(t('distribution.messages.settlementDeleted'))
  await loadSettlements()
}

async function loadAssignableUsers() {
  if (!canManageSources.value) return
  const res = await getUsers()
  assignableUsers.value = userList(res)
}

const ReportFilters = defineComponent({
  name: 'ReportFilters',
  props: { filters: Object, sources: Array, eventOptions: Array, mode: String, showSourceFilter: { type: Boolean, default: true } },
  emits: ['search', 'reset', 'export'],
  setup(props, { emit }) {
    const ElDatePicker = resolveComponent('el-date-picker')
    const ElInput = resolveComponent('el-input')
    const ElIcon = resolveComponent('el-icon')
    const actionButton = (className, icon, label, onClick) => h('button', { type: 'button', class: ['report-action-btn', className], onClick }, [
      h(ElIcon, null, () => h(icon)),
      h('span', label),
    ])
    const dateFilter = () => {
      if (props.mode === 'partner') {
        return h(ElDatePicker, {
          modelValue: props.filters.month,
          'onUpdate:modelValue': v => { props.filters.month = v || currentMonthValue() },
          type: 'month',
          valueFormat: 'YYYY-MM',
          format: 'YYYY-MM',
          clearable: false,
          placeholder: t('distribution.fields.reportMonth'),
          class: 'filter-item month-filter',
        })
      }
      return h(ElDatePicker, {
        modelValue: props.filters.dateRange,
        'onUpdate:modelValue': v => { props.filters.dateRange = v || [] },
        type: 'daterange',
        unlinkPanels: true,
        startPlaceholder: t('distribution.fields.startDate'),
        endPlaceholder: t('distribution.fields.endDate'),
        valueFormat: 'YYYY-MM-DD',
        class: 'filter-item date-range',
      })
    }
    return () => h('div', { class: 'content-card filter-card report-filter-card' }, h('div', { class: 'card-body-pad' }, h('div', { class: ['report-filter-row', props.mode === 'partner' ? 'with-event' : 'sales-only', props.showSourceFilter ? '' : 'without-source'] }, [
      dateFilter(),
      props.showSourceFilter ? h(DarkSelect, { modelValue: props.filters.source_id, 'onUpdate:modelValue': v => { props.filters.source_id = v }, options: props.sources || [], placeholder: t('distribution.fields.source'), class: 'filter-item wide' }) : null,
      h(ElInput, {
        modelValue: props.filters.user_q,
        'onUpdate:modelValue': v => { props.filters.user_q = v },
        placeholder: t('distribution.fields.userSearch'),
        clearable: true,
        class: 'filter-item user-keyword',
        onKeyup: event => {
          if (event.key === 'Enter') emit('search')
        },
      }),
      props.eventOptions ? h(DarkSelect, { modelValue: props.filters.event_type, 'onUpdate:modelValue': v => { props.filters.event_type = v }, options: props.eventOptions, placeholder: t('distribution.fields.eventType'), class: 'filter-item' }) : null,
      h('div', { class: 'report-filter-actions' }, [
        actionButton('primary', Search, t('distribution.actions.query'), () => emit('search')),
        actionButton('', RefreshLeft, t('common.reset'), () => emit('reset')),
        actionButton('', Download, t('common.export'), () => emit('export')),
      ]),
    ])))
  },
})
const ReportSummary = defineComponent({
  name: 'ReportSummary',
  props: { items: Array, rows: Array, mode: String },
  setup(props) {
    const ElIcon = resolveComponent('el-icon')
    const expandedSourceIds = ref(new Set())
    const channelDetailPages = ref({})
    const sourceKey = item => String(item?.source_id || item?.source_name || 'unknown')

    watch(
      () => [props.mode, (props.items || []).map(item => sourceKey(item)).join('|')],
      () => {
        if (props.mode !== 'partner') {
          channelDetailPages.value = {}
          return
        }
        const ids = (props.items || []).map(item => sourceKey(item))
        const next = new Set([...expandedSourceIds.value].filter(id => ids.includes(id)))
        if (!next.size && ids.length) {
          const [firstItem] = [...(props.items || [])].sort((a, b) => Number(b.commission_amount || 0) - Number(a.commission_amount || 0))
          next.add(sourceKey(firstItem))
        }
        expandedSourceIds.value = next
        channelDetailPages.value = Object.fromEntries(
          Object.entries(channelDetailPages.value).filter(([key]) => ids.includes(key))
        )
      },
      { immediate: true }
    )

    const summaryMetric = (label, value) => h('div', { class: 'channel-stat' }, [
      h('span', label),
      h('strong', value),
    ])

    const toggleSource = key => {
      const next = new Set(expandedSourceIds.value)
      if (next.has(key)) next.delete(key)
      else {
        next.add(key)
        if (!channelDetailPages.value[key]) {
          channelDetailPages.value = { ...channelDetailPages.value, [key]: 1 }
        }
      }
      expandedSourceIds.value = next
    }
    const channelPage = key => Math.max(1, Number(channelDetailPages.value[key] || 1))
    const setChannelPage = (key, nextPage, totalRows) => {
      const totalPages = pageCount(totalRows)
      const page = Math.min(Math.max(1, Number(nextPage || 1)), totalPages)
      channelDetailPages.value = { ...channelDetailPages.value, [key]: page }
    }
    const pagedChannelRows = channel => {
      const eventRows = channel?.eventRows || []
      const totalRows = eventRows.length
      const totalPages = pageCount(totalRows)
      const page = Math.min(channelPage(channel.key), totalPages)
      const start = (page - 1) * PAGE_SIZE
      return {
        rows: eventRows.slice(start, start + PAGE_SIZE),
        page,
        totalPages,
        totalRows,
      }
    }

    const sumBy = (rows, field) => rows.reduce((sum, row) => sum + Number(row?.[field] || 0), 0)
    const creditRemainingByUser = rows => {
      const byUser = new Map()
      rows.forEach(row => byUser.set(row.user_id || row.id, Number(row.non_commissionable_credit_remaining || 0)))
      return [...byUser.values()].reduce((sum, amount) => sum + amount, 0)
    }
    const creditTotalByUser = rows => {
      const byUser = new Map()
      rows.forEach(row => {
        const key = row.user_id || row.id
        const current = byUser.get(key) || { used: 0, remaining: 0 }
        current.used += Number(row.excluded_amount || 0)
        current.remaining = Math.max(current.remaining, Number(row.non_commissionable_credit_remaining || 0))
        byUser.set(key, current)
      })
      return [...byUser.values()].reduce((sum, item) => sum + item.used + item.remaining, 0)
    }
    const groupPartnerChannels = (summary, rows) => {
      const rowsBySource = new Map()
      rows.forEach(row => {
        const key = sourceKey(row)
        if (!rowsBySource.has(key)) rowsBySource.set(key, [])
        rowsBySource.get(key).push(row)
      })
      const seen = new Set()
      const channels = summary.map(item => {
        const key = sourceKey(item)
        const eventRows = rowsBySource.get(key) || []
        const eventGiftTotal = creditTotalByUser(eventRows)
        const summaryGiftTotal = item.non_commissionable_credit_total == null
          ? eventGiftTotal
          : Number(item.non_commissionable_credit_total || 0)
        seen.add(key)
        return {
          key,
          source_id: item.source_id,
          source_name: item.source_name,
          bound_user_count: Number(item.bound_user_count || 0),
          event_count: eventRows.length,
          eventRows,
          gross_income: Number(item.gross_income ?? sumBy(eventRows, 'gross_amount')),
          excluded_amount: Number(item.excluded_amount ?? sumBy(eventRows, 'excluded_amount')),
          gift_total: Math.max(summaryGiftTotal, eventGiftTotal),
          commissionable_income: Number(item.commissionable_income ?? sumBy(eventRows, 'commissionable_amount')),
          commission_amount: Number(item.commission_amount ?? sumBy(eventRows, 'commission_amount')),
          non_commissionable_credit_remaining: Number(item.non_commissionable_credit_remaining ?? creditRemainingByUser(eventRows)),
          commission_rate: item.commission_rate ?? eventRows[0]?.commission_rate,
        }
      })
      rowsBySource.forEach((eventRows, key) => {
        if (seen.has(key)) return
        const first = eventRows[0] || {}
        channels.push({
          key,
          source_id: first.source_id,
          source_name: first.source_name,
          bound_user_count: new Set(eventRows.map(row => row.user_id).filter(Boolean)).size,
          event_count: eventRows.length,
          eventRows,
          gross_income: sumBy(eventRows, 'gross_amount'),
          excluded_amount: sumBy(eventRows, 'excluded_amount'),
          gift_total: creditTotalByUser(eventRows),
          commissionable_income: sumBy(eventRows, 'commissionable_amount'),
          commission_amount: sumBy(eventRows, 'commission_amount'),
          non_commissionable_credit_remaining: creditRemainingByUser(eventRows),
          commission_rate: first.commission_rate,
        })
      })
      return channels.sort((a, b) => Number(b.commission_amount || 0) - Number(a.commission_amount || 0))
    }

    const partnerFormulaPanel = () => h('div', { class: 'partner-formula-panel channel-formula-panel' }, [
      h('div', { class: 'partner-formula-strip' }, [
        h('span', { class: 'calc-op calc-paren' }, '('),
        h('div', { class: 'calc-step' }, [h('span', t('distribution.columns.userEventIncome'))]),
        h('span', { class: 'calc-op' }, '-'),
        h('div', { class: 'calc-step' }, [h('span', t('distribution.columns.nonCommissionableDeduction'))]),
        h('span', { class: 'calc-op' }, '='),
        h('div', { class: 'calc-step' }, [h('span', t('distribution.columns.commissionBase'))]),
        h('span', { class: 'calc-op calc-paren' }, ')'),
        h('span', { class: 'calc-op' }, '×'),
        h('div', { class: 'calc-step' }, [h('span', t('distribution.columns.effectiveRate'))]),
        h('span', { class: 'calc-op' }, '='),
        h('div', { class: 'calc-step final' }, [h('span', t('distribution.columns.partnerCommission'))]),
      ]),
      h('div', { class: 'partner-formula-notes' }, [
        h('div', { class: 'formula-note' }, [
          h('b', t('distribution.summary.channelSpend')),
          h('span', t('distribution.partner.channelSpendDefinition')),
        ]),
        h('div', { class: 'formula-note' }, [
          h('b', t('distribution.columns.nonCommissionableDeduction')),
          h('span', t('distribution.partner.giftCreditDefinition')),
        ]),
      ]),
    ])

    const giftCreditCell = row => h('div', { class: 'gift-credit-stack' }, [
      h('div', { class: ['gift-credit-line', Number(row.excluded_amount || 0) > 0 ? 'used' : 'muted'] }, [
        h('span', t('distribution.partner.giftDeductionShort')),
        h('strong', `¥${money(row.excluded_amount)}`),
      ]),
      h('div', { class: 'gift-credit-line remaining' }, [
        h('span', t('distribution.partner.giftRemainingShort')),
        h('strong', `¥${money(giftRemainingAfter(row))}`),
      ]),
    ])

    const channelEventPager = (channel, pageInfo) => {
      if (pageInfo.totalPages <= 1) return null
      const ElPagination = resolveComponent('el-pagination')
      return h('div', { class: 'channel-event-pagination' }, [
        h(ElPagination, {
          currentPage: pageInfo.page,
          pageSize: PAGE_SIZE,
          total: pageInfo.totalRows,
          pagerCount: 5,
          layout: 'total, prev, pager, next',
          small: true,
          onCurrentChange: nextPage => setChannelPage(channel.key, nextPage, pageInfo.totalRows),
        }),
      ])
    }

    const channelEventTable = channel => {
      const pageInfo = pagedChannelRows(channel)
      return h('div', { class: 'channel-event-panel' }, [
        h('table', { class: 'channel-event-table' }, [
          h('colgroup', [
            h('col', { class: 'event-col-user' }),
            h('col', { class: 'event-col-type' }),
            h('col', { class: 'event-col-money' }),
            h('col', { class: 'event-col-gift' }),
            h('col', { class: 'event-col-money' }),
            h('col', { class: 'event-col-rate' }),
            h('col', { class: 'event-col-money' }),
            h('col', { class: 'event-col-time' }),
          ]),
          h('thead', h('tr', [
            h('th', t('distribution.columns.user')),
            h('th', { class: 'center' }, t('distribution.columns.event')),
            h('th', { class: 'center' }, t('distribution.columns.userEventIncome')),
            h('th', { class: 'center' }, t('distribution.columns.nonCommissionableDeduction')),
            h('th', { class: 'center' }, t('distribution.columns.commissionBase')),
            h('th', { class: 'center' }, t('distribution.columns.effectiveRate')),
            h('th', { class: 'center' }, t('distribution.columns.partnerCommission')),
            h('th', { class: 'center' }, t('distribution.columns.occurredAt')),
          ])),
          h('tbody', [
            ...pageInfo.rows.map(row => h('tr', { class: 'channel-event-row', key: row.id }, [
              h('td', [
                h('div', { class: 'row-primary text-clip', title: row.username || '-' }, row.username || '-'),
                h('div', { class: 'row-secondary text-clip', title: row.email || '' }, row.email || ''),
              ]),
              h('td', { class: 'center' }, eventCell(row)),
              h('td', { class: 'center cell-mono' }, `¥${money(row.gross_amount)}`),
              h('td', { class: 'gift-credit-cell center' }, giftCreditCell(row)),
              h('td', { class: 'center cell-mono calculation-base' }, `¥${money(row.commissionable_amount)}`),
              h('td', { class: 'center nowrap-cell' }, h('span', { class: 'rate-pill', title: rateBreakdownText(row), 'aria-label': rateBreakdownText(row) }, effectiveRateText(row))),
              h('td', { class: 'center cell-mono amount-strong channel-commission', 'aria-label': partnerFormulaText(row) }, `¥${money(row.commission_amount)}`),
              h('td', { class: 'center cell-mono time-cell' }, formatDateTime(row.occurred_at) || '-'),
            ])),
            !pageInfo.totalRows ? h('tr', [h('td', { colspan: 8, class: 'table-empty' }, t('distribution.empty.details'))]) : null,
          ]),
        ]),
        channelEventPager(channel, pageInfo),
      ])
    }

    const channelRow = channel => {
      const isExpanded = expandedSourceIds.value.has(channel.key)
      return h('div', { class: ['channel-accordion-item', { expanded: isExpanded }], key: channel.key }, [
        h('button', {
          type: 'button',
          class: 'channel-summary-row channel-rollup-row',
          'aria-expanded': String(isExpanded),
          onClick: () => toggleSource(channel.key),
        }, [
          h('div', { class: 'channel-source-cell' }, [
            h('span', { class: 'channel-source-name', title: channel.source_name || channel.source_id }, channel.source_name || channel.source_id),
            h('span', { class: 'channel-source-sub' }, t('distribution.summary.channelRowSub', { users: Number(channel.bound_user_count || 0), events: Number(channel.event_count || 0) })),
          ]),
          h('strong', { class: 'channel-money spend' }, `¥${money(channel.gross_income)}`),
          h('span', { class: ['channel-money', Number(channel.gift_total || 0) > 0 ? 'deduction' : 'muted'] }, `¥${money(channel.gift_total)}`),
          h('strong', { class: 'channel-money primary' }, `¥${money(channel.commission_amount)}`),
          h('span', { class: 'channel-toggle' }, [
            h(ElIcon, null, () => h(isExpanded ? ArrowDown : ArrowRight)),
            h('span', isExpanded ? t('distribution.actions.collapse') : t('distribution.actions.expand')),
          ]),
        ]),
        isExpanded ? channelEventTable(channel) : null,
      ])
    }

    const partnerSummaryList = (summary, rows, totalCommission, totalSpend) => {
      const channels = groupPartnerChannels(summary, rows)
      const totalGift = channels.reduce((sum, channel) => sum + Number(channel.gift_total || 0), 0)
      return h('div', { class: 'metric-card channel-overview-card' }, [
        h('div', { class: 'channel-overview-head' }, [
          h('div', { class: 'channel-overview-title' }, [
            h('div', { class: 'metric-label' }, t('distribution.summary.channelOverview')),
            h('div', { class: 'metric-sub' }, t('distribution.summary.channelOverviewSub', { channels: channels.length, events: rows.length })),
          ]),
          h('div', { class: 'channel-overview-stats' }, [
            summaryMetric(t('distribution.summary.channelSpend'), `¥${money(totalSpend)}`),
            summaryMetric(t('distribution.summary.channelGift'), `¥${money(totalGift)}`),
            summaryMetric(t('distribution.summary.payableCommission'), `¥${money(totalCommission)}`),
            h('span', { class: 'channel-count-pill' }, t('distribution.summary.channelsCount', { count: channels.length })),
          ]),
        ]),
        partnerFormulaPanel(),
        channels.length > 1
          ? h('div', { class: 'channel-summary-table' }, [
            h('div', { class: 'channel-summary-head' }, [
              h('span', t('distribution.columns.channel')),
              h('span', t('distribution.summary.channelSpend')),
              h('span', t('distribution.summary.channelGift')),
              h('span', t('distribution.summary.channelCommissionTotal')),
              h('span', t('distribution.columns.details')),
            ]),
            h('div', { class: 'channel-summary-body' }, channels.map(channelRow)),
          ])
          : channels.length === 1
            ? h('div', { class: 'single-channel-event-table' }, channelEventTable(channels[0]))
          : h('div', { class: 'channel-summary-empty' }, t('distribution.empty.details')),
      ])
    }
    return () => {
      const summary = props.items || []
      const rows = props.rows || []
      const totalRevenue = summary.reduce((sum, item) => sum + Number(props.mode === 'sales' ? item.net_amount : item.commissionable_income || 0), 0)
      const totalSpend = props.mode === 'partner'
        ? rows.reduce((sum, row) => sum + Number(row.gross_amount || 0), 0)
        : totalRevenue
      const totalCommission = summary.reduce((sum, item) => sum + Number(item.commission_amount || 0), 0)
      const primaryValue = props.mode === 'sales' ? totalRevenue : totalCommission
      const primaryLabel = props.mode === 'sales' ? t('distribution.summary.netRechargePerformance') : t('distribution.summary.payableCommission')
      const primarySub = props.mode === 'sales'
        ? t('distribution.summary.salesEvents', { count: rows.length })
        : t('distribution.summary.partnerEvents', { count: rows.length })
      if (props.mode === 'partner') {
        return h('div', { class: 'partner-summary-board' }, [
          partnerSummaryList(summary, rows, primaryValue, totalSpend),
        ])
      }
      return h('div', { class: 'summary-grid' }, [
        h('div', { class: 'metric-card metric-main' }, [
          h('div', { class: 'metric-label' }, primaryLabel),
          h('div', { class: 'metric-value' }, `¥${money(primaryValue)}`),
          h('div', { class: 'metric-sub' }, primarySub),
        ]),
        ...summary.map(item => h('div', { class: 'metric-card', key: item.source_id }, [
          h('div', { class: 'metric-label' }, item.source_name || item.source_id),
          h('div', { class: 'metric-value' }, props.mode === 'sales' ? `¥${money(item.net_amount)}` : `¥${money(item.commission_amount)}`),
          h('div', { class: 'metric-sub' }, t('distribution.summary.rechargeRefund', { recharge: money(item.recharge_amount), refund: money(item.refund_amount) })),
        ])),
      ])
    }
  },
})
const RevenueTable = defineComponent({
  name: 'RevenueTable',
  props: { items: Array, loading: Boolean, mode: String, page: Number, pageSize: Number, total: Number },
  emits: ['page-change'],
  setup(props, { emit }) {
    const ElIcon = resolveComponent('el-icon')
    const referenceCell = row => {
      const referenceNo = row.reference_no || ''
      if (!referenceNo) return h('span', { class: 'muted-text' }, '-')
      return h('button', {
        type: 'button',
        class: 'reference-pill',
        title: t('distribution.messages.referenceTooltip', { referenceNo }),
        onClick: event => {
          event.stopPropagation()
          copyText(referenceNo, t('distribution.messages.referenceCopied'))
        },
      }, [
        h('span', { class: 'reference-text' }, shortReferenceNo(referenceNo)),
        h(ElIcon, { class: 'reference-copy' }, () => h(CopyDocument)),
      ])
    }
    const deductionCell = row => props.mode === 'partner'
      ? h('span', {
        class: ['deduction-amount', Number(row.excluded_amount || 0) > 0 ? 'has-deduction' : ''],
        'aria-label': t('distribution.partner.excludedHelp'),
      }, `¥${money(row.excluded_amount)}`)
      : `¥${money(row.excluded_amount)}`
    const rateCell = row => props.mode === 'partner'
      ? h('span', { class: 'rate-pill', title: rateBreakdownText(row), 'aria-label': rateBreakdownText(row) }, effectiveRateText(row))
      : percentText(row.commission_rate)
    const revenueTableColgroup = () => {
      if (props.mode === 'sales') {
        return h('colgroup', [
          h('col', { class: 'col-rev-source' }),
          h('col', { class: 'col-rev-user' }),
          h('col', { class: 'col-rev-event' }),
          h('col', { class: 'col-rev-ref' }),
          h('col', { class: 'col-rev-money' }),
          h('col', { class: 'col-rev-time' }),
        ])
      }
      return h('colgroup', [
        h('col', { class: 'col-rev-source' }),
        h('col', { class: 'col-rev-user' }),
        h('col', { class: 'col-rev-event' }),
        h('col', { class: 'col-rev-ref' }),
        h('col', { class: 'col-rev-money' }),
        h('col', { class: 'col-rev-money-sm' }),
        h('col', { class: 'col-rev-money' }),
        h('col', { class: 'col-rev-rate' }),
        h('col', { class: 'col-rev-money' }),
        h('col', { class: 'col-rev-time' }),
      ])
    }
    const revenueTableHead = () => {
      const cells = [
        h('th', t('distribution.columns.source')),
        h('th', t('distribution.columns.user')),
        h('th', t('distribution.columns.event')),
        h('th', t('distribution.columns.referenceNo')),
      ]
      if (props.mode === 'sales') {
        cells.push(
          h('th', { class: 'right' }, t('distribution.columns.salesRechargeAmount')),
          h('th', t('distribution.columns.occurredAt')),
        )
      } else {
        cells.push(
          h('th', { class: 'right' }, t('distribution.columns.userEventIncome')),
          h('th', { class: 'right' }, t('distribution.columns.nonCommissionableDeduction')),
          h('th', { class: 'right' }, t('distribution.columns.commissionBase')),
          h('th', t('distribution.columns.effectiveRate')),
          h('th', { class: 'right' }, t('distribution.columns.partnerCommission')),
          h('th', t('distribution.columns.occurredAt')),
        )
      }
      return h('thead', h('tr', cells))
    }
    const revenueTableRow = row => {
      const cells = [
        h('td', [h('div', { class: 'row-primary text-clip', title: row.source_name || '-' }, row.source_name || '-')]),
        h('td', [
          h('div', { class: 'row-primary text-clip', title: row.username || '-' }, row.username || '-'),
          h('div', { class: 'row-secondary text-clip', title: row.email || '' }, row.email || ''),
          props.mode === 'partner' ? h('div', { class: 'user-credit-line' }, creditRemainingShortText(row)) : null,
        ]),
        h('td', { class: 'nowrap-cell' }, eventText(row.event_type)),
        h('td', { class: 'reference-cell' }, referenceCell(row)),
      ]
      if (props.mode === 'sales') {
        cells.push(
          h('td', { class: 'right cell-mono amount-strong' }, `¥${money(row.gross_amount)}`),
          h('td', { class: 'cell-mono time-cell' }, formatDateTime(row.occurred_at) || '-'),
        )
      } else {
        cells.push(
          h('td', { class: 'right cell-mono' }, `¥${money(row.gross_amount)}`),
          h('td', { class: 'right cell-mono calculation-muted' }, deductionCell(row)),
          h('td', { class: 'right cell-mono calculation-base' }, `¥${money(row.commissionable_amount)}`),
          h('td', { class: 'nowrap-cell' }, rateCell(row)),
          h('td', { class: ['right cell-mono', 'amount-strong channel-commission'], 'aria-label': partnerFormulaText(row) }, `¥${money(row.commission_amount)}`),
          h('td', { class: 'cell-mono time-cell' }, formatDateTime(row.occurred_at) || '-'),
        )
      }
      return h('tr', { class: 'data-row', key: row.id }, cells)
    }
    const partnerFormulaPanel = () => h('div', { class: 'partner-formula-panel' }, [
      h('div', { class: 'partner-formula-strip' }, [
        h('span', { class: 'calc-op calc-paren' }, '('),
        h('div', { class: 'calc-step' }, [
          h('span', t('distribution.columns.userEventIncome')),
        ]),
        h('span', { class: 'calc-op' }, '-'),
        h('div', { class: 'calc-step' }, [
          h('span', t('distribution.columns.nonCommissionableDeduction')),
        ]),
        h('span', { class: 'calc-op' }, '='),
        h('div', { class: 'calc-step' }, [
          h('span', t('distribution.columns.commissionBase')),
        ]),
        h('span', { class: 'calc-op calc-paren' }, ')'),
        h('span', { class: 'calc-op' }, '×'),
        h('div', { class: 'calc-step' }, [
          h('span', t('distribution.columns.effectiveRate')),
        ]),
        h('span', { class: 'calc-op' }, '='),
        h('div', { class: 'calc-step final' }, [
          h('span', t('distribution.columns.partnerCommission')),
        ]),
      ]),
      h('div', { class: 'partner-formula-notes' }, [
        h('div', { class: 'formula-note' }, [
          h('b', t('distribution.columns.nonCommissionableDeduction')),
          h('span', t('distribution.partner.deductionDefinition')),
        ]),
        h('div', { class: 'formula-note' }, [
          h('b', t('distribution.partner.remainingCreditLabel')),
          h('span', t('distribution.partner.remainingDefinition')),
        ]),
      ]),
    ])
    return () => h('div', { class: 'content-card' }, [
      h('div', { class: 'card-header' }, h('div', [
        h('h3', props.mode === 'sales' ? t('distribution.sales.title') : t('distribution.partner.title')),
        h('div', { class: 'card-sub' }, props.mode === 'sales' ? t('distribution.sales.subtitle') : t('distribution.partner.subtitle')),
      ])),
      h('div', { class: 'card-body' }, [
        props.mode === 'partner' ? partnerFormulaPanel() : null,
        h('div', { class: 'table-scroll' }, h('table', { class: ['data-table', 'distribution-table', 'revenue-table', props.mode === 'partner' ? 'partner-revenue-table' : 'sales-revenue-table'] }, [
          revenueTableColgroup(),
          revenueTableHead(),
          h('tbody', [
            ...(props.items || []).map(revenueTableRow),
            !(props.items || []).length ? h('tr', [h('td', { colspan: props.mode === 'partner' ? 10 : 8, class: 'table-empty' }, t('distribution.empty.details'))]) : null,
          ]),
        ])),
        Math.ceil(Number(props.total || 0) / Number(props.pageSize || PAGE_SIZE)) > 1
          ? h('div', { class: 'page-nav' }, [
            h(resolveComponent('el-pagination'), {
              currentPage: props.page || 1,
              pageSize: Number(props.pageSize || PAGE_SIZE),
              total: Number(props.total || 0),
              pagerCount: 7,
              layout: 'total, prev, pager, next',
              small: true,
              onCurrentChange: nextPage => emit('page-change', nextPage),
            }),
          ])
          : null,
      ]),
    ])
  },
})
</script>

<style scoped>
.distribution-page {
  min-height: 100%;
}
.distribution-header {
  gap: 16px;
}
.overview-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 14px;
  margin-bottom: 18px;
}
.owner-overview-grid .distribution-metric {
  min-height: 116px;
}
.distribution-metric {
  padding: 16px 18px;
}
.distribution-metric .metric-value {
  font-size: 24px;
  letter-spacing: 0;
}
.distribution-page .tab-panel {
  display: grid;
  gap: 18px;
}
.distribution-tabs {
  display: flex;
  gap: 6px;
  padding: 6px;
  margin-bottom: 18px;
  overflow-x: auto;
}
.distribution-tabs.owner-tabs {
  width: max-content;
  max-width: 100%;
}
.tab-btn {
  min-height: 38px;
  padding: 0 12px;
  border: 1px solid transparent;
  border-radius: 7px;
  background: transparent;
  color: var(--color-text-secondary);
  font-weight: 700;
  cursor: pointer;
  white-space: nowrap;
  display: inline-flex;
  align-items: center;
  gap: 8px;
}
.tab-btn b {
  min-width: 22px;
  height: 20px;
  padding: 0 6px;
  border-radius: 10px;
  background: var(--color-bg-hover);
  color: var(--color-text-muted);
  font-size: 11px;
  line-height: 20px;
  text-align: center;
}
.tab-btn.active,
.tab-btn:hover {
  background: var(--color-primary-bg);
  border-color: rgba(124, 58, 237, 0.16);
  color: var(--color-primary-dark);
}
.tab-btn.active b {
  background: #fff;
  color: var(--color-primary-dark);
}
.filter-card {
  margin-bottom: 0;
}
.card-body-pad {
  padding: 16px;
}
.filters {
  display: grid;
  grid-template-columns: minmax(260px, 1.3fr) minmax(160px, 0.7fr) minmax(150px, 0.6fr) auto;
  gap: 10px;
  align-items: center;
}
.filters.owner-user-filters {
  grid-template-columns: minmax(260px, 1fr) auto;
}
.filters.without-source {
  grid-template-columns: minmax(180px, 0.7fr) minmax(170px, 0.6fr) auto;
}
.settlement-filter-card .card-body-pad {
  padding: 10px 12px;
}
.settlement-filters {
  --settlement-filter-height: 36px;
  grid-template-columns: minmax(260px, 1fr) minmax(180px, 0.48fr) minmax(180px, 0.48fr) 148px;
  gap: 10px;
}
.settlement-filters.without-source {
  grid-template-columns: 300px 220px 148px;
  justify-content: start;
}
.settlement-filters .filter-item {
  min-width: 0;
  height: var(--settlement-filter-height);
}
:global(.distribution-page .settlement-filters .el-date-editor),
:global(.distribution-page .settlement-filters .el-input),
:global(.distribution-page .settlement-filters .el-input__wrapper),
:global(.distribution-page .settlement-filters .ds),
:global(.distribution-page .settlement-filters .ds-trigger) {
  height: var(--settlement-filter-height);
  min-height: var(--settlement-filter-height);
}
:global(.distribution-page .settlement-filters .ds-trigger) {
  padding: 0 10px;
}
.filter-item {
  width: 100%;
}
.filter-item.wide {
  min-width: 220px;
}
.filter-item.date-range {
  min-width: 300px;
}
.filter-item.month-filter {
  min-width: 170px;
}
.filter-actions {
  display: flex;
  gap: 8px;
  justify-content: flex-end;
}
.settlement-filter-actions {
  display: grid;
  grid-template-columns: 78px 62px;
  justify-content: end;
}
.settlement-filter-actions .filter-btn {
  height: var(--settlement-filter-height);
  padding: 0 10px;
}
.settlement-empty-state {
  min-height: 58px;
  border-bottom: 1px solid var(--color-border-light);
  color: var(--color-text-primary);
  font-size: 13px;
  font-weight: 500;
  display: flex;
  align-items: center;
  justify-content: center;
}
:global(.distribution-page .report-filter-card .card-body-pad) {
  padding: 10px 12px;
}
:global(.distribution-page .report-filter-row) {
  --report-filter-height: 36px;
  display: grid;
  gap: 10px;
  align-items: center;
  grid-template-columns: repeat(4, minmax(0, 1fr)) 264px;
}
:global(.distribution-page .report-filter-row.without-source.sales-only) {
  grid-template-columns: minmax(260px, 1fr) minmax(220px, 1fr) 264px;
}
:global(.distribution-page .report-filter-row.without-source.with-event) {
  grid-template-columns: minmax(260px, 1fr) minmax(220px, 0.8fr) minmax(220px, 0.8fr) 264px;
}
:global(.distribution-page .report-filter-row .filter-item) {
  width: 100%;
  height: var(--report-filter-height);
  min-width: 0;
}
:global(.distribution-page .report-filter-row .filter-item.date-range),
:global(.distribution-page .report-filter-row .filter-item.wide) {
  min-width: 0;
}
:global(.distribution-page .report-filter-row .el-date-editor.filter-item),
:global(.distribution-page .report-filter-row .el-date-editor--daterange) {
  width: 100%;
}
:global(.distribution-page .report-filter-row .el-date-editor),
:global(.distribution-page .report-filter-row .el-input),
:global(.distribution-page .report-filter-row .el-input__wrapper),
:global(.distribution-page .report-filter-row .ds),
:global(.distribution-page .report-filter-row .ds-trigger) {
  height: var(--report-filter-height);
  min-height: var(--report-filter-height);
}
:global(.distribution-page .report-filter-row .ds-trigger) {
  padding: 0 10px;
}
:global(.distribution-page .report-filter-actions) {
  justify-self: end;
  grid-column: -2 / -1;
  display: grid;
  grid-template-columns: 78px 70px 100px;
  gap: 8px;
  min-width: 0;
}
:global(.distribution-page .report-action-btn) {
  appearance: none;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  height: var(--report-filter-height);
  width: 100%;
  padding: 0 8px;
  border-radius: 7px;
  border: 1px solid var(--color-border);
  background: #fff;
  color: var(--color-text-secondary);
  font-size: 12px;
  font-weight: 700;
  line-height: 1;
  cursor: pointer;
  white-space: nowrap;
  transition: border-color var(--transition-fast), color var(--transition-fast), background var(--transition-fast);
}
:global(.distribution-page .report-action-btn:hover) {
  border-color: var(--color-primary);
  color: var(--color-primary);
}
:global(.distribution-page .report-action-btn.primary) {
  border-color: var(--color-primary);
  background: var(--color-primary);
  color: #fff;
}
.filter-btn,
.btn-action {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  height: 34px;
  padding: 0 13px;
  border-radius: 7px;
  border: 1px solid var(--color-border);
  background: #fff;
  color: var(--color-text-secondary);
  font-size: 12px;
  font-weight: 700;
  line-height: 1;
  cursor: pointer;
  white-space: nowrap;
  transition: border-color var(--transition-fast), color var(--transition-fast), background var(--transition-fast);
}
.filter-btn:hover,
.btn-action:hover {
  border-color: var(--color-primary);
  color: var(--color-primary);
}
.filter-btn.primary {
  border-color: var(--color-primary);
  background: var(--color-primary);
  color: #fff;
}
.card-primary-action {
  flex: 0 0 auto;
}
.owner-source-list {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
  gap: 14px;
}
.owner-source-card {
  display: grid;
  gap: 14px;
  min-width: 0;
  padding: 18px;
  border: 1px solid var(--color-border);
  border-radius: 8px;
  background: #fff;
  box-shadow: var(--shadow-sm);
}
.owner-source-head {
  display: flex;
  align-items: center;
  gap: 12px;
  min-width: 0;
}
.owner-source-title {
  min-width: 0;
}
.owner-source-title h3 {
  margin: 0;
  font-size: 17px;
  font-weight: 800;
  color: var(--color-text-primary);
  letter-spacing: 0;
}
.owner-source-code {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
}
.owner-source-code > div {
  min-width: 0;
  padding: 10px 12px;
  border-radius: 7px;
  background: #f8fafc;
}
.owner-source-label {
  display: block;
  margin-bottom: 6px;
  color: var(--color-text-muted);
  font-size: 11px;
  font-weight: 700;
}
.owner-source-code strong {
  display: block;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--color-text-primary);
  font-size: 13px;
}
.owner-source-link {
  min-height: 34px;
  padding: 8px 10px;
  border: 1px dashed var(--color-border);
  border-radius: 7px;
  background: #fcfcfd;
  color: var(--color-text-secondary);
  font-family: var(--font-mono);
  font-size: 12px;
  line-height: 18px;
}
.owner-source-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.owner-empty {
  grid-column: 1 / -1;
  padding: 20px;
  color: var(--color-text-muted);
  text-align: center;
}
.filter-btn:disabled,
.btn-action:disabled {
  cursor: not-allowed;
  opacity: 0.55;
}
.btn-action:disabled:hover {
  border-color: var(--color-border);
  background: #fff;
  color: var(--color-text-secondary);
}
.btn-action {
  height: 29px;
  padding: 0 9px;
  font-weight: 600;
}
.btn-action.icon-action {
  width: 30px;
  padding: 0;
}
.btn-action.danger {
  color: var(--accent-rose);
}
.btn-action.danger:hover {
  border-color: var(--accent-rose);
  background: #fef2f2;
}
.btn-action.success {
  color: var(--color-success);
}
.btn-action.success:hover {
  border-color: var(--color-success);
  background: #ecfdf5;
}
.card-count {
  color: var(--color-text-muted);
  font-size: 12px;
  font-family: var(--font-mono);
}
.table-scroll {
  width: 100%;
  overflow-x: auto;
  -webkit-overflow-scrolling: touch;
}
.distribution-table {
  min-width: 1040px;
  table-layout: fixed;
}
.sources-table {
  min-width: 1080px;
}
.sources-table .col-source { width: 24%; }
.sources-table .col-code { width: 16%; }
.sources-table .col-bound { width: 8%; }
.sources-table .col-status { width: 8%; }
.sources-table .col-time { width: 14%; }
.sources-table .col-actions { width: 30%; }
.attributions-table .col-user { width: 250px; }
.attributions-table .col-source { width: 260px; }
.attributions-table .col-ref { width: 120px; }
.attributions-table .col-time { width: 150px; }
.attributions-table .col-note { width: 190px; }
.attributions-table .col-actions-sm { width: 230px; }
.owner-attributions-table {
  min-width: 760px;
}
.owner-attributions-table .col-user { width: 34%; }
.owner-attributions-table .col-source { width: 22%; }
.owner-attributions-table .col-time { width: 18%; }
.owner-attributions-table .col-note { width: 18%; }
.owner-attributions-table .col-actions-sm { width: 110px; }
.settlements-table .col-source { width: 230px; }
.settlements-table .col-period { width: 110px; }
.settlements-table .col-money { width: 140px; }
.settlements-table .col-status { width: 100px; }
.settlements-table .col-time { width: 150px; }
.settlements-table .col-actions { width: 300px; }
.revenue-table {
  min-width: 1220px;
}
.revenue-table .col-rev-source { width: 170px; }
.revenue-table .col-rev-user { width: 220px; }
.revenue-table .col-rev-event { width: 76px; }
.revenue-table .col-rev-ref { width: 120px; }
.revenue-table .col-rev-money { width: 112px; }
.revenue-table .col-rev-money-sm { width: 96px; }
.revenue-table .col-rev-rate { width: 76px; }
.revenue-table .col-rev-time { width: 120px; }
:global(.distribution-page .revenue-table) {
  min-width: 1220px;
  table-layout: fixed;
}
:global(.distribution-page .revenue-table .col-rev-source) { width: 15%; }
:global(.distribution-page .revenue-table .col-rev-user) { width: 21%; }
:global(.distribution-page .revenue-table .col-rev-event) { width: 7%; }
:global(.distribution-page .revenue-table .col-rev-ref) { width: 9%; }
:global(.distribution-page .revenue-table .col-rev-money) { width: 9%; }
:global(.distribution-page .revenue-table .col-rev-money-sm) { width: 8%; }
:global(.distribution-page .revenue-table .col-rev-rate) { width: 6%; }
:global(.distribution-page .revenue-table .col-rev-time) { width: 8%; }
:global(.distribution-page .sales-revenue-table) {
  min-width: 780px;
}
:global(.distribution-page .sales-revenue-table .col-rev-source) { width: 18%; }
:global(.distribution-page .sales-revenue-table .col-rev-user) { width: 24%; }
:global(.distribution-page .sales-revenue-table .col-rev-event) { width: 12%; }
:global(.distribution-page .sales-revenue-table .col-rev-ref) { width: 18%; }
:global(.distribution-page .sales-revenue-table .col-rev-money) { width: 14%; }
:global(.distribution-page .sales-revenue-table .col-rev-time) { width: 14%; }
:global(.distribution-page .partner-revenue-table) {
  min-width: 1140px;
}
:global(.distribution-page .partner-revenue-table .col-rev-source) { width: 13%; }
:global(.distribution-page .partner-revenue-table .col-rev-user) { width: 20%; }
:global(.distribution-page .partner-revenue-table .col-rev-event) { width: 7%; }
:global(.distribution-page .partner-revenue-table .col-rev-ref) { width: 9%; }
:global(.distribution-page .partner-revenue-table .col-rev-money) { width: 9%; }
:global(.distribution-page .partner-revenue-table .col-rev-money-sm) { width: 8%; }
:global(.distribution-page .partner-revenue-table .col-rev-rate) { width: 7%; }
:global(.distribution-page .partner-revenue-table .col-rev-time) { width: 9%; }
.distribution-table th,
.distribution-table td {
  overflow: hidden;
}
:global(.distribution-page .revenue-table th),
:global(.distribution-page .revenue-table td) {
  overflow: hidden;
}
.source-cell {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}
.source-avatar {
  width: 34px;
  height: 34px;
  border-radius: 8px;
  display: grid;
  place-items: center;
  flex: 0 0 auto;
  color: #fff;
  font-size: 13px;
  font-weight: 800;
  background: #475569;
}
.source-avatar.sales_rep {
  background: #2563eb;
}
.source-avatar.partner_channel {
  background: #059669;
}
.source-main {
  min-width: 0;
}
.row-primary {
  font-size: 13px;
  font-weight: 700;
  color: var(--color-text-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
:global(.distribution-page .revenue-table .row-primary) {
  font-size: 13px;
  font-weight: 700;
  color: var(--color-text-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.row-secondary {
  margin-top: 4px;
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
  max-width: 100%;
  overflow: hidden;
  color: var(--color-text-muted);
  font-size: 11px;
  font-family: var(--font-mono);
}
:global(.distribution-page .revenue-table .row-secondary) {
  margin-top: 4px;
  display: block;
  min-width: 0;
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--color-text-muted);
  font-size: 11px;
  font-family: var(--font-mono);
}
.row-secondary .text-clip {
  flex: 1 1 auto;
}
.owner-line {
  display: block;
  color: var(--color-text-secondary);
  font-family: var(--font-sans);
  font-weight: 600;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.text-clip {
  display: block;
  min-width: 0;
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.muted-text {
  color: var(--color-text-muted);
}
:global(.distribution-page .revenue-table .muted-text) {
  color: var(--color-text-muted);
}
.subtle-id {
  color: var(--color-text-muted);
  font-size: 11px;
}
:global(.distribution-page .revenue-table .amount-strong) {
  color: var(--color-text-primary);
  font-weight: 800;
}
:global(.distribution-page .revenue-table .calculation-muted) {
  color: var(--color-text-muted);
}
:global(.distribution-page .revenue-table .deduction-amount) {
  color: var(--color-text-secondary);
  font-weight: 800;
}
:global(.distribution-page .revenue-table .deduction-amount.has-deduction) {
  color: #b45309;
}
:global(.distribution-page .revenue-table .calculation-base) {
  color: var(--color-text-secondary);
  font-weight: 700;
}
:global(.distribution-page .revenue-table .channel-commission) {
  color: var(--color-primary-dark);
}
:global(.distribution-page .revenue-table .time-cell) {
  font-size: 11px;
}
:global(.distribution-page .revenue-table .nowrap-cell) {
  white-space: nowrap;
}
:global(.distribution-page .revenue-table .rate-pill) {
  display: inline-flex;
  align-items: center;
  height: 24px;
  padding: 0 8px;
  border-radius: 12px;
  background: #f8fafc;
  color: var(--color-text-secondary);
  font-family: var(--font-mono);
  font-size: 11px;
  font-weight: 800;
  white-space: nowrap;
}
:global(.distribution-page .revenue-table .rate-pill.unconfigured) {
  color: #64748b;
  background: #f1f5f9;
  font-family: var(--font-sans);
}
:global(.distribution-page .revenue-table .user-credit-line) {
  display: inline-flex;
  align-items: center;
  max-width: 100%;
  min-height: 20px;
  margin-top: 6px;
  padding: 0 7px;
  border-radius: 10px;
  background: #f8fafc;
  color: #64748b;
  font-family: var(--font-sans);
  font-size: 11px;
  font-weight: 700;
  line-height: 20px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
:global(.distribution-page .channel-event-table .row-primary) {
  color: var(--color-text-primary);
  font-size: 13px;
  font-weight: 700;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
:global(.distribution-page .channel-event-table .row-secondary) {
  display: block;
  min-width: 0;
  max-width: 100%;
  margin-top: 4px;
  color: var(--color-text-muted);
  font-family: var(--font-mono);
  font-size: 11px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
:global(.distribution-page .channel-event-table .text-clip) {
  display: block;
  min-width: 0;
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
:global(.distribution-page .channel-event-table .amount-strong) {
  color: var(--color-text-primary);
  font-weight: 800;
}
:global(.distribution-page .channel-event-table .calculation-muted) {
  color: var(--color-text-muted);
}
:global(.distribution-page .channel-event-table .deduction-amount) {
  color: var(--color-text-secondary);
  font-weight: 800;
}
:global(.distribution-page .channel-event-table .deduction-amount.has-deduction) {
  color: #b45309;
}
:global(.distribution-page .channel-event-table .calculation-base) {
  color: var(--color-text-secondary);
  font-weight: 700;
}
:global(.distribution-page .channel-event-table .channel-commission) {
  color: var(--color-primary-dark);
}
:global(.distribution-page .channel-event-table .nowrap-cell) {
  white-space: nowrap;
}
:global(.distribution-page .channel-event-table .rate-pill) {
  display: inline-flex;
  align-items: center;
  height: 24px;
  padding: 0 8px;
  border-radius: 12px;
  background: #f8fafc;
  color: var(--color-text-secondary);
  font-family: var(--font-mono);
  font-size: 11px;
  font-weight: 800;
  white-space: nowrap;
}
:global(.distribution-page .channel-event-table .rate-pill.unconfigured) {
  color: #64748b;
  background: #f1f5f9;
  font-family: var(--font-sans);
}
:global(.distribution-page .channel-event-table .user-credit-line) {
  display: inline-flex;
  align-items: center;
  max-width: 100%;
  min-height: 20px;
  margin-top: 6px;
  padding: 0 7px;
  border-radius: 10px;
  background: #f8fafc;
  color: #64748b;
  font-family: var(--font-sans);
  font-size: 11px;
  font-weight: 700;
  line-height: 20px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
:global(.distribution-page .channel-event-table .gift-credit-stack) {
  display: inline-grid;
  justify-items: center;
  gap: 4px;
  min-width: 0;
}
:global(.distribution-page .channel-event-table .gift-credit-line) {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  min-width: 0;
  color: var(--color-text-muted);
  font-size: 11px;
  white-space: nowrap;
}
:global(.distribution-page .channel-event-table .gift-credit-line span) {
  flex: 0 0 auto;
}
:global(.distribution-page .channel-event-table .gift-credit-line strong) {
  flex: 0 0 auto;
  font-family: var(--font-mono);
  font-size: 12px;
  font-weight: 900;
  letter-spacing: 0;
}
:global(.distribution-page .channel-event-table .gift-credit-line.used strong) {
  color: #c2410c;
}
:global(.distribution-page .channel-event-table .gift-credit-line.remaining strong) {
  color: #64748b;
}
:global(.distribution-page .channel-event-table .gift-credit-line.muted strong) {
  color: var(--color-text-muted);
}
.reference-cell {
  min-width: 0;
}
:global(.distribution-page .revenue-table .reference-cell) {
  min-width: 0;
}
:global(.distribution-page .channel-event-table .reference-cell) {
  min-width: 0;
}
.reference-pill {
  appearance: none;
  display: inline-flex;
  align-items: center;
  max-width: 100%;
  height: 26px;
  padding: 0 7px;
  border: 1px solid transparent;
  border-radius: 6px;
  background: var(--color-bg-hover);
  color: var(--color-text-secondary);
  font-family: var(--font-mono);
  font-size: 11px;
  font-weight: 800;
  line-height: 1;
  cursor: pointer;
  overflow: hidden;
  white-space: nowrap;
  transition: border-color var(--transition-fast), color var(--transition-fast), background var(--transition-fast);
}
:global(.distribution-page .revenue-table .reference-pill) {
  appearance: none;
  display: inline-flex;
  align-items: center;
  max-width: 100%;
  height: 26px;
  padding: 0 7px;
  border: 1px solid transparent;
  border-radius: 6px;
  background: var(--color-bg-hover);
  color: var(--color-text-secondary);
  font-family: var(--font-mono);
  font-size: 11px;
  font-weight: 800;
  line-height: 1;
  cursor: pointer;
  overflow: hidden;
  white-space: nowrap;
  transition: border-color var(--transition-fast), color var(--transition-fast), background var(--transition-fast);
}
:global(.distribution-page .channel-event-table .reference-pill) {
  appearance: none;
  display: inline-flex;
  align-items: center;
  max-width: 100%;
  height: 26px;
  padding: 0 7px;
  border: 1px solid transparent;
  border-radius: 6px;
  background: var(--color-bg-hover);
  color: var(--color-text-secondary);
  font-family: var(--font-mono);
  font-size: 11px;
  font-weight: 800;
  line-height: 1;
  cursor: pointer;
  overflow: hidden;
  white-space: nowrap;
  transition: border-color var(--transition-fast), color var(--transition-fast), background var(--transition-fast);
}
.reference-pill:hover {
  border-color: var(--color-primary);
  background: #fff;
  color: var(--color-primary);
}
:global(.distribution-page .revenue-table .reference-pill:hover) {
  border-color: var(--color-primary);
  background: #fff;
  color: var(--color-primary);
}
:global(.distribution-page .channel-event-table .reference-pill:hover) {
  border-color: var(--color-primary);
  background: #fff;
  color: var(--color-primary);
}
.reference-text {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
:global(.distribution-page .revenue-table .reference-text) {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
:global(.distribution-page .channel-event-table .reference-text) {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.reference-copy {
  flex: 0 0 auto;
  width: 0;
  margin-left: 0;
  opacity: 0;
  overflow: hidden;
  transition: width var(--transition-fast), margin var(--transition-fast), opacity var(--transition-fast);
}
:global(.distribution-page .revenue-table .reference-copy) {
  flex: 0 0 auto;
  width: 0;
  margin-left: 0;
  opacity: 0;
  overflow: hidden;
  transition: width var(--transition-fast), margin var(--transition-fast), opacity var(--transition-fast);
}
:global(.distribution-page .channel-event-table .reference-copy) {
  flex: 0 0 auto;
  width: 0;
  margin-left: 0;
  opacity: 0;
  overflow: hidden;
  transition: width var(--transition-fast), margin var(--transition-fast), opacity var(--transition-fast);
}
.reference-pill:hover .reference-copy {
  width: 14px;
  margin-left: 5px;
  opacity: 1;
}
:global(.distribution-page .revenue-table .reference-pill:hover .reference-copy) {
  width: 14px;
  margin-left: 5px;
  opacity: 1;
}
:global(.distribution-page .channel-event-table .reference-pill:hover .reference-copy) {
  width: 14px;
  margin-left: 5px;
  opacity: 1;
}
.type-pill {
  display: inline-flex;
  align-items: center;
  height: 20px;
  padding: 0 7px;
  border-radius: 10px;
  font-size: 11px;
  font-weight: 700;
  font-family: var(--font-sans);
}
.type-pill.sales_rep {
  background: #eff6ff;
  color: #1d4ed8;
}
.type-pill.partner_channel {
  background: #ecfdf5;
  color: #047857;
}
.code-stack {
  min-width: 0;
}
.code-line {
  display: flex;
  align-items: center;
  gap: 8px;
}
.code-chip {
  display: inline-flex;
  align-items: center;
  height: 24px;
  padding: 0 8px;
  border-radius: 6px;
  background: var(--color-bg-hover);
}
.link-line,
.note-line {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.row-actions {
  display: inline-flex;
  flex-wrap: nowrap;
  gap: 6px;
  justify-content: flex-end;
}
.source-actions-cell {
  padding-left: 8px;
  padding-right: 8px;
}
.source-row-actions {
  width: 100%;
  justify-content: center;
  gap: 8px;
}
.source-action {
  min-width: 62px;
  height: 30px;
  padding: 0 8px;
  gap: 5px;
}
.source-action.blocked {
  opacity: 0.86;
  cursor: help;
}
.source-action.blocked:hover {
  border-color: var(--accent-rose);
  background: #fef2f2;
  color: var(--accent-rose);
}
.source-delete-wrap {
  display: inline-flex;
}
.source-action .el-icon {
  font-size: 14px;
}
:global(.el-message.distribution-delete-warning) {
  max-width: min(680px, calc(100vw - 32px));
  align-items: flex-start;
  padding: 12px 16px;
}
:global(.el-message.distribution-delete-warning .el-message__content) {
  line-height: 1.55;
  white-space: normal;
}
:global(.source-delete-block-dialog) {
  width: min(520px, calc(100vw - 32px));
}
:global(.source-delete-block-dialog .el-message-box__message) {
  color: var(--color-text-primary);
}
:global(.source-delete-block-content p),
:global(.source-delete-confirm p) {
  margin: 0 0 10px;
  line-height: 1.65;
}
:global(.source-delete-block-content ul) {
  margin: 10px 0 12px;
  padding-left: 18px;
}
:global(.source-delete-block-content li) {
  margin: 8px 0;
  line-height: 1.6;
}
:global(.source-delete-cleanup) {
  color: var(--color-success);
}
:global(.source-delete-note) {
  color: var(--color-text-muted);
  font-size: 13px;
}
.status-pill {
  display: inline-flex;
  align-items: center;
  height: 23px;
  padding: 0 8px;
  border-radius: 12px;
  font-size: 12px;
  font-weight: 700;
  white-space: nowrap;
}
.status-pill.tiny {
  height: 20px;
  padding: 0 7px;
  font-size: 11px;
}
.status-pill.active,
.status-pill.confirmed,
.status-pill.paid {
  background: #ecfdf5;
  color: #047857;
}
.status-pill.inactive,
.status-pill.void {
  background: #f1f5f9;
  color: #64748b;
}
.status-pill.draft {
  background: #fffbeb;
  color: #b45309;
}
.amount-strong {
  color: var(--color-text-primary);
  font-weight: 800;
}
.time-cell {
  font-size: 11px;
}
.empty-box {
  display: grid;
  justify-items: center;
  gap: 12px;
}
.empty-title {
  color: var(--color-text-secondary);
  font-weight: 700;
}
.summary-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(250px, 1fr));
  gap: 14px;
}
:global(.distribution-page .partner-summary-board) {
  display: block;
  min-width: 0;
}
.metric-main {
  border-color: rgba(124, 58, 237, 0.22);
  background: linear-gradient(180deg, #ffffff 0%, #fbfaff 100%);
}
.metric-sub {
  margin-top: 6px;
  color: var(--color-text-muted);
  font-size: 12px;
}
:global(.distribution-page .channel-overview-card) {
  min-width: 0;
  padding: 16px;
  border-color: rgba(124, 58, 237, 0.16);
  background: linear-gradient(180deg, #ffffff 0%, #fbfaff 100%);
}
:global(.distribution-page .channel-overview-head) {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}
:global(.distribution-page .channel-overview-title) {
  min-width: 180px;
}
:global(.distribution-page .channel-overview-stats) {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  flex-wrap: wrap;
  gap: 8px;
  min-width: 0;
}
:global(.distribution-page .channel-stat) {
  min-width: 126px;
  padding: 8px 10px;
  border: 1px solid var(--color-border-light);
  border-radius: 7px;
  background: #fff;
  display: grid;
  gap: 3px;
}
:global(.distribution-page .channel-stat span) {
  color: var(--color-text-muted);
  font-size: 11px;
  white-space: nowrap;
}
:global(.distribution-page .channel-stat strong) {
  color: var(--color-text-primary);
  font-family: var(--font-mono);
  font-size: 14px;
  font-weight: 900;
  line-height: 1.1;
  letter-spacing: 0;
  white-space: nowrap;
}
:global(.distribution-page .channel-count-pill) {
  flex: 0 0 auto;
  min-height: 36px;
  padding: 0 12px;
  border-radius: 18px;
  background: var(--color-primary-bg);
  color: var(--color-primary-dark);
  font-size: 12px;
  font-weight: 800;
  line-height: 36px;
}
:global(.distribution-page .channel-summary-table) {
  margin-top: 14px;
  border: 1px solid var(--color-border-light);
  border-radius: 8px;
  overflow-x: auto;
  background: #fff;
}
:global(.distribution-page .single-channel-event-table) {
  margin-top: 14px;
  border: 1px solid var(--color-border-light);
  border-radius: 8px;
  overflow-x: auto;
  background: #fff;
}
:global(.distribution-page .single-channel-event-table .channel-event-panel) {
  border-top: 0;
  background: #fff;
}
:global(.distribution-page .channel-summary-head),
:global(.distribution-page .channel-summary-row) {
  display: grid;
  grid-template-columns:
    minmax(260px, 1.7fr)
    minmax(140px, 0.9fr)
    minmax(140px, 0.9fr)
    minmax(140px, 0.9fr)
    minmax(92px, 0.6fr);
  align-items: center;
  gap: 12px;
  min-width: 780px;
}
:global(.distribution-page .channel-summary-head) {
  min-height: 36px;
  padding: 0 12px;
  background: var(--color-bg-tertiary);
  color: var(--color-text-muted);
  font-size: 11px;
  font-weight: 800;
}
:global(.distribution-page .channel-summary-head span:not(:first-child)),
:global(.distribution-page .channel-summary-row > :not(.channel-source-cell)) {
  justify-self: center;
  text-align: center;
}
:global(.distribution-page .channel-summary-body) {
  max-height: 560px;
  overflow-y: auto;
}
:global(.distribution-page .channel-summary-row) {
  width: 100%;
  min-height: 56px;
  padding: 9px 12px;
  border: 0;
  border-top: 1px solid var(--color-border-light);
  background: #fff;
  color: inherit;
  font: inherit;
  text-align: left;
}
:global(.distribution-page .channel-rollup-row) {
  cursor: pointer;
  transition: background var(--transition-fast), box-shadow var(--transition-fast);
}
:global(.distribution-page .channel-rollup-row:hover) {
  background: #faf9ff;
}
:global(.distribution-page .channel-accordion-item.expanded .channel-rollup-row) {
  background: #fbfaff;
  box-shadow: inset 3px 0 0 var(--color-primary);
}
:global(.distribution-page .channel-source-cell) {
  display: grid;
  gap: 3px;
  min-width: 0;
}
:global(.distribution-page .channel-source-name) {
  min-width: 0;
  color: var(--color-text-primary);
  font-size: 13px;
  font-weight: 800;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
:global(.distribution-page .channel-source-sub) {
  color: var(--color-text-muted);
  font-size: 11px;
}
:global(.distribution-page .channel-money) {
  min-width: 0;
  color: var(--color-text-secondary);
  font-family: var(--font-mono);
  font-size: 12px;
  font-weight: 800;
  letter-spacing: 0;
  text-align: center;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
:global(.distribution-page .channel-money.primary) {
  color: var(--color-primary-dark);
}
:global(.distribution-page .channel-money.spend) {
  color: var(--color-text-primary);
}
:global(.distribution-page .channel-money.deduction) {
  color: #c2410c;
}
:global(.distribution-page .channel-money.muted) {
  color: var(--color-text-muted);
}
:global(.distribution-page .channel-rate) {
  width: fit-content;
  min-height: 24px;
  padding: 0 8px;
  border-radius: 12px;
  background: var(--color-bg-hover);
  color: var(--color-text-secondary);
  font-family: var(--font-mono);
  font-size: 11px;
  font-weight: 800;
  line-height: 24px;
  letter-spacing: 0;
}
:global(.distribution-page .channel-toggle) {
  display: inline-flex;
  align-items: center;
  justify-content: flex-end;
  gap: 5px;
  color: var(--color-primary-dark);
  font-size: 12px;
  font-weight: 800;
  white-space: nowrap;
}
:global(.distribution-page .channel-toggle .el-icon) {
  font-size: 13px;
}
:global(.distribution-page .channel-event-panel) {
  min-width: 1040px;
  padding: 0 12px 12px;
  border-top: 1px solid var(--color-border-light);
  background: #fcfcff;
}
:global(.distribution-page .channel-event-table) {
  width: 100%;
  border-collapse: separate;
  border-spacing: 0;
  table-layout: fixed;
}
:global(.distribution-page .channel-event-table .event-col-user) {
  width: 18%;
}
:global(.distribution-page .channel-event-table .event-col-type) {
  width: 15%;
}
:global(.distribution-page .channel-event-table .event-col-money) {
  width: 11%;
}
:global(.distribution-page .channel-event-table .event-col-gift) {
  width: 15%;
}
:global(.distribution-page .channel-event-table .event-col-rate) {
  width: 9%;
  text-align: center;
}
:global(.distribution-page .channel-event-table .event-col-time) {
  width: 10%;
}
:global(.distribution-page .channel-event-table th) {
  padding: 10px 8px 8px;
  color: var(--color-text-muted);
  font-size: 11px;
  font-weight: 800;
  text-align: left;
}
:global(.distribution-page .channel-event-table td) {
  padding: 10px 8px;
  border-top: 1px solid var(--color-border-light);
  color: var(--color-text-secondary);
  font-size: 12px;
  vertical-align: middle;
}
:global(.distribution-page .channel-event-table th.right),
:global(.distribution-page .channel-event-table td.right) {
  text-align: right;
}
:global(.distribution-page .channel-event-table th.center),
:global(.distribution-page .channel-event-table td.center) {
  justify-content: center;
  text-align: center;
}
:global(.distribution-page .channel-event-table .gift-credit-cell) {
  text-align: center;
}
:global(.distribution-page .channel-event-table .time-cell) {
  text-align: center;
}
:global(.distribution-page .event-detail-cell) {
  display: grid;
  justify-items: center;
  gap: 3px;
  min-width: 0;
}
:global(.distribution-page .event-detail-meta) {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 5px;
  min-width: 0;
  max-width: 100%;
}
:global(.distribution-page .event-detail-label) {
  flex: 0 0 auto;
  height: 18px;
  padding: 0 5px;
  border-radius: 6px;
  background: #f3efff;
  color: var(--color-primary-dark);
  font-size: 10px;
  font-weight: 800;
  line-height: 18px;
}
:global(.distribution-page .event-detail-value) {
  min-width: 0;
  color: var(--color-text-secondary);
  font-family: var(--font-mono);
  font-size: 11px;
  font-weight: 700;
}
:global(.distribution-page .event-detail-cell .row-primary),
:global(.distribution-page .event-detail-cell .row-secondary),
:global(.distribution-page .event-detail-cell .event-detail-value) {
  max-width: 100%;
}
:global(.distribution-page .channel-event-row:hover td) {
  background: #fff;
}
:global(.distribution-page .channel-event-pagination) {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  padding: 10px 8px 0;
  border-top: 1px solid var(--color-border-light);
}
:global(.distribution-page .channel-event-table .reference-pill) {
  min-width: 0;
  max-width: 132px;
}
:global(.distribution-page .channel-summary-empty) {
  padding: 18px;
  color: var(--color-text-muted);
  text-align: center;
  font-size: 12px;
}
:global(.distribution-page .partner-formula-panel) {
  padding: 12px 16px;
  border-bottom: 1px solid var(--color-border-light);
  background: linear-gradient(180deg, #fff 0%, #fbfdff 100%);
  display: grid;
  gap: 10px;
}
:global(.distribution-page .channel-formula-panel) {
  margin-top: 14px;
  border: 1px solid var(--color-border-light);
  border-radius: 8px;
}
:global(.distribution-page .partner-formula-strip) {
  display: flex;
  align-items: center;
  gap: 7px;
  min-width: 0;
  flex-wrap: wrap;
}
:global(.distribution-page .calc-step) {
  display: inline-flex;
  align-items: center;
  min-height: 26px;
  padding: 0 9px;
  border: 1px solid var(--color-border-light);
  border-radius: 7px;
  background: #fff;
  color: var(--color-text-secondary);
  font-size: 12px;
  font-weight: 800;
  white-space: nowrap;
}
:global(.distribution-page .calc-step.final) {
  border-color: rgba(124, 58, 237, 0.22);
  background: var(--color-primary-bg);
  color: var(--color-primary-dark);
}
:global(.distribution-page .calc-op) {
  color: var(--color-text-muted);
  font-family: var(--font-mono);
  font-size: 13px;
  font-weight: 900;
}
:global(.distribution-page .partner-formula-notes) {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
  gap: 8px;
}
:global(.distribution-page .formula-note) {
  display: flex;
  gap: 6px;
  align-items: flex-start;
  min-width: 0;
  padding: 8px 10px;
  border: 1px solid var(--color-border-light);
  border-radius: 7px;
  background: #fff;
  color: var(--color-text-muted);
  font-size: 11px;
  line-height: 1.4;
}
:global(.distribution-page .formula-note b) {
  flex: 0 0 auto;
  color: var(--color-text-primary);
  font-weight: 800;
  white-space: nowrap;
}
:global(.distribution-page .formula-note span) {
  min-width: 0;
}
.dialog-form {
  --dialog-control-height: 40px;
  display: grid;
  gap: 4px;
}
.form-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
}
.form-grid .el-form-item {
  min-width: 0;
}
:global(.distribution-page .dialog-form .el-input:not(.el-textarea) .el-input__wrapper),
:global(.distribution-page .dialog-form .ds-trigger),
:global(.distribution-page .dialog-form .readonly-field.control-height) {
  height: var(--dialog-control-height);
  min-height: var(--dialog-control-height);
}
:global(.distribution-page .dialog-form .el-input:not(.el-textarea) .el-input__wrapper) {
  align-items: center;
}
:global(.distribution-page .dialog-form .el-input:not(.el-textarea) .el-input__inner) {
  height: calc(var(--dialog-control-height) - 2px);
  line-height: calc(var(--dialog-control-height) - 2px);
}
:global(.distribution-page .dialog-form .el-input__count) {
  line-height: 1;
}
.form-section-title {
  margin: 8px 0 2px;
  color: var(--color-text-primary);
  font-size: 13px;
  font-weight: 800;
}
.form-hint {
  margin-top: 6px;
  color: var(--color-text-muted);
  font-size: 12px;
}
.payout-method-grid {
  row-gap: 4px;
}
.payout-method-hint {
  grid-column: 1 / -1;
  margin: -4px 0 4px;
}
.optional-section-card {
  margin: 10px 0 14px;
  border: 1px solid var(--color-border-light);
  border-radius: 8px;
  background: #fff;
}
.optional-section-toggle {
  width: 100%;
  min-height: 52px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 12px;
  border: 0;
  background: transparent;
  color: var(--color-text-primary);
  text-align: left;
  cursor: pointer;
}
.optional-section-toggle span {
  min-width: 0;
}
.optional-section-toggle strong,
.optional-section-toggle small {
  display: block;
}
.optional-section-toggle small {
  margin-top: 3px;
  color: var(--color-text-muted);
  font-size: 12px;
  font-weight: 500;
}
.optional-section-toggle b {
  flex: 0 0 auto;
  color: var(--color-primary);
  font-size: 13px;
}
.optional-section-body {
  padding: 2px 12px 12px;
}
.contact-section-hint {
  margin: 0 0 8px;
}
.readonly-field {
  width: 100%;
  min-height: 34px;
  padding: 8px 10px;
  border: 1px solid var(--color-border);
  border-radius: 7px;
  background: var(--color-bg-tertiary);
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}
.readonly-field.control-height {
  height: var(--dialog-control-height);
  min-height: var(--dialog-control-height);
  padding-top: 0;
  padding-bottom: 0;
}
.readonly-field span:first-child {
  font-weight: 700;
}
.poster-preview {
  display: grid;
  justify-items: center;
  gap: 10px;
  text-align: center;
}
.poster-frame {
  width: 300px;
  aspect-ratio: 9 / 16;
  border: 1px solid var(--color-border);
  border-radius: 10px;
  background: #fff;
  overflow: hidden;
  box-shadow: 0 12px 34px rgba(15, 23, 42, 0.12);
}
.poster-frame canvas {
  width: 100%;
  height: 100%;
  display: block;
}
.poster-code-text {
  font-weight: 800;
}
.poster-link {
  max-width: 360px;
  color: var(--color-text-muted);
  font-size: 12px;
  line-height: 1.5;
  overflow-wrap: anywhere;
}
.settlement-meta {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 10px;
  margin-bottom: 14px;
}
.settlement-meta div {
  padding: 12px;
  border: 1px solid var(--color-border);
  border-radius: 8px;
  background: var(--color-bg-tertiary);
}
.settlement-meta span {
  display: block;
  color: var(--color-text-muted);
  font-size: 12px;
}
.settlement-meta strong {
  display: block;
  margin-top: 4px;
}
.settlement-flow-hint {
  margin: -4px 0 14px;
  padding: 10px 12px;
  border: 1px solid var(--color-border-light);
  border-radius: 8px;
  background: var(--color-bg-tertiary);
  color: var(--color-text-muted);
  font-size: 13px;
  line-height: 1.5;
}
.settlement-flow-hint.confirmed {
  border-color: rgba(124, 58, 237, 0.22);
  background: var(--color-primary-bg);
  color: var(--color-primary-dark);
}
.settlement-flow-hint.deferred {
  border-color: rgba(245, 158, 11, 0.3);
  background: #fffbeb;
  color: #92400e;
}
.settlement-meta.compact {
  min-width: 0;
  grid-template-columns: repeat(4, minmax(0, 1fr));
}
.payment-dialog {
  display: grid;
  gap: 14px;
}
.attachment-panel {
  margin-bottom: 14px;
  padding: 12px;
  border: 1px solid var(--color-border-light);
  border-radius: 8px;
  background: #fff;
}
.payment-dialog .attachment-panel {
  margin-bottom: 0;
}
.attachment-panel-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 10px;
}
.attachment-panel-header strong {
  color: var(--color-text-primary);
  font-size: 13px;
}
.attachment-actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 8px;
}
.upload-chip {
  position: relative;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 34px;
  padding: 0 12px;
  border: 1px solid var(--color-border);
  border-radius: 7px;
  background: var(--color-bg-tertiary);
  color: var(--color-text-primary);
  font-size: 13px;
  font-weight: 700;
  cursor: pointer;
  transition: border-color 0.18s ease, color 0.18s ease, background 0.18s ease;
}
.upload-chip:hover {
  border-color: var(--color-primary);
  color: var(--color-primary);
  background: var(--color-primary-bg);
}
.upload-chip.missing {
  border-color: rgba(239, 68, 68, 0.35);
  color: #b91c1c;
  background: #fef2f2;
}
.upload-chip input {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  opacity: 0;
  cursor: pointer;
}
.attachment-list {
  display: grid;
  gap: 8px;
}
.attachment-item {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto;
  align-items: center;
  gap: 10px;
  min-height: 38px;
  padding: 8px 10px;
  border: 1px solid var(--color-border-light);
  border-radius: 7px;
  background: var(--color-bg-tertiary);
}
.attachment-item > span {
  color: var(--color-text-muted);
  font-size: 12px;
  font-weight: 800;
  white-space: nowrap;
}
.attachment-name {
  min-width: 0;
  border: 0;
  background: transparent;
  color: var(--color-primary);
  font: inherit;
  font-size: 13px;
  font-weight: 700;
  text-align: left;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  cursor: pointer;
}
.attachment-empty {
  padding: 8px 0 2px;
  color: var(--color-text-muted);
  font-size: 13px;
}
.dialog-table {
  border: 1px solid var(--color-border-light);
  border-radius: 8px;
}
.compact {
  min-width: 760px;
}
.compact th,
.compact td {
  padding: 10px 12px;
}
.page-nav {
  padding: 12px 16px;
  border-top: 1px solid var(--color-border-light);
  display: flex;
  justify-content: flex-end;
  align-items: center;
}
@media (max-width: 1180px) {
  .overview-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .filters {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .filters.owner-user-filters {
    grid-template-columns: minmax(0, 1fr) auto;
  }
  .filter-actions {
    justify-content: flex-start;
  }
  :global(.distribution-page .report-filter-row.sales-only),
  :global(.distribution-page .report-filter-row.with-event) {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  :global(.distribution-page .channel-overview-head) {
    align-items: stretch;
    flex-direction: column;
  }
  :global(.distribution-page .channel-overview-stats) {
    justify-content: flex-start;
  }
  :global(.distribution-page .report-filter-actions) {
    justify-self: stretch;
    grid-column: 1 / -1;
    width: fit-content;
  }
}
@media (max-width: 820px) {
  .distribution-header {
    align-items: stretch;
    width: 100%;
  }
  .overview-grid,
  .form-grid,
  .settlement-meta,
  .filters {
    grid-template-columns: 1fr;
  }
  .settlement-meta.compact,
  .attachment-item {
    grid-template-columns: 1fr;
  }
  .attachment-panel-header {
    align-items: stretch;
    flex-direction: column;
  }
  .attachment-actions {
    justify-content: flex-start;
  }
  .filter-item.date-range {
    min-width: 0;
  }
  .filter-actions {
    justify-content: flex-start;
  }
  .owner-source-code,
  .filters.owner-user-filters {
    grid-template-columns: 1fr;
  }
  :global(.distribution-page .report-filter-row.sales-only),
  :global(.distribution-page .report-filter-row.with-event) {
    grid-template-columns: 1fr;
  }
  :global(.distribution-page .partner-formula-notes) {
    grid-template-columns: 1fr;
  }
  :global(.distribution-page .report-filter-actions) {
    grid-column: auto;
    width: 100%;
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}
</style>
