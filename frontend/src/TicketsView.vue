<script setup>
import { ElAlert, ElButton, ElInput } from 'element-plus'
import { computed, onActivated, ref, shallowRef, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { readConversation } from './api/chat'
import { useAuth } from './stores/auth'
import { createTicket, listTickets, readTicket, replyTicket, updateTicketStatus } from './api/tickets'

const route = useRoute()
const router = useRouter()
const auth = useAuth()
const labels = { pending: '待处理', processing: '处理中', completed: '已完成' }
const tickets = ref([])
const detail = shallowRef(null)
const filter = ref('')
const title = ref('')
const description = ref('')
const source = shallowRef(null)
const showForm = ref(false)
const pending = shallowRef(null)
const busy = ref(false)
const error = ref('')
const notice = ref('')
const replyContent = ref('')
const resolution = ref('')
const actionPending = shallowRef(null)
const actionLabels = { processing: '开始处理', reply: '发送回复', completed: '完成工单' }
const validContent = (value) => {
  const length = Array.from(value.trim()).length
  return length > 0 && length <= 5000
}
function recordTime(value) {
  // SQLite 的时间为 UTC，展示时转换为中国标准时间。
  const utc = /Z$|[+-]\d{2}:\d{2}$/.test(value) ? value : value + 'Z'
  return new Intl.DateTimeFormat('zh-CN', {
    timeZone: 'Asia/Shanghai', dateStyle: 'medium', timeStyle: 'medium',
  }).format(new Date(utc))
}
const formValid = computed(() => {
  const titleLength = Array.from(title.value.trim()).length
  const descriptionLength = Array.from(description.value.trim()).length
  return titleLength > 0 && titleLength <= 120 && descriptionLength > 0 && descriptionLength <= 5000
})

async function refresh() {
  tickets.value = await listTickets(filter.value)
}

async function run(operation, fallback) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  notice.value = ''
  try {
    await operation()
  } catch (exception) {
    const message = exception.response?.data?.detail
    error.value = typeof message === 'string' ? message : fallback
  } finally {
    busy.value = false
  }
}

function beginManual() {
  source.value = null
  title.value = ''
  description.value = ''
  showForm.value = true
  error.value = ''
}

async function activate() {
  await run(async () => {
    await refresh()
    const conversation = route.query.conversation
    if (typeof conversation === 'string' && !pending.value) {
      const context = await readConversation(conversation)
      source.value = context
      title.value = Array.from(context.title).slice(0, 120).join('')
      description.value = context.turns.at(-1)?.question || ''
      showForm.value = true
      // 消费入口参数，后续切换页面不会覆盖尚未提交的表单。
      await router.replace('/tickets')
    }
  }, '无法加载工单或关联会话。')
}

onActivated(activate)
watch(() => route.query.conversation, (value) => {
  if (route.path === '/tickets' && value) activate()
})

function openDetail(id) {
  return run(async () => {
    detail.value = await readTicket(id)
    replyContent.value = ''
    resolution.value = ''
  }, '工单详情加载失败。')
}

function submit() {
  if (!pending.value && !formValid.value) return
  return run(async () => {
    pending.value ??= {
      request_id: crypto.randomUUID(),
      title: title.value.trim(),
      description: description.value.trim(),
      conversation_id: source.value?.id || null,
    }
    try {
      detail.value = await createTicket(pending.value)
    } catch (exception) {
      if (exception.response && exception.response.status < 500) pending.value = null
      throw exception
    }
    pending.value = null
    showForm.value = false
    notice.value = '工单已创建。'
    // 列表刷新失败时，已经创建的工单详情仍可查看。
    await refresh()
  }, '暂未收到创建结果，请使用原内容重试。')
}

function handleAction(kind) {
  const current = detail.value
  if (!current || current.status === 'completed' || pending.value) return
  if (!actionPending.value && kind === 'reply' && !validContent(replyContent.value)) return
  if (!actionPending.value && kind === 'completed' && !validContent(resolution.value)) return
  return run(async () => {
    // 未收到结果时保留原请求和内容，重试不会新增第二条回复。
    actionPending.value ??= {
      id: current.id, kind,
      payload: {
        request_id: crypto.randomUUID(), version: current.version,
        ...(kind === 'reply' ? { content: replyContent.value.trim() }
          : { status: kind, resolution: kind === 'completed' ? resolution.value.trim() : '' }),
      },
    }
    const operation = actionPending.value
    try {
      detail.value = operation.kind === 'reply'
        ? await replyTicket(operation.id, operation.payload)
        : await updateTicketStatus(operation.id, operation.payload)
    } catch (exception) {
      if (exception.response && exception.response.status < 500) actionPending.value = null
      if (exception.response?.status === 409) detail.value = await readTicket(current.id)
      throw exception
    }
    actionPending.value = null
    replyContent.value = ''
    resolution.value = ''
    notice.value = '处理记录已保存。'
    await refresh()
  }, '暂未收到处理结果，请使用原内容重试。')
}
</script>

<template>
  <main class="workspace">
    <p class="eyebrow">售后支持 / 工单管理</p>
    <div class="section-heading">
      <h1>售后工单</h1>
      <el-button type="primary" :disabled="busy || Boolean(pending) || Boolean(actionPending)" @click="beginManual">新建工单</el-button>
    </div>
    <p class="intro">记录需要人工跟进的问题，并查看处理进度。</p>
    <el-alert v-if="error" :title="error" type="error" :closable="false" show-icon />
    <el-alert v-if="notice" :title="notice" type="success" :closable="false" show-icon />

    <form v-if="showForm" class="panel ticket-section" @submit.prevent="submit">
      <h2>{{ source ? '基于会话创建工单' : '创建售后工单' }}</h2>
      <p v-if="source" class="hint">关联会话「{{ source.title }}」，提交时会保存最近 20 轮会话。</p>
      <label for="ticket-title" class="field-label">工单标题</label>
      <el-input id="ticket-title" v-model="title" :disabled="busy || Boolean(pending)" placeholder="最多 120 个字符" />
      <label for="ticket-description" class="field-label description-label">问题描述</label>
      <el-input
        id="ticket-description" v-model="description" type="textarea" :rows="4"
        :disabled="busy || Boolean(pending)" placeholder="请说明具体问题和希望获得的处理，最多 5000 个字符"
      />
      <div class="actions">
        <el-button native-type="submit" type="primary" :loading="busy" :disabled="busy || (!pending && !formValid)">
          {{ pending && !busy ? '重试创建' : '提交工单' }}
        </el-button>
        <el-button :disabled="busy || Boolean(pending)" @click="showForm = false">取消</el-button>
      </div>
    </form>

    <section class="panel ticket-section" aria-labelledby="ticket-list-title">
      <div class="section-heading">
        <h2 id="ticket-list-title">工单列表</h2>
        <el-button size="small" :disabled="busy" @click="run(refresh, '刷新失败。')">刷新列表</el-button>
      </div>
      <label for="ticket-filter" class="filter-label">处理状态</label>
      <select id="ticket-filter" v-model="filter" :disabled="busy" @change="run(refresh, '筛选失败。')">
        <option value="">全部</option>
        <option v-for="(label, value) in labels" :key="value" :value="value">{{ label }}</option>
      </select>
      <p v-if="!tickets.length" class="empty">{{ busy ? '正在加载…' : '当前没有工单。' }}</p>
      <ul v-else class="ticket-list">
        <li v-for="ticket in tickets" :key="ticket.id">
          <div>
            <strong>{{ ticket.title }}</strong>
            <p class="hint">工单 #{{ ticket.id }} · {{ ticket.conversation_id ? '来自客服会话' : '手动创建' }}</p>
          </div>
          <span class="ticket-status" :data-status="ticket.status">{{ labels[ticket.status] }}</span>
          <el-button size="small" :disabled="busy || Boolean(actionPending)" @click="openDetail(ticket.id)">查看详情</el-button>
        </li>
      </ul>
    </section>

    <section v-if="detail" class="panel ticket-section" aria-labelledby="ticket-detail-title">
      <div class="section-heading">
        <h2 id="ticket-detail-title">工单 #{{ detail.id }} · {{ detail.title }}</h2>
        <div>
          <el-button size="small" :disabled="busy || Boolean(actionPending)" @click="openDetail(detail.id)">刷新详情</el-button>
          <el-button size="small" :disabled="busy || Boolean(actionPending)" @click="detail = null">关闭详情</el-button>
        </div>
      </div>
      <p class="hint">当前状态 · {{ labels[detail.status] }}</p>
      <p class="ticket-text">{{ detail.description }}</p>
      <section v-if="detail.status === 'completed'" aria-label="处理结果" class="resolution">
        <h3>处理结果</h3>
        <p class="ticket-text">{{ detail.resolution || '此工单为旧版已完成工单，未记录处理结果。' }}</p>
      </section>
      <div v-if="auth.isStaff && detail.status !== 'completed' && !pending">
        <el-alert v-if="actionPending" title="暂未确认提交结果，请重试原操作。" type="warning" :closable="false" />
        <el-button v-if="actionPending" :disabled="busy" @click="handleAction(actionPending.kind)">重试{{ actionLabels[actionPending.kind] }}</el-button>
        <el-button v-else-if="detail.status === 'pending'" type="primary" :disabled="busy" @click="handleAction('processing')">开始处理</el-button>
        <template v-if="detail.status === 'processing'">
          <form class="handling-form" @submit.prevent="handleAction('reply')">
            <label for="ticket-reply" class="field-label">回复处理进展</label>
            <el-input id="ticket-reply" v-model="replyContent" type="textarea" :rows="3" :disabled="busy || Boolean(actionPending)" placeholder="填写已采取的措施或当前进展，最多 5000 个字符，用户可见" />
            <el-button native-type="submit" :disabled="busy || Boolean(actionPending) || !validContent(replyContent)" type="primary">发送回复</el-button>
          </form>
          <form class="handling-form" @submit.prevent="handleAction('completed')">
            <label for="ticket-resolution" class="field-label">完成处理结果（必填）</label>
            <el-input id="ticket-resolution" v-model="resolution" type="textarea" :rows="3" :disabled="busy || Boolean(actionPending)" placeholder="说明最终处理结果，最多 5000 个字符，提交后工单将完成" />
            <el-button native-type="submit" :disabled="busy || Boolean(actionPending) || !validContent(resolution)" type="success">保存结果并完成</el-button>
          </form>
        </template>
      </div>
      <section aria-label="处理记录" class="ticket-context">
        <h3>处理记录</h3>
        <p v-if="!detail.records.length" class="hint">暂无处理记录。旧版工单的历史操作不会补造。</p>
        <ol v-else class="record-list">
          <li v-for="record in detail.records" :key="record.id">
            <p><strong>{{ record.actor_name }}</strong> · {{ actionLabels[record.action] }} · {{ labels[record.status] }}</p>
            <time :datetime="record.created_at">{{ recordTime(record.created_at) }}</time>
            <p v-if="record.content" class="ticket-text">{{ record.content }}</p>
          </li>
        </ol>
      </section>
      <div v-if="detail.conversation_id" class="ticket-context">
        <h3>建单时的会话上下文</h3>
        <p v-if="!detail.conversation_snapshot.length" class="hint">该会话在建单时没有消息。</p>
        <article v-for="turn in detail.conversation_snapshot" :key="turn.id">
          <p v-if="turn.has_conflict" class="hint">这轮回答的知识资料存在冲突，请人工核实。</p>
          <p class="ticket-text"><strong>用户</strong> {{ turn.question }}</p>
          <p class="ticket-text"><strong>智能客服</strong> {{ turn.answer }}</p>
          <blockquote v-for="source in turn.sources" :key="source.citation" class="ticket-text">
            {{ source.filename }} · 片段 {{ source.position }}<br />{{ source.text }}
          </blockquote>
        </article>
      </div>
    </section>
  </main>
</template>

<style scoped>
.ticket-section { margin-top: 16px; }
.ticket-section h2 { overflow-wrap: anywhere; }
.ticket-section .field-label { margin-top: 14px; }
.filter-label { margin-right: 10px; font-size: 14px; }
select { margin-top: 16px; padding: 7px 10px; border: 1px solid #b6c9ce; border-radius: 5px; background: white; color: #172b36; }
.ticket-list { list-style: none; padding: 0; margin: 12px 0 0; }
.ticket-list li { display: grid; grid-template-columns: minmax(0, 1fr) auto auto; gap: 12px; align-items: center; padding: 13px 0; border-top: 1px solid #dce5e7; }
.ticket-list strong { overflow-wrap: anywhere; }
.ticket-list .hint { margin: 5px 0 0; }
.ticket-status { padding: 4px 8px; border-radius: 5px; background: #edf2f4; color: #506371; font-size: 13px; }
.ticket-status[data-status='processing'] { background: #fff3d5; color: #77530b; }
.ticket-status[data-status='completed'] { background: #eaf6f1; color: #14574e; }
.ticket-text { white-space: pre-wrap; overflow-wrap: anywhere; line-height: 1.7; }
.ticket-context { margin-top: 20px; padding-top: 12px; border-top: 1px solid #dce5e7; }
.ticket-context article { padding: 0 12px; border: 1px solid #dce5e7; border-radius: 8px; margin-top: 12px; }
.ticket-context blockquote { margin: 9px 0; color: #506371; font-size: 13px; }
.handling-form { margin-top: 18px; }
.handling-form .el-button { margin-top: 10px; }
.resolution { padding: 12px 16px; background: #eaf6f1; border-radius: 8px; }
.record-list { padding-left: 22px; }
.record-list li { padding: 8px 0; border-bottom: 1px solid #dce5e7; }
.record-list time { color: #506371; font-size: 13px; }
@media (max-width: 700px) { .ticket-list li { grid-template-columns: minmax(0, 1fr) auto; } .ticket-list .el-button { grid-column: 1 / -1; justify-self: start; } }
</style>
