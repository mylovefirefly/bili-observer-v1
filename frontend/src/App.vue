<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { api } from './api'
import MetricChart from './components/MetricChart.vue'

const INTERVALS = [
  { value: 5, label: '5 秒' },
  { value: 15, label: '15 秒' },
  { value: 30, label: '30 秒' },
  { value: 60, label: '1 分钟' },
  { value: 120, label: '2 分钟' },
  { value: 300, label: '5 分钟' },
  { value: 600, label: '10 分钟' },
  { value: 1800, label: '30 分钟' },
  { value: 3600, label: '1 小时' }
]

const METRICS = [
  { key: 'view', label: '播放量', color: '#00a1d6' },
  { key: 'like', label: '点赞', color: '#fb7299' },
  { key: 'favorite', label: '收藏', color: '#ffa000' },
  { key: 'coin', label: '投币', color: '#ffd21e' },
  { key: 'danmaku', label: '弹幕', color: '#7ed321' },
  { key: 'share', label: '分享', color: '#b37feb' },
  { key: 'reply', label: '评论', color: '#5bc0de' },
  { key: 'online', label: '在线人数', color: '#ff5722' }
]

const input = ref('')
const interval = ref(60)
const loading = ref(false)
const error = ref('')

const activeSession = ref(null)
const chartSession = ref(null)
const chartSamples = ref([])
const chartMode = ref('empty') // empty | live | history

const history = ref([])
const now = ref(new Date())
const lastSampleAt = ref(0)

let ws = null
let timer = null

const isRunning = computed(() => !!activeSession.value && ['running', 'paused'].includes(activeSession.value.status))
const isPaused = computed(() => !!activeSession.value && activeSession.value.status === 'paused')
const statusLabel = computed(() => {
  if (!activeSession.value) return ''
  return ({ running: '采集中', paused: '已暂停', stopped: '已结束', error: '出错暂停' }[activeSession.value.status] || activeSession.value.status)
})
const statusColor = computed(() => ({ running: 'var(--ok)', paused: 'var(--warn)', stopped: 'var(--text-dim)', error: 'var(--danger)' }[activeSession.value?.status] || 'var(--text-dim)'))

const startedAtMs = computed(() => chartSession.value ? new Date(chartSession.value.started_at).getTime() : 0)
const elapsedText = computed(() => startedAtMs.value ? formatDuration(now.value.getTime() - startedAtMs.value) : '--:--')
const currentTimeText = computed(() => now.value.toLocaleTimeString('zh-CN', { hour12: false }))
const currentDateText = computed(() => now.value.toLocaleDateString('zh-CN'))
const nextInText = computed(() => {
  if (!activeSession.value || activeSession.value.status !== 'running') return '—'
  const intervalMs = activeSession.value.interval_seconds * 1000
  const remain = lastSampleAt.value ? intervalMs - (Date.now() - lastSampleAt.value) : intervalMs
  return Math.max(0, Math.ceil(remain / 1000)) + ' 秒'
})
const intervalLabel = computed(() => {
  const it = INTERVALS.find((x) => x.value === (chartSession.value && chartSession.value.interval_seconds))
  return it ? it.label : '—'
})

// 每项指标的汇总：最新值 / 较上次变化 / 变化率(每分钟) / 较开始变化
const summaries = computed(() => {
  const out = {}
  const arr = chartSamples.value
  const n = arr.length
  for (const m of METRICS) {
    const key = m.key
    if (!n) {
      out[key] = { value: null, delta: null, rate: null, deltaFromStart: null }
      continue
    }
    const last = arr[n - 1]
    const first = arr[0]
    const value = last[key] === null || last[key] === undefined ? null : Number(last[key])
    let delta = null
    let rate = null
    let deltaFromStart = null
    if (n >= 2) {
      const prev = arr[n - 2]
      if (prev[key] !== null && prev[key] !== undefined && last[key] !== null && last[key] !== undefined) {
        delta = Number(last[key]) - Number(prev[key])
      }
      const dtMin = (new Date(last.ts) - new Date(prev.ts)) / 60000
      if (dtMin > 0 && prev[key] !== null && prev[key] !== undefined && last[key] !== null && last[key] !== undefined) {
        rate = (Number(last[key]) - Number(prev[key])) / dtMin
      }
    }
    if (first[key] !== null && first[key] !== undefined && last[key] !== null && last[key] !== undefined) {
      deltaFromStart = Number(last[key]) - Number(first[key])
    }
    out[key] = { value, delta, rate, deltaFromStart }
  }
  return out
})

function normalizeSample(s) {
  return { ...s, like: s.like !== undefined && s.like !== null ? s.like : s.like_count }
}

function formatDuration(ms) {
  if (ms < 0) ms = 0
  const total = Math.floor(ms / 1000)
  const h = Math.floor(total / 3600)
  const m = Math.floor((total % 3600) / 60)
  const s = total % 60
  const pad = (n) => String(n).padStart(2, '0')
  return h > 0 ? `${pad(h)}:${pad(m)}:${pad(s)}` : `${pad(m)}:${pad(s)}`
}

function fmtNum(n) {
  if (n === null || n === undefined) return '—'
  return Number(n).toLocaleString('zh-CN')
}

function fmtSigned(n) {
  if (n === null || n === undefined) return '—'
  const num = n > 0 ? `+${n.toLocaleString('zh-CN')}` : n.toLocaleString('zh-CN')
  return num
}

function fmtTime(iso) {
  if (!iso) return '—'
  const d = new Date(iso)
  return `${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')} ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
}

function rateText(key) {
  const r = summaries.value[key].rate
  if (r === null || r === undefined) return '—'
  const abs = Math.abs(r)
  const num = (abs >= 10 || Number.isInteger(abs)) ? Math.round(abs).toLocaleString('zh-CN') : abs.toFixed(1)
  const arrow = r > 0 ? '▲' : r < 0 ? '▼' : '•'
  const sign = r > 0 ? '+' : r < 0 ? '-' : ''
  return `${arrow} ${sign}${num}/分`
}

function rateClass(key) {
  const r = summaries.value[key].rate
  if (r === null || r === undefined) return 'na'
  if (r > 0) return 'up'
  if (r < 0) return 'down'
  return 'flat'
}

function deltaClass(key) {
  const d = summaries.value[key].delta
  if (d === null || d === undefined) return 'na'
  if (d > 0) return 'up'
  if (d < 0) return 'down'
  return 'flat'
}

function connectWS(id) {
  closeWS()
  const proto = location.protocol === 'https:' ? 'wss' : 'ws'
  ws = new WebSocket(`${proto}://${location.host}/ws/observe/${id}`)
  ws.onmessage = (ev) => {
    let msg
    try { msg = JSON.parse(ev.data) } catch { return }
    if (msg.type === 'sample' && chartMode.value === 'live') {
      chartSamples.value.push(msg.data)
      lastSampleAt.value = Date.now()
    } else if (msg.type === 'status') {
      applyStatus(msg.data)
    }
  }
  ws.onclose = () => {
    if (activeSession.value && ['running', 'paused'].includes(activeSession.value.status)) {
      setTimeout(() => connectWS(id), 2000)
    }
  }
}

function closeWS() {
  if (ws) { try { ws.close() } catch { /* ignore */ } ws = null }
}

function applyStatus(s) {
  if (!s) return
  if (activeSession.value && s.id === activeSession.value.id) {
    activeSession.value = s
  }
  if (s.status === 'error') {
    error.value = s.last_error || '采样连续失败，已自动暂停'
  }
  if (s.status === 'stopped' || s.status === 'error') {
    closeWS()
  }
  refreshHistory()
}

async function startObserve() {
  error.value = ''
  const text = input.value.trim()
  if (!text) { error.value = '请输入视频 BV 号或链接'; return }
  loading.value = true
  try {
    const s = await api.start(text, Number(interval.value))
    activeSession.value = s
    chartSession.value = {
      id: s.id, bvid: s.bvid, title: s.title || s.bvid,
      owner: s.owner, started_at: s.started_at, interval_seconds: s.interval_seconds
    }
    const detail = await api.session(s.id)
    chartSamples.value = (detail.samples || []).map(normalizeSample)
    lastSampleAt.value = Date.now()
    chartMode.value = 'live'
    connectWS(s.id)
    await refreshHistory()
  } catch (e) {
    error.value = e.message
  } finally {
    loading.value = false
  }
}

async function stopObserve() {
  if (!activeSession.value) return
  try {
    const s = await api.stop(activeSession.value.id)
    applyStatus(s)
    chartMode.value = 'history'
  } catch (e) { error.value = e.message }
}

async function togglePause() {
  if (!activeSession.value) return
  const paused = activeSession.value.status !== 'paused'
  try {
    const s = await api.pause(activeSession.value.id, paused)
    activeSession.value = s
    if (s.status === 'running') {
      lastSampleAt.value = Date.now()
      connectWS(s.id)
    } else {
      closeWS()
    }
  } catch (e) { error.value = e.message }
}

async function refreshHistory() {
  try { history.value = await api.sessions() } catch { /* ignore */ }
}

async function viewSession(id) {
  try {
    const detail = await api.session(id)
    closeWS()
    chartMode.value = 'history'
    chartSession.value = {
      id: detail.id, bvid: detail.bvid, title: detail.title || detail.bvid,
      owner: detail.owner, started_at: detail.started_at, interval_seconds: detail.interval_seconds
    }
    chartSamples.value = (detail.samples || []).map(normalizeSample)
  } catch (e) { error.value = e.message }
}

async function backToLive() {
  if (!activeSession.value || !['running', 'paused'].includes(activeSession.value.status)) return
  chartMode.value = 'live'
  const detail = await api.session(activeSession.value.id)
  chartSession.value = {
    id: detail.id, bvid: detail.bvid, title: detail.title || detail.bvid,
    owner: detail.owner, started_at: detail.started_at, interval_seconds: detail.interval_seconds
  }
  chartSamples.value = (detail.samples || []).map(normalizeSample)
  lastSampleAt.value = Date.now()
  connectWS(activeSession.value.id)
}

async function removeSession(id) {
  if (!window.confirm('确定删除该观测记录吗？')) return
  try {
    await api.remove(id)
    if (chartSession.value && chartSession.value.id === id) {
      chartSession.value = null
      chartSamples.value = []
      chartMode.value = 'empty'
    }
    await refreshHistory()
  } catch (e) { error.value = e.message }
}

function exportSession(id, format) {
  window.open(api.exportUrl(id, format), '_blank')
}

function statusBadge(status) {
  return ({ running: '采集中', paused: '已暂停', stopped: '已结束', error: '出错' }[status] || status)
}

function statusColorOf(status) {
  return ({ running: 'var(--ok)', paused: 'var(--warn)', stopped: 'var(--text-dim)', error: 'var(--danger)' }[status] || 'var(--text-dim)')
}

onMounted(async () => {
  timer = setInterval(() => { now.value = new Date() }, 1000)
  await refreshHistory()
})

onBeforeUnmount(() => {
  clearInterval(timer)
  closeWS()
})
</script>

<template>
  <header class="head">
    <div>
      <h1>B 站视频实时数据观测站</h1>
      <p class="sub">零登录 · 实时观测播放 / 点赞 / 收藏 / 投币 / 弹幕 / 分享 / 评论 / 在线人数</p>
    </div>
    <span v-if="activeSession" class="status-badge" :style="{ color: statusColor, borderColor: statusColor }">
      <span class="dot" :class="{ pulse: activeSession.status === 'running' }" :style="{ background: statusColor }"></span>
      {{ statusLabel }}
    </span>
  </header>

  <section class="card">
    <div class="row gap">
      <input
        v-model="input"
        class="grow"
        placeholder="粘贴视频 BV 号或链接（支持 b23.tv 短链），如 BV1GJ411x7h7"
        @keyup.enter="startObserve"
        :disabled="isRunning"
      />
      <select v-model="interval" :disabled="isRunning" title="观测间隔">
        <option v-for="it in INTERVALS" :key="it.value" :value="it.value">每 {{ it.label }}</option>
      </select>
    </div>
    <div class="row gap btn-row">
      <button v-if="!isRunning" class="btn primary" :disabled="loading" @click="startObserve">
        {{ loading ? '启动中…' : '开始观测' }}
      </button>
      <template v-else>
        <button class="btn" @click="togglePause">{{ isPaused ? '继续' : '暂停' }}</button>
        <button class="btn danger" @click="stopObserve">停止</button>
      </template>
    </div>
  </section>

  <p v-if="error" class="error">{{ error }}</p>

  <section v-if="chartSession" class="card">
    <div class="row between info-top">
      <div class="grow">
        <div class="title">{{ chartSession.title }}</div>
        <div class="dim">BV: {{ chartSession.bvid }}<span v-if="chartSession.owner"> · UP主：{{ chartSession.owner }}</span></div>
      </div>
      <button v-if="activeSession && chartMode === 'history'" class="btn small" @click="backToLive">回到实时</button>
    </div>
    <div class="stats-grid">
      <div class="stat"><span class="k">当前时间</span><span class="v">{{ currentDateText }} {{ currentTimeText }}</span></div>
      <div class="stat"><span class="k">已观测时长</span><span class="v">{{ elapsedText }}</span></div>
      <div class="stat"><span class="k">采样点数</span><span class="v">{{ chartSamples.length }}</span></div>
      <div class="stat"><span class="k">下次采样</span><span class="v">{{ nextInText }}</span></div>
    </div>
  </section>

  <section class="card">
    <div class="row between sec-head">
      <h2>实时数据</h2>
      <span v-if="chartSession" class="dim small2">{{ chartSamples.length }} 个采样点 · 每 {{ intervalLabel }} 采样一次</span>
    </div>
    <div v-if="!chartSamples.length" class="chart-empty">
      <p v-if="chartMode === 'empty'">👆 输入视频 BV 号或链接，点击「开始观测」即可实时绘图</p>
      <p v-else>该会话暂无数据点</p>
    </div>
    <div v-else class="metric-grid">
      <div v-for="m in METRICS" :key="m.key" class="metric-card">
        <div class="mc-head">
          <span class="mc-name"><span class="swatch" :style="{ background: m.color }"></span>{{ m.label }}</span>
          <span class="mc-rate" :class="rateClass(m.key)">{{ rateText(m.key) }}</span>
        </div>
        <div class="mc-value">{{ fmtNum(summaries[m.key].value) }}</div>
        <div class="mc-sub">
          <span>较上次 <b :class="deltaClass(m.key)">{{ fmtSigned(summaries[m.key].delta) }}</b></span>
          <span class="sep">·</span>
          <span>较开始 <b>{{ fmtSigned(summaries[m.key].deltaFromStart) }}</b></span>
        </div>
        <MetricChart :metric="m" :samples="chartSamples" />
      </div>
    </div>
  </section>

  <section class="card">
    <div class="row between">
      <h2>历史观测</h2>
      <button class="btn small" @click="refreshHistory">刷新</button>
    </div>
    <p v-if="!history.length" class="dim">还没有观测记录。开始一次观测后，历史将保存在本地。</p>
    <div v-else class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>#</th><th>视频</th><th>开始时间</th><th>间隔</th><th>点数</th><th>状态</th><th class="ops">操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="s in history" :key="s.id">
            <td>{{ s.id }}</td>
            <td>
              <div class="title small">{{ s.title || s.bvid }}</div>
              <div class="dim small2">BV: {{ s.bvid }}</div>
            </td>
            <td>{{ fmtTime(s.started_at) }}</td>
            <td>{{ s.interval_seconds >= 60 ? (s.interval_seconds / 60) + ' 分钟' : s.interval_seconds + ' 秒' }}</td>
            <td>{{ s.sample_count }}</td>
            <td><span class="badge" :style="{ color: statusColorOf(s.status), borderColor: statusColorOf(s.status) }">{{ statusBadge(s.status) }}</span></td>
            <td class="ops">
              <button class="btn small" @click="viewSession(s.id)">回看</button>
              <button class="btn small" @click="exportSession(s.id, 'csv')">CSV</button>
              <button class="btn small" @click="exportSession(s.id, 'json')">JSON</button>
              <button class="btn small danger" @click="removeSession(s.id)">删除</button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </section>

  <footer class="foot dim">
    本工具零登录、仅读取公开数据并控制请求频率，尽量降低风控风险；仅供个人学习使用，请遵守 B 站用户协议与法律法规。
  </footer>
</template>

<style scoped>
.head { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin: 8px 0 16px; }
.head h1 { font-size: 22px; }
.sub { color: var(--text-dim); font-size: 13px; }

.status-badge {
  display: inline-flex; align-items: center; gap: 6px;
  border: 1px solid; border-radius: 999px; padding: 4px 12px;
  font-size: 13px; white-space: nowrap;
}
.dot { width: 8px; height: 8px; border-radius: 50%; }
.dot.pulse { animation: pulse 1.6s ease-in-out infinite; }
@keyframes pulse {
  0%, 100% { opacity: 1; box-shadow: 0 0 0 0 rgba(74, 222, 128, .5); }
  50% { opacity: .55; box-shadow: 0 0 0 6px rgba(74, 222, 128, 0); }
}

.row { display: flex; align-items: center; }
.row.gap { gap: 10px; }
.row.between { justify-content: space-between; gap: 10px; }
.grow { flex: 1; min-width: 0; }
.btn-row { margin-top: 12px; flex-wrap: wrap; }

.btn { background: #1e3440; color: var(--text); }
.btn:hover { filter: brightness(1.12); }
.btn.primary { background: var(--primary); color: #fff; font-weight: 600; }
.btn.danger { background: rgba(248, 113, 113, .16); color: #fca5a5; }
.btn.small { padding: 4px 10px; font-size: 12px; border-radius: 6px; margin-right: 4px; }

.info-top { margin-bottom: 12px; }
.title { font-size: 16px; font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.title.small { font-size: 13px; max-width: 320px; }
.dim { color: var(--text-dim); font-size: 13px; }
.small2 { font-size: 12px; }

.stats-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 10px; }
.stat {
  background: #0d1820; border: 1px solid var(--card-border); border-radius: 8px;
  padding: 8px 12px; display: flex; flex-direction: column;
}
.stat .k { color: var(--text-dim); font-size: 12px; }
.stat .v { font-size: 16px; font-weight: 600; font-variant-numeric: tabular-nums; }

.sec-head { margin-bottom: 12px; }
.sec-head h2 { font-size: 16px; }

.metric-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(300px, 1fr));
  gap: 14px;
}
.metric-card {
  background: #0d1820;
  border: 1px solid var(--card-border);
  border-radius: 10px;
  padding: 12px 14px 8px;
  display: flex;
  flex-direction: column;
}
.mc-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.mc-name { display: inline-flex; align-items: center; gap: 6px; font-size: 14px; font-weight: 600; }
.swatch { width: 10px; height: 10px; border-radius: 3px; display: inline-block; }
.mc-rate {
  font-size: 13px; font-weight: 700; font-variant-numeric: tabular-nums;
  padding: 2px 10px; border-radius: 999px; white-space: nowrap;
}
.mc-rate.up { color: #ff6b6b; background: rgba(255, 107, 107, .12); }
.mc-rate.down { color: #4ade80; background: rgba(74, 222, 128, .12); }
.mc-rate.flat { color: var(--text-dim); background: rgba(255, 255, 255, .05); }
.mc-rate.na { color: var(--text-dim); background: rgba(255, 255, 255, .05); }

.mc-value { font-size: 22px; font-weight: 700; margin: 4px 0 2px; font-variant-numeric: tabular-nums; }
.mc-sub { font-size: 12px; color: var(--text-dim); margin-bottom: 6px; display: flex; flex-wrap: wrap; gap: 6px; }
.mc-sub b { font-weight: 600; font-variant-numeric: tabular-nums; }
.mc-sub b.up { color: #ff6b6b; }
.mc-sub b.down { color: #4ade80; }
.mc-sub b.flat, .mc-sub b.na { color: var(--text-dim); }
.sep { opacity: .5; }

.chart-empty {
  padding: 48px 16px; color: var(--text-dim); text-align: center;
}

.table-wrap { overflow-x: auto; }
table { width: 100%; border-collapse: collapse; font-size: 13px; }
th, td { text-align: left; padding: 8px 10px; border-bottom: 1px solid var(--card-border); white-space: nowrap; }
th { color: var(--text-dim); font-weight: 500; }
.ops { text-align: right; }
.badge { border: 1px solid; border-radius: 999px; padding: 1px 10px; font-size: 12px; }

.foot { text-align: center; font-size: 12px; margin: 8px 0 20px; }

@media (max-width: 640px) {
  #app { padding: 10px; }
  .head { flex-direction: column; align-items: flex-start; }
  .head h1 { font-size: 18px; }
  select { max-width: 140px; }
}
</style>