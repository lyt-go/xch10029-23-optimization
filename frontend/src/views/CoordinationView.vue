<template>
  <section class="page coord-page" data-testid="coordination">
    <header class="page-head">
      <div>
        <h2>预警传播采用协调台 · EW-531</h2>
        <p class="page-desc">
          EW-531 同一轮发布覆盖河西村、河东村；PS-186 补报撤销河西、河东不变。
          按规定顺序执行领单 → 撤区 → 采用单复核 → 小册抢占当班 → 河东返工 → 交付村委 → 旧版留存 → 本轮核定。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn primary" data-testid="resolve-all" type="button" :disabled="busy" @click="runResolve">
          {{ busy ? '执行中…' : '一键执行规定流程（幂等）' }}
        </button>
        <button class="btn" type="button" @click="reload">刷新状态</button>
      </div>
    </header>

    <p v-if="message" class="coord-message" :class="lastOk ? 'ok' : 'bad'" data-testid="coord-message">
      {{ message }}
    </p>

    <div class="coord-steps">
      <button
        v-for="step in steps"
        :key="step.key"
        class="btn coord-step"
        type="button"
        :data-testid="`step-${step.key}`"
        :disabled="busy"
        @click="runStep(step)"
      >
        <span class="step-no">{{ step.no }}</span>{{ step.label }}
      </button>
    </div>

    <div class="stat-row">
      <article class="stat-card">
        <span class="stat-label">当前预警版本</span>
        <strong class="stat-value">{{ overview.warning?.['预警版本'] ?? '—' }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">当前有效区域</span>
        <strong class="stat-value">{{ (overview['当前有效区域'] ?? []).join('、') || '—' }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">已撤销区域</span>
        <strong class="stat-value warn">{{ (overview['已撤销区域'] ?? []).join('、') || '无' }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">当班槽位 / 下一班</span>
        <strong class="stat-value small">{{ queue['当前槽位占用'] ?? '空闲' }} ｜ {{ queue['下一班开始'] ?? '—' }}</strong>
      </article>
    </div>

    <div class="coord-grid">
      <section class="coord-panel">
        <h3>印发单与当班产能</h3>
        <div class="table-scroll">
          <table class="data-table">
            <thead>
              <tr><th>单号</th><th>材料</th><th>区域</th><th>状态</th><th>槽位/交付</th><th>可再办</th></tr>
            </thead>
            <tbody>
              <tr v-for="o in overview.print_orders ?? []" :key="o.id" :data-testid="`order-${o['印发单号']}`">
                <td>{{ o['印发单号'] }}</td>
                <td class="wrap">{{ o['材料名称'] }}</td>
                <td>{{ o['受理区域'] }}</td>
                <td><span class="pill" :data-status="o.status">{{ o.status }}</span></td>
                <td class="wrap">{{ o['当班槽位状态'] || o['是否交付村委'] || '—' }}</td>
                <td>{{ o['可再办时间'] || '—' }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <div v-if="queue['排队']?.length" class="queue-box">
          <strong>下一班可再办队列：</strong>
          <span v-for="q in queue['排队']" :key="q['印发单号']" class="queue-item">
            {{ q['排队顺位'] }}. {{ q['印发单号'] }}（{{ q['材料名称'] }}，{{ q['可再办时间'] }} {{ q['可再办班次'] }}）
          </span>
        </div>
      </section>

      <section class="coord-panel">
        <h3>预警传播采用单（真实分发依据）</h3>
        <ul class="coord-list">
          <li v-for="a in overview.adoptions ?? []" :key="a.id">
            <div class="li-title">{{ a['采用单号'] }} ｜ {{ a['来源警次'] }} {{ a['预警版本'] }} ｜ {{ a['采用区域'] }}</div>
            <div class="li-sub">状态：{{ a.status }} ｜ {{ a['资格状态'] || a['复核结论'] }}</div>
          </li>
        </ul>
        <h3>发放台账（当班最终发出）</h3>
        <ul class="coord-list">
          <li v-for="d in overview.dispatch_records ?? []" :key="d.id" :data-testid="`dispatch-${d['发放编号']}`">
            <div class="li-title">{{ d['发放编号'] }} ｜ {{ d['材料名称'] }}</div>
            <div class="li-sub">{{ d['来源警次'] }} {{ d['预警版本'] }} ｜ 区域：{{ d['发放区域'] }} ｜ 交：{{ d['交付对象'] }} ｜ {{ d['交付时间'] }} ｜ 依据 {{ d['分发依据'] }}（{{ d['批次'] }}）</div>
          </li>
        </ul>
      </section>
    </div>

    <section v-if="settlement" class="coord-panel settlement" data-testid="settlement">
      <h3>本轮分发核定：为什么只能给一村分发（{{ settlement['核定单号'] }}）</h3>
      <ol class="reason-list">
        <li v-for="(reason, i) in settlement['核定明细']?.['为什么只能给一村分发'] ?? reasonFallback" :key="i">{{ reason }}</li>
      </ol>
      <div class="settle-cols">
        <div>
          <h4>真正交给村委的材料</h4>
          <ul class="coord-list">
            <li v-for="d in settlement['核定明细']?.['哪份材料真正交给村委'] ?? []" :key="d['发放记录']">
              <div class="li-title">{{ d['发放记录'] }} {{ d['材料'] }}</div>
              <div class="li-sub">{{ d['地区'].join('、') }} ｜ {{ d['警次'] }} {{ d['预警版本'] }} ｜ {{ d['交付对象'] }} {{ d['交付时间'] }}</div>
            </li>
            <li v-if="!(settlement['核定明细']?.['哪份材料真正交给村委'] ?? []).length" class="muted">尚未交付</li>
          </ul>
        </div>
        <div>
          <h4>另一份何时可再办</h4>
          <ul class="coord-list">
            <li v-for="q in settlement['核定明细']?.['另一份何时可再办'] ?? []" :key="q['印发单号']">
              <div class="li-title">{{ q['印发单号'] }} {{ q['材料名称'] }}</div>
              <div class="li-sub">{{ q['区域'] }} ｜ {{ q['可再办时间'] }} {{ q['可再办班次'] }} ｜ 第 {{ q['排队顺位'] }} 顺位</div>
            </li>
            <li v-if="!(settlement['核定明细']?.['另一份何时可再办'] ?? []).length" class="muted">无待再办</li>
          </ul>
        </div>
        <div>
          <h4>撤回前已发旧版原样可查</h4>
          <ul class="coord-list">
            <li v-for="h in settlement['核定明细']?.['撤回前已发旧版回查'] ?? []" :key="h['发放记录']">
              <div class="li-title">{{ h['发放记录'] }} {{ h['材料'] }}</div>
              <div class="li-sub">{{ h['预警版本'] }} ｜ 原范围 {{ h['原刊发范围'].join('、') }} ｜ {{ h['时间'] }}</div>
            </li>
          </ul>
        </div>
      </div>
    </section>

    <section class="coord-panel">
      <h3>事件链</h3>
      <div class="timeline-log coord-events">
        <div v-for="e in recentEvents" :key="e.id" class="event-line">
          <span class="event-time">{{ e['发生时间'] }}</span>
          <span class="event-kind">{{ e['事件类型'] }}</span>
          <span class="event-detail">{{ e['事件详情'] }}</span>
        </div>
      </div>
    </section>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import { request } from '@/api/client'

type Row = Record<string, any>

type Step = { key: string; no: string; label: string; path: string; body?: Record<string, unknown> }

const steps: Step[] = [
  { key: 'claim', no: '1', label: '印发席领取 ED-141', path: '/api/dissemination/print-orders/ED-141/claim', body: { operator: '印发席-小赵' } },
  { key: 'apply', no: '2', label: '适用 PS-186 撤河西', path: '/api/dissemination/supplements/PS-186/apply', body: { operator: '林复核' } },
  { key: 'adoption', no: '3', label: '复核保存河东采用单', path: '/api/dissemination/adoptions/review', body: { operator: '传播资格复核岗' } },
  { key: 'preempt', no: '4', label: 'ED-142 河东小册抢占当班', path: '/api/dissemination/print-orders/ED-142/preempt', body: { operator: '印发席-小赵' } },
  { key: 'rework', no: '5', label: 'ED-141 只保留河东返工', path: '/api/dissemination/print-orders/ED-141/rework', body: { operator: '印发席-小赵' } },
  { key: 'deliver', no: '6', label: 'ED-142 交付河东村委', path: '/api/dissemination/print-orders/ED-142/deliver', body: { recipient: '河东村委会', operator: '印发席-小赵' } },
  { key: 'retain', no: '7', label: 'ED-141 旧页留存回查', path: '/api/dissemination/print-orders/ED-141/retain-old', body: { operator: '印发席-小赵' } },
  { key: 'settle', no: '8', label: '本轮核定注明一村原因', path: '/api/dissemination/settle/EW-531', body: {} },
]

const overview = ref<Row>({})
const queue = ref<Row>({})
const message = ref('')
const lastOk = ref(true)
const busy = ref(false)

const settlement = computed<Row | null>(() => overview.value.settlement ?? null)
const recentEvents = computed<Row[]>(() => {
  const events = (overview.value.events ?? []) as Row[]
  return [...events].sort((a, b) => Number(a.id) - Number(b.id)).slice(-12).reverse()
})
const reasonFallback = computed<string[]>(() => (settlement.value ? [String(settlement.value['仅一村原因'] ?? '')] : []))

async function postJson(path: string, body: Record<string, unknown> = {}): Promise<Row> {
  const response = await request(path, { method: 'POST', body: JSON.stringify(body) })
  return (await response.json()) as Row
}

async function reload() {
  const response = await request('/api/dissemination/scenario?warning=EW-531')
  if (!response.ok) throw new Error('场景状态读取失败')
  overview.value = (await response.json()) as Row
  queue.value = (overview.value.queue ?? {}) as Row
}

async function runStep(step: Step) {
  busy.value = true
  message.value = ''
  try {
    const result = await postJson(step.path, step.body ?? {})
    lastOk.value = result.ok !== false
    message.value = `${step.label}：${result.message ?? (lastOk.value ? '完成' : '未通过')}`
    await reload()
  } catch (error) {
    lastOk.value = false
    message.value = error instanceof Error ? error.message : '操作失败'
  } finally {
    busy.value = false
  }
}

async function runResolve() {
  busy.value = true
  message.value = ''
  try {
    const result = await postJson('/api/dissemination/resolve/EW-531', { operator: '协调台' })
    lastOk.value = result.ok !== false
    message.value = result.message ?? (lastOk.value ? '规定流程执行完成' : '流程未通过')
    await reload()
  } catch (error) {
    lastOk.value = false
    message.value = error instanceof Error ? error.message : '执行失败'
  } finally {
    busy.value = false
  }
}

onMounted(() => {
  void reload().catch((error: unknown) => {
    message.value = error instanceof Error ? error.message : '状态加载失败'
    lastOk.value = false
  })
})
</script>

<style scoped>
.coord-message {
  padding: 10px 14px;
  border-radius: 8px;
  margin: 8px 0 12px;
  font-size: 14px;
}
.coord-message.ok { background: #ecfdf5; color: #065f46; border: 1px solid #a7f3d0; }
.coord-message.bad { background: #fef2f2; color: #991b1b; border: 1px solid #fecaca; }
.coord-steps { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 14px; }
.coord-step { display: inline-flex; align-items: center; gap: 6px; }
.step-no {
  display: inline-flex; align-items: center; justify-content: center;
  width: 20px; height: 20px; border-radius: 50%; background: #1d4ed8; color: #fff;
  font-size: 12px; font-weight: 700;
}
.stat-value.warn { color: #b45309; }
.stat-value.small { font-size: 15px; }
.coord-grid { display: grid; grid-template-columns: minmax(0, 1.2fr) minmax(0, 1fr); gap: 14px; margin-bottom: 14px; }
.coord-panel {
  background: #fff; border: 1px solid var(--border, #e5e7eb); border-radius: 12px;
  padding: 14px 16px; margin-bottom: 14px;
}
.coord-panel h3 { margin: 0 0 10px; font-size: 16px; }
.coord-panel h4 { margin: 10px 0 6px; font-size: 14px; color: #334155; }
.wrap { max-width: 260px; white-space: normal; }
.pill { padding: 2px 8px; border-radius: 999px; font-size: 12px; background: #e0e7ff; color: #3730a3; white-space: nowrap; }
.pill[data-status='已交付'] { background: #dcfce7; color: #166534; }
.pill[data-status='旧版留存'] { background: #f1f5f9; color: #475569; }
.pill[data-status='返工排程'] { background: #fef3c7; color: #92400e; }
.pill[data-status='印刷完成'] { background: #dbeafe; color: #1e40af; }
.queue-box { margin-top: 10px; padding: 10px; background: #fffbeb; border: 1px solid #fde68a; border-radius: 8px; font-size: 13px; }
.queue-item { display: block; margin-top: 4px; }
.coord-list { list-style: none; margin: 0 0 8px; padding: 0; }
.coord-list li { padding: 8px 10px; border: 1px solid #eef2f7; border-radius: 8px; margin-bottom: 6px; background: #fafbff; }
.li-title { font-weight: 600; font-size: 13px; color: #1e293b; }
.li-sub { font-size: 12px; color: #64748b; margin-top: 3px; line-height: 1.5; }
.muted { color: #94a3b8; font-size: 13px; }
.settlement { border-color: #bfdbfe; background: #f8faff; }
.reason-list { margin: 0 0 10px; padding-left: 22px; }
.reason-list li { margin-bottom: 8px; line-height: 1.7; font-size: 14px; color: #1e293b; }
.settle-cols { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; }
.coord-events { max-height: 260px; }
.event-line { display: flex; gap: 10px; font-size: 12px; line-height: 1.6; padding: 3px 0; }
.event-time { color: #93c5fd; white-space: nowrap; }
.event-kind { color: #fbbf24; white-space: nowrap; font-weight: 600; min-width: 150px; }
.event-detail { color: #e2e8f0; }
.nav-highlight { font-weight: 700; }
@media (max-width: 1100px) {
  .coord-grid, .settle-cols { grid-template-columns: 1fr; }
}
</style>
