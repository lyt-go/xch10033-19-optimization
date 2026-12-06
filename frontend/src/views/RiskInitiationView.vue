<template>
  <section class="page initiation-page" data-module="risk_initiation" data-testid="risk-initiation-page">
    <header class="page-head">
      <div>
        <h2>风险立项办理台</h2>
        <p class="page-desc">
          按地块与污染物稳定定位复核事项（铅、砷分开，东区、西区版本分开），取得经核准的立项凭据，
          在修复方案中凭原凭据提交立项；审批窗口可先办理东区独立生效，也可沿用原编号合办东西两区，
          并可从任意原选择跨页追踪办理位置。
        </p>
      </div>
      <div class="page-actions">
        <RouterLink class="btn" to="/risk_grade" data-testid="link-risk-grade">返回风险分级</RouterLink>
        <RouterLink class="btn" to="/remedy_plan" data-testid="link-remedy-plan">前往修复方案</RouterLink>
        <button class="btn primary" type="button" data-testid="refresh-all" @click="refreshAll">刷新全部状态</button>
      </div>
    </header>

    <ol class="flow-strip" data-testid="flow-strip">
      <li><span>1</span>按地块+污染物选中铅事项</li>
      <li><span>2</span>取得核准立项凭据</li>
      <li><span>3</span>凭原凭据只提交东区立项</li>
      <li><span>4</span>评级员提交西区更正复核</li>
      <li><span>5</span>审批窗口办东区或原编号合办</li>
      <li><span>6</span>跨页追踪并核查砷与其他地块</li>
    </ol>

    <p v-if="pageMessage" class="page-banner" :class="pageMessage.kind" role="status" data-testid="page-message">
      {{ pageMessage.text }}
    </p>

    <!-- 一、稳定筛选定位 -->
    <section class="card-panel" data-testid="matter-filter-panel">
      <h3>一、按地块和污染物找到可立项的污染事项</h3>
      <form class="filter-bar" @submit.prevent="applyFilters">
        <label class="filter-item">
          <span>地块编号</span>
          <input v-model="filters.plot" data-testid="filter-plot" placeholder="如 PLOT-001" />
        </label>
        <label class="filter-item">
          <span>污染物种类</span>
          <input v-model="filters.pollutant" data-testid="filter-pollutant" placeholder="如 铅（与砷分开）" />
        </label>
        <label class="filter-item">
          <span>适用区域</span>
          <select v-model="filters.zone" data-testid="filter-zone">
            <option value="">全部区域</option>
            <option value="东区">东区</option>
            <option value="西区">西区</option>
            <option value="全地块">全地块</option>
            <option value="未分区">未分区</option>
          </select>
        </label>
        <button class="btn primary" type="submit" data-testid="risk-filter-query">查询定位</button>
        <button class="btn ghost" type="button" data-testid="risk-filter-reset" @click="resetFilters">重置条件</button>
      </form>

      <div v-if="selectedRisk" class="selected-card" data-testid="selected-matter">
        <div class="selected-head">
          <strong>当前选定原事项（翻页或换条件后仍保留）</strong>
          <span class="badge" :class="statusBadgeClass(selectedRisk.status)">{{ selectedRisk.status }}</span>
        </div>
        <dl class="selected-grid">
          <div><dt>事项编号</dt><dd data-testid="selected-matter-no">{{ selectedRisk.事项编号 || '—' }}</dd></div>
          <div><dt>评级记录</dt><dd>#{{ selectedRisk.id }}</dd></div>
          <div><dt>地块</dt><dd>{{ selectedRisk.关联地块 }}</dd></div>
          <div><dt>污染物</dt><dd data-testid="selected-pollutant">{{ selectedRisk.污染物种类 }}</dd></div>
          <div><dt>适用区域</dt><dd data-testid="selected-zone">{{ selectedRisk.适用区域 || '—' }}</dd></div>
          <div><dt>评级版本</dt><dd data-testid="selected-version">{{ selectedRisk.评级版本 || '—' }}</dd></div>
          <div><dt>风险等级</dt><dd>{{ selectedRisk.风险等级 }}</dd></div>
          <div>
            <dt>立项凭据</dt>
            <dd>
              <span v-if="selectedRisk.credential" class="credential-code" data-testid="selected-credential-code">
                {{ selectedRisk.credential.凭据编号 }}
              </span>
              <span v-else class="muted">尚未签发</span>
            </dd>
          </div>
          <div>
            <dt>办理状态</dt>
            <dd>
              <span v-if="selectedRisk.case" class="badge blue" data-testid="selected-case-status">
                {{ selectedRisk.case.当前状态 }}（{{ selectedRisk.case.办理单号 }}）
              </span>
              <span v-else class="muted">未提交立项</span>
            </dd>
          </div>
        </dl>
      </div>

      <div class="table-scroll">
        <table class="data-table">
          <thead>
            <tr>
              <th>事项编号</th>
              <th>地块</th>
              <th>污染物</th>
              <th>适用区域</th>
              <th>评级版本</th>
              <th>风险等级</th>
              <th>记录状态</th>
              <th>评级人/日期</th>
              <th>凭据 / 办理</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="row in pagedItems"
              :key="row.id"
              :data-testid="`risk-row-${row.id}`"
              :class="{ 'row-selected': selectedRiskId === row.id }"
            >
              <td>{{ row.事项编号 || '—' }}</td>
              <td>{{ row.关联地块 }}</td>
              <td>{{ row.污染物种类 }}</td>
              <td><span class="zone-tag" :class="zoneClass(row.适用区域)">{{ row.适用区域 || '—' }}</span></td>
              <td>{{ row.评级版本 || '—' }}</td>
              <td>{{ row.风险等级 || '—' }}</td>
              <td><span class="badge" :class="statusBadgeClass(row.status)">{{ row.status }}</span></td>
              <td>{{ row.评级人 || '—' }}<br /><span class="muted">{{ row.评级日期 || '' }}</span></td>
              <td class="cell-small">
                <template v-if="row.credential">
                  <div class="credential-code">{{ row.credential.凭据编号 }}</div>
                  <div class="muted">{{ row.credential.凭据状态 }}{{ row.credential.核销办理单号 ? ` → ${row.credential.核销办理单号}` : '' }}</div>
                </template>
                <span v-else class="muted">无凭据</span>
                <div v-if="row.case" class="badge blue">{{ row.case.当前状态 }}</div>
              </td>
              <td class="row-actions">
                <button class="link" type="button" :data-testid="`select-risk-${row.id}`" @click="selectRisk(row)">选择该事项</button>
                <button
                  class="link"
                  type="button"
                  :data-testid="`issue-credential-${row.id}`"
                  :disabled="busy === `issue-${row.id}`"
                  @click="issueFor(row)"
                >
                  {{ row.credential ? '查看/重取凭据' : '取得立项凭据' }}
                </button>
              </td>
            </tr>
            <tr v-if="!pagedItems.length">
              <td colspan="10" class="empty-state">没有符合条件的风险复核事项，可调整地块、污染物或区域条件。</td>
            </tr>
          </tbody>
        </table>
      </div>
      <div class="pager" data-testid="matter-pager">
        <button class="btn ghost" type="button" data-testid="page-prev" :disabled="page <= 1" @click="page -= 1">上一页</button>
        <span data-testid="page-info">第 {{ page }} / {{ totalPages }} 页 · 共 {{ items.length }} 条</span>
        <button class="btn ghost" type="button" data-testid="page-next" :disabled="page >= totalPages" @click="page += 1">下一页</button>
      </div>
    </section>

    <!-- 二、凭据受理与一次立项提交 -->
    <section class="card-panel" data-testid="submit-panel">
      <h3>二、修复方案受理风险立项凭据（回到原复核事项提交一次立项）</h3>
      <p class="hint">
        正常提交不带任何合办选项：系统按凭据核准的原区域（PLOT-001 铅事项为<strong>东区 V1</strong>）生成并受理唯一一份东区方案；
        两个标签页用同一原凭据同时提交会幂等落到同一张办理单，凭据只核销一份当前方案。
      </p>
      <form class="submit-grid" @submit.prevent="submitCaseOnce">
        <label class="create-field">
          <span>风险立项凭据编号（原编号）</span>
          <input v-model="credentialCode" data-testid="credential-code-input" placeholder="如 LX-PLOT-001-铅-东区-006" />
        </label>
        <label class="create-field narrow">
          <span>提交人</span>
          <input v-model="actor" data-testid="actor-input" placeholder="项目负责人" />
        </label>
        <label class="create-field">
          <span>修复目标（可留空，按原评级版本生成）</span>
          <input v-model="planTarget" data-testid="plan-target-input" placeholder="如 东区土壤铅≤…mg/kg" />
        </label>
        <label class="create-field">
          <span>修复技术（可留空）</span>
          <input v-model="planTech" data-testid="plan-tech-input" placeholder="如 分区原位稳定化+表层换土" />
        </label>
        <div class="submit-actions">
          <button class="btn primary" type="submit" data-testid="submit-case" :disabled="busy === 'submit'">
            {{ busy === 'submit' ? '提交中…' : '正常提交立项（仅申请原东区）' }}
          </button>
          <button class="btn" type="button" data-testid="prefill-credential" @click="prefillSelectedCredential">
            填入所选事项凭据
          </button>
        </div>
      </form>
      <div v-if="submitResult" class="result-box" :class="submitResult.ok ? 'ok' : 'fail'" role="status" data-testid="submit-result">
        {{ submitResult.text }}
        <span v-if="submitResult.caseNo" class="result-meta">办理单号：{{ submitResult.caseNo }}</span>
      </div>
    </section>

    <!-- 三、评级员西区复核 -->
    <section class="card-panel" data-testid="recheck-panel">
      <h3>三、评级员提交提高西区风险的复核结果</h3>
      <p class="hint">
        复核沿用同一事项编号，但适用区域为西区、版本递增为 V2；提交后同一地块同一铅事项出现两份适用范围不同的复核，
        且不会改动东区 V1 原核准记录。
      </p>
      <form class="submit-grid" @submit.prevent="submitRecheckNow">
        <label class="create-field">
          <span>原复核事项编号</span>
          <input v-model="recheck.matterNo" data-testid="recheck-matter" placeholder="RISK-PLOT-001-PB" />
        </label>
        <label class="create-field narrow">
          <span>适用区域</span>
          <select v-model="recheck.zone" data-testid="recheck-zone">
            <option value="西区">西区</option>
            <option value="东区">东区</option>
            <option value="全地块">全地块</option>
          </select>
        </label>
        <label class="create-field narrow">
          <span>污染物种类</span>
          <input v-model="recheck.pollutant" data-testid="recheck-pollutant" />
        </label>
        <label class="create-field narrow">
          <span>风险等级</span>
          <select v-model="recheck.level" data-testid="recheck-level">
            <option>高风险</option>
            <option>中风险</option>
            <option>低风险</option>
          </select>
        </label>
        <label class="create-field narrow">
          <span>污染程度</span>
          <input v-model="recheck.degree" data-testid="recheck-degree" />
        </label>
        <label class="create-field narrow">
          <span>评级人</span>
          <input v-model="recheck.rater" data-testid="recheck-rater" />
        </label>
        <label class="create-field wide">
          <span>复核结论</span>
          <textarea v-model="recheck.conclusion" rows="2" data-testid="recheck-conclusion"></textarea>
        </label>
        <div class="submit-actions">
          <button class="btn primary" type="submit" data-testid="submit-recheck" :disabled="busy === 'recheck'">
            {{ busy === 'recheck' ? '提交中…' : '提交西区复核结果' }}
          </button>
        </div>
      </form>
      <div v-if="recheckResult" class="result-box" :class="recheckResult.ok ? 'ok' : 'fail'" role="status" data-testid="recheck-result">
        {{ recheckResult.text }}
      </div>
    </section>

    <!-- 四、审批窗口 -->
    <section class="card-panel" data-testid="window-panel">
      <div class="panel-head-row">
        <h3>四、审批窗口：实际可办理东区，还是要用原编号合办两区</h3>
        <button class="btn" type="button" data-testid="refresh-window" @click="refreshWindow">刷新审批窗口</button>
      </div>
      <p class="hint" v-if="windowData">
        窗口共 {{ windowData.summary.cases }} 张办理单：东区可直接办理 {{ windowData.summary.east_ready }} 张，
        已有西区更正 {{ windowData.summary.west_corrected }} 张，可发起合办 {{ windowData.summary.combine_ready }} 张，
        东区已生效 {{ windowData.summary.east_effective }} 张，两区已生效 {{ windowData.summary.combined_effective }} 张。
      </p>
      <div v-if="!windowItems.length" class="empty-state">暂无受理中的立项办理单；请先在第二步凭凭据提交立项。</div>
      <article
        v-for="w in windowItems"
        :key="w.case_no"
        class="window-card"
        :data-testid="`window-card-${w.case_no}`"
        :data-status="w.case_status"
      >
        <header class="window-head">
          <div>
            <strong>{{ w.plot }} · {{ w.pollutant }} · 办理单 {{ w.case_no }}</strong>
            <span class="credential-code" data-testid="window-credential">{{ w.credential_code }}</span>
          </div>
          <span class="badge" :class="caseStatusClass(w.case_status)" data-testid="window-status">{{ w.case_status }}</span>
        </header>
        <p class="window-verdict" data-testid="window-verdict">{{ w.verdict }}</p>
        <div class="version-chips">
          <div class="version-chip east" data-testid="east-basis-chip">
            <span class="chip-zone">东区（原凭据）</span>
            <span v-if="w.east_basis">{{ w.east_basis.评级版本 }} · 评级记录 #{{ w.east_basis.risk_grade_id }} · {{ w.east_basis.记录状态 }}</span>
            <span v-else class="muted">无依据</span>
          </div>
          <div class="version-chip west" :class="{ missing: !w.west_review }" data-testid="west-basis-chip">
            <span class="chip-zone">西区（复核更正）</span>
            <span v-if="w.west_review">{{ w.west_review.评级版本 }} · 评级记录 #{{ w.west_review.id }} · {{ w.west_review.status }} · {{ w.west_review.风险等级 }}</span>
            <span v-else class="muted">暂无西区更正复核</span>
          </div>
        </div>
        <div class="window-actions">
          <button
            class="btn primary"
            type="button"
            :data-testid="`approve-east-${w.case_no}`"
            :disabled="!w.can_approve_east || busy === `east-${w.case_no}`"
            @click="doApproveEast(w)"
          >
            办理东区独立审批（原 V1 生效）
          </button>
          <button
            class="btn"
            type="button"
            :data-testid="`combine-west-${w.case_no}`"
            :disabled="!w.can_combine || busy === `combine-${w.case_no}`"
            @click="doCombine(w)"
          >
            沿用原编号合办东西两区
          </button>
          <button
            class="btn primary"
            type="button"
            :data-testid="`approve-combined-${w.case_no}`"
            :disabled="!w.can_approve_combined || busy === `combined-${w.case_no}`"
            @click="doApproveCombined(w)"
          >
            核准合办后续审批（两区生效）
          </button>
        </div>
        <p v-if="windowActionMessage[w.case_no]" class="result-box inline" :class="windowActionOk[w.case_no] ? 'ok' : 'fail'">
          {{ windowActionMessage[w.case_no] }}
        </p>
      </article>
    </section>

    <!-- 五、跨页追踪 -->
    <section class="card-panel" data-testid="track-panel">
      <h3>五、从原选择查询这次办理处于何处（另一处页面同样可查）</h3>
      <form class="filter-bar" @submit.prevent="runTrack()">
        <label class="filter-item grow">
          <span>原选择标识：凭据编号 / 办理单号 / 评级记录 id / 事项编号 / 方案号</span>
          <input v-model="trackRefInput" data-testid="track-ref-input" placeholder="如 LX-PLOT-001-铅-东区-006 或 LXBA-PLOT-001-001" />
        </label>
        <button class="btn primary" type="submit" data-testid="track-query">查询办理位置</button>
      </form>
      <div v-if="trackError" class="result-box fail" data-testid="track-error">{{ trackError }}</div>
      <div v-if="track" class="track-result" data-testid="track-result">
        <div class="track-summary">
          <span class="badge" :class="caseStatusClass(track.case?.当前状态 || track.credential?.凭据状态 || '未知')">
            {{ track.case?.当前状态 || track.credential?.凭据状态 || (track.found ? '已找到原记录' : '未找到') }}
          </span>
          <span v-if="track.case" class="muted">办理单 {{ track.case.办理单号 }} · 原凭据 {{ track.case.凭据编号 }} · 方案 {{ track.case.方案编号 }}</span>
          <span v-else-if="track.credential" class="muted">凭据 {{ track.credential.凭据编号 }}（{{ track.credential.凭据状态 }}）</span>
        </div>

        <div v-if="track.case" class="timeline-wrap" data-testid="case-timeline">
          <h4>办理时间线</h4>
          <ol class="event-list">
            <li v-for="(event, idx) in track.case.事件" :key="idx" :data-testid="`event-${idx}`">
              <time>{{ event.时间 }}</time>
              <strong>{{ event.动作 }}</strong>
              <span>{{ event.操作人 }}</span>
              <p>{{ event.内容 }}</p>
            </li>
          </ol>
          <h4>审批轮次（分区版本留痕）</h4>
          <table class="data-table compact">
            <thead>
              <tr><th>轮次</th><th>类型</th><th>凭据/版本</th><th>状态</th><th>时间</th><th>意见</th></tr>
            </thead>
            <tbody>
              <tr v-for="round in track.case.审批轮次" :key="round.轮次" :data-testid="`round-${round.轮次}`">
                <td>{{ round.轮次 }}</td>
                <td>{{ round.类型 }}</td>
                <td class="cell-small">
                  <div>{{ round.凭据编号 || '—' }}</div>
                  <div v-if="round.区域版本">
                    <span v-for="(ver, zone) in round.区域版本" :key="zone" class="version-line">{{ zone }}：{{ ver }}</span>
                  </div>
                  <div v-else>{{ round.评级版本 || round.区域 || '' }}</div>
                </td>
                <td><span class="badge" :class="roundStatusClass(round.状态)">{{ round.状态 }}</span></td>
                <td>{{ round.审批时间 || round.时间 }}</td>
                <td>{{ round.审批意见 || round.说明 || '—' }}</td>
              </tr>
            </tbody>
          </table>
        </div>

        <div v-if="track.plan" class="track-plan" data-testid="track-plan">
          <h4>关联修复方案（原评级依据保留）</h4>
          <dl class="selected-grid">
            <div><dt>方案编号</dt><dd>REMEDY-{{ String(track.plan.id).padStart(3, '0') }}</dd></div>
            <div><dt>状态</dt><dd>{{ track.plan.status }}</dd></div>
            <div><dt>地块</dt><dd>{{ track.plan.关联地块 }}</dd></div>
            <div><dt>原申请区域</dt><dd>{{ track.plan.适用区域 || '—' }}</dd></div>
            <div><dt>生效范围</dt><dd>{{ track.plan.生效范围 || '审批中' }}</dd></div>
            <div><dt>合办追加区域</dt><dd>{{ joinZones(track.plan?.合办区域) }}</dd></div>
          </dl>
        </div>

        <div v-if="track.related_risks.length" class="related-risks" data-testid="related-risks">
          <h4>同一事项的全部复核版本（铅与砷不在此列）</h4>
          <table class="data-table compact">
            <thead><tr><th>记录#</th><th>区域</th><th>版本</th><th>等级</th><th>状态</th><th>评级日期</th></tr></thead>
            <tbody>
              <tr v-for="r in track.related_risks" :key="r.id">
                <td>{{ r.id }}</td><td>{{ r.适用区域 }}</td><td>{{ r.评级版本 }}</td>
                <td>{{ r.风险等级 }}</td><td>{{ r.status }}</td><td>{{ r.评级日期 }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </section>

    <!-- 六、基线核查 -->
    <section class="card-panel" data-testid="baseline-panel">
      <h3>六、原已生效事项核查：其他地块方案与 PLOT-001 砷事项不受本次铅流程影响</h3>
      <div class="baseline-grid">
        <div class="baseline-block" data-testid="baseline-arsenic">
          <h4>PLOT-001 砷事项（原 REMEDY-001 依据）</h4>
          <table class="data-table compact">
            <thead><tr><th>记录#</th><th>污染物</th><th>区域/版本</th><th>等级/状态</th></tr></thead>
            <tbody>
              <tr v-for="r in arsenicRisks" :key="r.id" :data-testid="`baseline-arsenic-row-${r.id}`">
                <td>{{ r.id }}</td><td>{{ r.污染物种类 }}</td>
                <td>{{ r.适用区域 }} / {{ r.评级版本 }}</td><td>{{ r.风险等级 }} / {{ r.status }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <div class="baseline-block" data-testid="baseline-plans">
          <h4>既有修复方案（含其他已生效地块）</h4>
          <table class="data-table compact">
            <thead><tr><th>方案</th><th>地块</th><th>状态</th><th>区域/凭据</th></tr></thead>
            <tbody>
              <tr v-for="p in baselinePlans" :key="String(p.id)" :data-testid="`baseline-plan-${p.id}`">
                <td>REMEDY-{{ String(p.id).padStart(3, '0') }}</td>
                <td>{{ p.关联地块 }}</td><td>{{ p.status }}</td>
                <td class="cell-small">{{ p.适用区域 || '全地块' }}<span v-if="p.凭据编号" class="credential-code">{{ p.凭据编号 }}</span></td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
      <button class="btn" type="button" data-testid="reload-baseline" @click="loadBaseline">重新核查基线</button>
    </section>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRoute } from 'vue-router'

import { listEntries } from '@/api/backend-service'
import {
  approvalWindow,
  approveCombined,
  approveEast,
  combineWest,
  issueCredential,
  listRiskItems,
  submitCase,
  submitRecheck,
  trackRef,
  type ApprovalWindow as WindowData,
  type RiskItem,
  type TrackBundle,
  type WindowItem,
} from '@/api/initiation'
import type { EntryRow } from '@/data/types'

const route = useRoute()

type Banner = { kind: 'ok' | 'fail' | 'info'; text: string }
type ResultBox = { ok: boolean; text: string; caseNo?: string } | null

const pageMessage = ref<Banner | null>(null)
const busy = ref('')

// 一、筛选与事项
const filters = ref({ plot: 'PLOT-001', pollutant: '铅', zone: '' })
const items = ref<RiskItem[]>([])
const page = ref(1)
const pageSize = 5
const selectedRiskId = ref<number | null>(null)

const totalPages = computed(() => Math.max(1, Math.ceil(items.value.length / pageSize)))
const pagedItems = computed(() => {
  const start = (page.value - 1) * pageSize
  return items.value.slice(start, start + pageSize)
})
const selectedRisk = computed<RiskItem | null>(
  () => items.value.find((row) => row.id === selectedRiskId.value) ?? null,
)

// 二、提交
const credentialCode = ref('LX-PLOT-001-铅-东区-006')
const actor = ref('项目负责人')
const planTarget = ref('')
const planTech = ref('')
const submitResult = ref<ResultBox>(null)

// 三、西区复核
const recheck = ref({
  matterNo: 'RISK-PLOT-001-PB',
  zone: '西区',
  pollutant: '铅',
  level: '高风险',
  degree: '重度污染',
  rater: '赵博文',
  conclusion: '西区原电镀车间边界土壤铅含量复核升高，风险等级上调为高风险，需纳入修复范围。',
})
const recheckResult = ref<ResultBox>(null)

// 四、审批窗口
const windowData = ref<WindowData | null>(null)
const windowItems = computed<WindowItem[]>(() => windowData.value?.items ?? [])
const windowActionMessage = ref<Record<string, string>>({})
const windowActionOk = ref<Record<string, boolean>>({})

// 五、追踪
const trackRefInput = ref('')
const track = ref<TrackBundle | null>(null)
const trackError = ref('')

// 六、基线
const arsenicRisks = ref<EntryRow[]>([])
const baselinePlans = ref<EntryRow[]>([])

let pollTimer: ReturnType<typeof setInterval> | null = null

function showMessage(kind: Banner['kind'], text: string) {
  pageMessage.value = { kind, text }
}

async function loadItems(selectId?: number) {
  const payload = await listRiskItems({
    plot: filters.value.plot,
    pollutant: filters.value.pollutant,
    zone: filters.value.zone,
  })
  items.value = payload.items
  if (selectId !== undefined) {
    selectedRiskId.value = selectId
  } else if (selectedRiskId.value !== null && !items.value.some((r) => r.id === selectedRiskId.value)) {
    // 换条件后原选定事项不在当前页结果中时，保留选择卡片所需数据：从全量结果补取
    const all = await listRiskItems()
    const pinned = all.items.find((r) => r.id === selectedRiskId.value)
    if (pinned && !items.value.some((r) => r.id === pinned.id)) {
      items.value = [...items.value, pinned]
    }
  }
  if (selectedRiskId.value === null && items.value.length) {
    const lead = items.value.find((r) => r.污染物种类 === '铅' && r.适用区域 === '东区')
    if (lead) selectRisk(lead, false)
  }
}

function applyFilters() {
  page.value = 1
  void loadItems()
}

function resetFilters() {
  filters.value = { plot: '', pollutant: '', zone: '' }
  page.value = 1
  void loadItems()
  showMessage('info', '筛选条件已重置；上方“当前选定原事项”仍保留原选择，可继续按原事项办理。')
}

function selectRisk(row: RiskItem, syncForm = true) {
  selectedRiskId.value = row.id
  if (syncForm) {
    if (row.credential?.凭据编号) credentialCode.value = row.credential.凭据编号
    if (row.事项编号) recheck.value.matterNo = row.事项编号
    if (row.污染物种类) recheck.value.pollutant = row.污染物种类
    if (row.适用区域 && row.适用区域 !== '东区') recheck.value.zone = row.适用区域
  }
  showMessage('info', `已锁定原事项：${row.关联地块} / ${row.污染物种类} / ${row.适用区域 || '未分区'} / ${row.评级版本 || row.id}`)
}

function prefillSelectedCredential() {
  if (selectedRisk.value?.credential?.凭据编号) {
    credentialCode.value = selectedRisk.value.credential.凭据编号
    showMessage('ok', `已填入所选事项的核准凭据：${credentialCode.value}`)
  } else {
    showMessage('fail', '所选事项还没有立项凭据，请先点击“取得立项凭据”。')
  }
}

async function issueFor(row: RiskItem) {
  busy.value = `issue-${row.id}`
  try {
    const result = await issueCredential(row.id, actor.value || '项目负责人')
    showMessage('ok', result.message)
    await loadItems(row.id)
    selectRisk(Object.assign(row, { credential: result.credential }), false)
    credentialCode.value = result.credential.凭据编号
    await refreshWindow()
  } catch (error) {
    showMessage('fail', error instanceof Error ? error.message : '凭据签发失败')
  } finally {
    busy.value = ''
  }
}

async function submitCaseOnce() {
  if (!credentialCode.value.trim()) {
    submitResult.value = { ok: false, text: '请填写风险立项凭据编号' }
    return
  }
  busy.value = 'submit'
  submitResult.value = null
  try {
    const result = await submitCase({
      credential_code: credentialCode.value.trim(),
      actor: actor.value || '项目负责人',
      plan: {
        ...(planTarget.value.trim() ? { 修复目标: planTarget.value.trim() } : {}),
        ...(planTech.value.trim() ? { 修复技术: planTech.value.trim() } : {}),
        ...(actor.value.trim() ? { 编制人: actor.value.trim() } : {}),
      },
    })
    submitResult.value = { ok: result.ok, text: result.message, caseNo: result.case?.办理单号 }
    showMessage(result.ok ? 'ok' : 'fail', result.message)
    if (result.case?.办理单号) trackRefInput.value = result.case.办理单号
    await Promise.all([loadItems(), refreshWindow(), runTrack(result.case?.办理单号 || credentialCode.value, true)])
  } catch (error) {
    submitResult.value = { ok: false, text: error instanceof Error ? error.message : '立项提交失败' }
  } finally {
    busy.value = ''
  }
}

async function submitRecheckNow() {
  busy.value = 'recheck'
  recheckResult.value = null
  try {
    const result = await submitRecheck({
      事项编号: recheck.value.matterNo.trim(),
      适用区域: recheck.value.zone,
      污染物种类: recheck.value.pollutant.trim(),
      风险等级: recheck.value.level,
      污染程度: recheck.value.degree.trim(),
      评级人: recheck.value.rater.trim(),
      复核结论: recheck.value.conclusion.trim(),
      base_risk_grade_id: selectedRiskId.value ?? undefined,
      actor: recheck.value.rater.trim() || '评级员',
    })
    recheckResult.value = { ok: result.ok, text: result.message }
    showMessage('ok', result.message)
    await Promise.all([loadItems(result.review?.id), refreshWindow()])
    if (result.review?.id) {
      selectedRiskId.value = result.review.id
      page.value = 1
    }
    if (trackRefInput.value) await runTrack(trackRefInput.value, true)
  } catch (error) {
    recheckResult.value = { ok: false, text: error instanceof Error ? error.message : '复核提交失败' }
  } finally {
    busy.value = ''
  }
}

async function refreshWindow() {
  try {
    const result = await approvalWindow()
    windowData.value = result.window
  } catch (error) {
    showMessage('fail', error instanceof Error ? error.message : '审批窗口读取失败')
  }
}

async function runTrack(ref?: string, silent = false) {
  const target = (ref ?? trackRefInput.value).trim()
  if (!target) {
    trackError.value = '请输入凭据编号、办理单号、评级记录 id、事项编号或方案号'
    track.value = null
    return
  }
  trackRefInput.value = target
  trackError.value = ''
  try {
    const result = await trackRef(target)
    track.value = result.tracking
    if (!result.tracking.found && !silent) trackError.value = '未找到与该原选择关联的办理记录'
  } catch (error) {
    track.value = null
    trackError.value = error instanceof Error ? error.message : '追踪查询失败'
  }
}

async function withWindowAction(key: string, caseNo: string, fn: () => Promise<{ message: string; ok?: boolean }>) {
  busy.value = key
  windowActionMessage.value[caseNo] = ''
  try {
    const result = await fn()
    windowActionMessage.value[caseNo] = result.message
    windowActionOk.value[caseNo] = result.ok !== false
    showMessage(result.ok !== false ? 'ok' : 'fail', result.message)
    await Promise.all([refreshWindow(), loadItems(), runTrack(caseNo, true)])
  } catch (error) {
    const text = error instanceof Error ? error.message : '审批操作失败'
    windowActionMessage.value[caseNo] = text
    windowActionOk.value[caseNo] = false
    showMessage('fail', text)
  } finally {
    busy.value = ''
  }
}

function doApproveEast(w: WindowItem) {
  void withWindowAction(`east-${w.case_no}`, w.case_no, async () => {
    const r = await approveEast(w.case_no)
    return { message: r.message, ok: r.ok }
  })
}

function doCombine(w: WindowItem) {
  void withWindowAction(`combine-${w.case_no}`, w.case_no, async () => {
    const westId = w.west_review?.id
    const r = await combineWest(w.case_no, westId)
    return { message: r.message, ok: r.ok }
  })
}

function doApproveCombined(w: WindowItem) {
  void withWindowAction(`combined-${w.case_no}`, w.case_no, async () => {
    const r = await approveCombined(w.case_no)
    return { message: r.message, ok: r.ok }
  })
}

async function loadBaseline() {
  try {
    const [arsenic, plans] = await Promise.all([
      listEntries('risk_grade', { 污染物种类: '砷' }),
      listEntries('remedy_plan', {}),
    ])
    arsenicRisks.value = arsenic.items
    baselinePlans.value = plans.items
  } catch (error) {
    showMessage('fail', error instanceof Error ? error.message : '基线核查读取失败')
  }
}

async function refreshAll() {
  await Promise.all([loadItems(), refreshWindow(), loadBaseline()])
  if (trackRefInput.value.trim()) await runTrack(trackRefInput.value, true)
}

function statusBadgeClass(status: string): string {
  if (['已核准', '已审批', '已通过', '高风险', '两区已生效', '东区已生效', '已生效'].includes(status)) return 'green'
  if (['复核待确认', '审批中', '合办审批中', '已受理', '中风险', '待评审'].includes(status)) return 'blue'
  if (['待评级', '编制中', '待复核'].includes(status)) return 'gray'
  return 'gray'
}

function caseStatusClass(status?: string): string {
  if (!status) return 'gray'
  if (status.includes('已生效') || status === '已审批') return 'green'
  if (status.includes('审批中') || status === '已受理') return 'blue'
  return 'gray'
}

function roundStatusClass(status: string): string {
  if (status.includes('生效') || status === '已通过') return 'green'
  if (status === '待审批' || status === '已受理') return 'blue'
  return 'gray'
}

function zoneClass(zone?: string): string {
  if (zone === '东区') return 'zone-east'
  if (zone === '西区') return 'zone-west'
  return 'zone-all'
}

function joinZones(value: unknown): string {
  if (Array.isArray(value)) return value.length ? value.map((item) => String(item)).join('、') : '无'
  if (typeof value === 'string' && value.trim()) return value
  return '无'
}

function onFocus() {
  // 从另一个标签页切回时，按原选择重新拉取办理位置与审批窗口
  void refreshAll()
}

onMounted(async () => {
  const q = route.query
  if (typeof q.plot === 'string') filters.value.plot = q.plot
  if (typeof q.pollutant === 'string') filters.value.pollutant = q.pollutant
  if (typeof q.zone === 'string') filters.value.zone = q.zone

  await Promise.all([loadItems(), refreshWindow(), loadBaseline()])

  if (typeof q.riskId === 'string' && /^\d+$/.test(q.riskId)) {
    const id = Number(q.riskId)
    if (!items.value.some((r) => r.id === id)) {
      const all = await listRiskItems()
      const target = all.items.find((r) => r.id === id)
      if (target) {
        items.value = [...items.value, target]
        selectRisk(target)
      }
    } else {
      const target = items.value.find((r) => r.id === id)!
      selectRisk(target)
    }
  }
  if (typeof q.credential === 'string' && q.credential) {
    credentialCode.value = q.credential
    trackRefInput.value = q.credential
    await runTrack(q.credential, true)
  }
  if (typeof q.case === 'string' && q.case) {
    trackRefInput.value = q.case
    await runTrack(q.case, true)
  }
  if (typeof q.ref === 'string' && q.ref) {
    trackRefInput.value = q.ref
    await runTrack(q.ref, true)
  }
  if (typeof q.planId === 'string' && /^\d+$/.test(q.planId)) {
    const ref = `REMEDY-${String(Number(q.planId)).padStart(3, '0')}`
    trackRefInput.value = ref
    await runTrack(ref, true)
  }

  pollTimer = setInterval(() => {
    if (document.visibilityState !== 'visible') return
    void refreshWindow()
    // 另一标签页办理时，本页打开的原选择追踪结果同步刷新
    if (trackRefInput.value.trim() && track.value) {
      void runTrack(trackRefInput.value, true)
    }
  }, 5000)
  window.addEventListener('focus', onFocus)
})

onUnmounted(() => {
  if (pollTimer) clearInterval(pollTimer)
  window.removeEventListener('focus', onFocus)
})
</script>

<style scoped>
.initiation-page {
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.flow-strip {
  list-style: none;
  margin: 0;
  padding: 10px 14px;
  background: #fff;
  border: 1px solid var(--border);
  border-radius: 10px;
  display: flex;
  flex-wrap: wrap;
  gap: 8px 18px;
  font-size: 13px;
  color: #344e40;
}
.flow-strip li {
  display: flex;
  align-items: center;
  gap: 7px;
}
.flow-strip span {
  display: inline-grid;
  place-items: center;
  width: 22px;
  height: 22px;
  border-radius: 50%;
  background: #175849;
  color: #fff;
  font-size: 12px;
  font-weight: 700;
}
.page-banner {
  margin: 0;
  padding: 10px 14px;
  border-radius: 8px;
  font-size: 13px;
  border: 1px solid;
}
.page-banner.ok { background: #e9f7ef; border-color: #9ad3b4; color: #166534; }
.page-banner.fail { background: #fdecec; border-color: #f0b4b4; color: #b42318; }
.page-banner.info { background: #eef4ff; border-color: #b9ccf5; color: #1d4ed8; }
.card-panel {
  background: #fff;
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 16px 18px;
}
.card-panel h3 {
  margin: 0 0 10px;
  font-size: 16px;
  color: #192e27;
}
.panel-head-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}
.hint {
  margin: 0 0 12px;
  font-size: 13px;
  color: var(--muted);
  line-height: 1.7;
}
.selected-card {
  border: 2px solid #175849;
  border-radius: 10px;
  padding: 12px 14px;
  margin-bottom: 12px;
  background: #f3f8f4;
}
.selected-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 8px;
  font-size: 14px;
}
.selected-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: 8px 16px;
  margin: 0;
}
.selected-grid dt {
  font-size: 12px;
  color: var(--muted);
}
.selected-grid dd {
  margin: 2px 0 0;
  font-size: 13px;
  word-break: break-all;
}
.row-selected > td {
  background: #e6f2ea;
}
.cell-small { font-size: 12px; line-height: 1.5; }
.muted { color: var(--muted); font-size: 12px; }
.credential-code {
  display: inline-block;
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: 12px;
  background: #eef2f0;
  border: 1px solid var(--border);
  border-radius: 5px;
  padding: 2px 6px;
  color: #173c32;
  word-break: break-all;
}
.badge {
  display: inline-block;
  padding: 2px 9px;
  border-radius: 999px;
  font-size: 12px;
  white-space: nowrap;
  border: 1px solid transparent;
}
.badge.green { background: #e7f6ec; color: #166534; border-color: #a7d8bb; }
.badge.blue { background: #e8f0fe; color: #1d4ed8; border-color: #b9ccf5; }
.badge.gray { background: #f1f3f5; color: #475467; border-color: #d8dee6; }
.zone-tag {
  display: inline-block;
  padding: 2px 8px;
  border-radius: 5px;
  font-size: 12px;
  font-weight: 600;
}
.zone-east { background: #fef3e2; color: #9a5b06; border: 1px solid #f0d2a3; }
.zone-west { background: #fdecec; color: #b42318; border: 1px solid #f0b4b4; }
.zone-all { background: #eef2f0; color: #344e40; border: 1px solid var(--border); }
.pager {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 12px;
  margin-top: 10px;
  font-size: 13px;
  color: var(--muted);
}
.submit-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px 16px;
  align-items: end;
}
.create-field.narrow { max-width: 260px; }
.create-field.wide { grid-column: 1 / -1; }
.create-field textarea {
  width: 100%;
  border: 1px solid #9eafa4;
  border-radius: 6px;
  padding: 8px;
  font: inherit;
  resize: vertical;
}
.submit-actions {
  grid-column: 1 / -1;
  display: flex;
  gap: 10px;
  flex-wrap: wrap;
}
.result-box {
  margin-top: 12px;
  padding: 10px 14px;
  border-radius: 8px;
  font-size: 13px;
  line-height: 1.6;
  border: 1px solid;
}
.result-box.ok { background: #e9f7ef; border-color: #9ad3b4; color: #166534; }
.result-box.fail { background: #fdecec; border-color: #f0b4b4; color: #b42318; }
.result-box.inline { margin: 10px 0 0; }
.result-meta { display: block; font-weight: 700; }
.grow { flex: 1; min-width: 260px; }
.window-card {
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 14px;
  margin-bottom: 12px;
  background: #fcfdfc;
}
.window-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
  margin-bottom: 8px;
}
.window-head strong { display: block; font-size: 14px; margin-bottom: 4px; }
.window-verdict {
  margin: 0 0 10px;
  font-size: 13px;
  line-height: 1.7;
  background: #f3f8f4;
  border-left: 4px solid #175849;
  padding: 8px 12px;
  border-radius: 0 8px 8px 0;
}
.version-chips {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
  gap: 10px;
  margin-bottom: 12px;
}
.version-chip {
  border-radius: 8px;
  padding: 10px 12px;
  font-size: 12px;
  line-height: 1.6;
  border: 1px solid;
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.version-chip.east { background: #fef3e2; border-color: #f0d2a3; }
.version-chip.west { background: #fdecec; border-color: #f0b4b4; }
.version-chip.west.missing { background: #f6f7f6; border-color: var(--border); }
.chip-zone { font-weight: 700; font-size: 13px; }
.window-actions { display: flex; gap: 10px; flex-wrap: wrap; }
.track-result { margin-top: 12px; display: flex; flex-direction: column; gap: 12px; }
.track-summary { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.timeline-wrap h4,
.track-plan h4,
.related-risks h4,
.baseline-block h4 {
  margin: 0 0 8px;
  font-size: 14px;
  color: #192e27;
}
.event-list {
  list-style: none;
  margin: 0 0 12px;
  padding: 0;
  max-height: 260px;
  overflow-y: auto;
}
.event-list li {
  border-left: 3px solid #708c70;
  background: #f6f9f7;
  border-radius: 0 8px 8px 0;
  padding: 8px 12px;
  margin-bottom: 8px;
  font-size: 13px;
}
.event-list time { color: var(--muted); font-size: 12px; margin-right: 8px; font-family: ui-monospace, monospace; }
.event-list strong { margin-right: 8px; color: #175849; }
.event-list span { color: var(--muted); font-size: 12px; }
.event-list p { margin: 4px 0 0; line-height: 1.6; }
.data-table.compact th,
.data-table.compact td { padding: 7px 9px; font-size: 12px; }
.version-line { display: block; }
.baseline-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
  gap: 14px;
  margin-bottom: 12px;
}
@media (max-width: 720px) {
  .submit-grid { grid-template-columns: 1fr; }
  .create-field.narrow { max-width: none; }
}
</style>
