<template>
  <section class="page" :data-module="meta.key">
    <header class="page-head">
      <div>
        <h2>{{ meta.name }}</h2>
        <p class="page-desc">{{ meta.desc }}</p>
      </div>
      <div class="page-actions">
        <button class="btn primary" data-testid="open-create" type="button" @click="openCreate">
          登记{{ meta.entity }}
        </button>
        <button class="btn" data-testid="export" type="button" @click="exportRows">
          导出{{ meta.name }}清单
        </button>
      </div>
    </header>

    <div class="stat-row">
      <article v-for="item in stats" :key="item.label" class="stat-card">
        <span class="stat-label">{{ item.label }}</span>
        <strong class="stat-value">{{ item.value }}</strong>
      </article>
    </div>

    <p class="status-legend">
      <span v-for="item in statusSummary" :key="item.status" class="legend-item">
        {{ item.status }}：{{ item.count }}
      </span>
    </p>

    <form class="filter-bar" @submit.prevent="reload">
      <label v-for="field in filterFields" :key="field" class="filter-item">
        <span>{{ field }}</span>
        <input v-model="filters[field]" :data-testid="`filter-${field}`" :placeholder="`按${field}检索`" />
      </label>
      <button class="btn" data-testid="query" type="submit">查询</button>
      <button class="btn ghost" data-testid="reset" type="button" @click="resetFilters">重置条件</button>
    </form>

    <form
      v-if="meta.key === 'remedy_plan'"
      class="credential-bar"
      data-testid="credential-accept-bar"
      @submit.prevent="acceptCredential"
    >
      <strong>风险立项凭据受理：</strong>
      <input
        v-model="credentialCode"
        class="credential-input"
        data-testid="credential-code-input"
        placeholder="粘贴原凭据编号，如 LX-PLOT-001-铅-东区-006（不带合办选项，按凭据原区域受理）"
      />
      <button class="btn primary" data-testid="accept-credential" type="submit" :disabled="credentialBusy">
        {{ credentialBusy ? '受理中…' : '受理凭据并提交立项' }}
      </button>
      <RouterLink class="link" to="/risk-initiation" data-testid="open-initiation-desk">打开风险立项办理台</RouterLink>
    </form>
    <p v-if="credentialMessage" class="credential-message" :class="credentialOk ? 'ok' : 'error-text'" data-testid="credential-message">
      {{ credentialMessage }}
    </p>

    <p v-if="noticeMessage" class="notice-text" role="status" data-testid="workbench-notice">{{ noticeMessage }}</p>

    <div class="table-scroll"><table class="data-table">
      <thead>
        <tr>
          <th v-for="column in meta.fields" :key="column">{{ column }}</th>
          <th>当前状态</th>
          <th>可执行动作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in rows" :key="String(row.id)" :data-testid="`row-${row.id}`" :data-status="String(row.status)">
          <td v-for="column in meta.fields" :key="column">{{ row[column] ?? '—' }}</td>
          <td>{{ row.status }}</td>
          <td class="row-actions">
            <button
              v-for="action in meta.actions"
              :key="action"
              class="link"
              type="button"
              :data-testid="`action-${row.id}-${action}`"
              @click="runAction(action, row)"
            >
              {{ action }}
            </button>
            <RouterLink
              v-if="meta.key === 'risk_grade'"
              class="link row-cross-link"
              :to="`/risk-initiation?riskId=${row.id}`"
              :data-testid="`goto-initiation-${row.id}`"
            >
              立项办理台
            </RouterLink>
            <RouterLink
              v-if="meta.key === 'remedy_plan'"
              class="link row-cross-link"
              :to="`/risk-initiation?planId=${row.id}`"
              :data-testid="`track-plan-${row.id}`"
            >
              凭据追踪
            </RouterLink>
          </td>
        </tr>
        <tr v-if="!rows.length">
          <td :colspan="meta.fields.length + 2" class="empty-state">
            暂无{{ meta.name }}数据，可先登记{{ meta.entity }}
          </td>
        </tr>
      </tbody>
    </table></div>

    <div v-if="showCreate" class="modal-backdrop" data-testid="create-modal">
      <form class="modal" @submit.prevent="submitCreate">
        <h3>登记{{ meta.entity }}</h3>
        <label v-for="field in meta.fields" :key="field" class="create-field">
          <span>{{ field }}</span>
          <input v-model="createValues[field]" :data-testid="`create-${field}`" :required="meta.fields.slice(0, 3).includes(field)" />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="showCreate = false">取消</button>
          <button class="btn primary" data-testid="submit-create" type="submit" :disabled="creating">
            {{ creating ? '提交中…' : '确认登记' }}
          </button>
        </div>
      </form>
    </div>

    <footer class="page-foot">
      <span>共 {{ total }} 条{{ meta.name }}记录</span>
      <span v-if="errorMessage" class="error-text">{{ errorMessage }}</span>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import {
  createEntry,
  downloadEntries,
  listEntries,
  moduleMeta,
  runAction as applyAction,
} from '@/api/backend-service'
import { submitCase } from '@/api/initiation'
import type { EntryRow } from '@/data/types'

const props = defineProps<{ moduleKey: string }>()
const meta = moduleMeta(props.moduleKey)
const rows = ref<EntryRow[]>([])
const total = ref(0)
const errorMessage = ref('')
const noticeMessage = ref('')
const filters = ref<Record<string, string>>({})
const filterFields = meta.fields.slice(0, 3)
const showCreate = ref(false)
const creating = ref(false)
const createValues = ref<Record<string, string>>({})
const credentialCode = ref('')
const credentialBusy = ref(false)
const credentialMessage = ref('')
const credentialOk = ref(true)
const stats = computed(() => [
  { label: meta.metrics[0], value: total.value },
  { label: meta.metrics[1], value: rows.value.filter((row) => row.status === meta.statuses[1]).length },
  {
    label: meta.metrics[2],
    value: rows.value.filter((row) => row.status === (meta.statuses.includes('已确认') ? '已确认' : meta.statuses[meta.statuses.length - 1])).length,
  },
])
const statusSummary = computed(() =>
  meta.statuses.map((status) => ({
    status,
    count: rows.value.filter((row) => String(row.status) === status).length,
  })),
)

function resetFilters() {
  filters.value = {}
  void reload()
}

async function exportRows() {
  errorMessage.value = ''
  try {
    await downloadEntries(meta.key, filters.value)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '导出失败'
  }
}

function openCreate() {
  createValues.value = Object.fromEntries(meta.fields.map((field) => [field, '']))
  errorMessage.value = ''
  showCreate.value = true
}

async function submitCreate() {
  creating.value = true
  errorMessage.value = ''
  try {
    const result = await createEntry(meta.key, createValues.value)
    if (!result.ok) throw new Error(result.message)
    showCreate.value = false
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '登记失败'
  } finally {
    creating.value = false
  }
}

async function runAction(action: string, row: EntryRow) {
  errorMessage.value = ''
  noticeMessage.value = ''
  try {
    const result = await applyAction(meta.key, Number(row.id), action)
    if (!result.ok) throw new Error(result.message)
    noticeMessage.value = result.message || `动作「${action}」已完成`
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '操作失败'
  }
}

async function acceptCredential() {
  credentialMessage.value = ''
  if (!credentialCode.value.trim()) {
    credentialOk.value = false
    credentialMessage.value = '请填写风险立项凭据编号'
    return
  }
  credentialBusy.value = true
  try {
    const result = await submitCase({ credential_code: credentialCode.value.trim(), actor: '项目负责人' })
    credentialOk.value = result.ok
    credentialMessage.value = result.message
    if (result.ok) {
      noticeMessage.value = result.message
      credentialCode.value = ''
      await reload()
    }
  } catch (error) {
    credentialOk.value = false
    credentialMessage.value = error instanceof Error ? error.message : '凭据受理失败'
  } finally {
    credentialBusy.value = false
  }
}

let requestNumber = 0
async function reload() {
  const current = ++requestNumber
  errorMessage.value = ''
  try {
    const payload = await listEntries(meta.key, filters.value)
    if (current !== requestNumber) return
    rows.value = payload.items
    total.value = payload.total
  } catch (error) {
    if (current === requestNumber) errorMessage.value = error instanceof Error ? error.message : '业务列表读取失败'
  }
}

onMounted(reload)
</script>

<style scoped>
.credential-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  align-items: center;
  background: #fff;
  border: 1px solid var(--border);
  border-left: 4px solid #175849;
  border-radius: 10px;
  padding: 12px 14px;
  margin: 12px 0;
  font-size: 13px;
}
.credential-input {
  flex: 1;
  min-width: 260px;
  border: 1px solid #9eafa4;
  border-radius: 6px;
  padding: 8px 10px;
  font: inherit;
}
.credential-message,
.notice-text {
  margin: 0 0 8px;
  font-size: 13px;
  padding: 8px 12px;
  border-radius: 8px;
}
.credential-message.ok,
.notice-text {
  background: #e9f7ef;
  border: 1px solid #9ad3b4;
  color: #166534;
}
.row-cross-link {
  margin-left: 8px;
  font-weight: 700;
  white-space: nowrap;
}
</style>
