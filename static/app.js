const questionEl = document.getElementById('question');
const optionsEl = document.getElementById('options');
const agentsCountEl = document.getElementById('agentsCount');
const modelEl = document.getElementById('model');
const shuffleOptionsEl = document.getElementById('shuffleOptions');
const diversifyEl = document.getElementById('diversify');
const useMockEl = document.getElementById('useMock');
const startButton = document.getElementById('startButton');
const preset10Button = document.getElementById('preset10Button');
const preset100Button = document.getElementById('preset100Button');
const normalizeButton = document.getElementById('normalizeButton');
const resetPerspectivesButton = document.getElementById('resetPerspectivesButton');
const disableZeroButton = document.getElementById('disableZeroButton');
const perspectivesList = document.getElementById('perspectivesList');
const messageEl = document.getElementById('message');
const runPanel = document.getElementById('runPanel');
const agentsPanel = document.getElementById('agentsPanel');
const statusLine = document.getElementById('statusLine');
const summaryEl = document.getElementById('summary');
const chartEl = document.getElementById('chart');
const agentsTable = document.getElementById('agentsTable');
const exportLink = document.getElementById('exportLink');

let currentRunId = null;
let pollTimer = null;
let settingsCache = null;
let perspectiveConfigs = [];
startButton.disabled = true;

function setMessage(text, isError = false) {
  messageEl.textContent = text || '';
  messageEl.style.color = isError ? '#ef4444' : '#94a3b8';
}

function escapeHtml(value) {
  return String(value ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#039;');
}

function formatApiError(error, fallback) {
  const detail = error?.detail ?? error?.message ?? fallback;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) {
    return detail.map(item => {
      const loc = Array.isArray(item.loc) ? item.loc.filter(x => x !== 'body').join('.') : '';
      const msg = item.msg || JSON.stringify(item);
      return loc ? `${loc}: ${msg}` : msg;
    }).join('; ');
  }
  if (typeof detail === 'object' && detail !== null) return JSON.stringify(detail);
  return String(detail || fallback);
}

async function fetchJson(url, options = {}) {
  const response = await fetch(url, options);
  if (!response.ok) {
    let detail = `${response.status} ${response.statusText}`;
    try {
      const error = await response.json();
      detail = formatApiError(error, detail);
    } catch (_) {
      // Ignore non-JSON errors.
    }
    throw new Error(detail);
  }
  return response.json();
}

function parseNumber(value, fallback, minValue, maxValue) {
  const normalized = String(value ?? '').trim().replace(',', '.');
  const parsed = Number(normalized);
  let result = Number.isFinite(parsed) ? parsed : fallback;
  if (typeof minValue === 'number') result = Math.max(minValue, result);
  if (typeof maxValue === 'number') result = Math.min(maxValue, result);
  return result;
}

function parseInteger(value, fallback, minValue, maxValue) {
  const parsed = Math.floor(parseNumber(value, fallback, minValue, maxValue));
  return parsed;
}

function cloneDefaultPerspectives(totalAgents = 10) {
  const source = settingsCache?.perspectives || [];
  const configs = source.map(item => ({
    key: item.key,
    title: item.title,
    tone: item.tone,
    instruction: item.instruction,
    temperature: Number(item.temperature),
    top_p: Number(item.top_p),
    agents_count: 0,
    enabled: Boolean(item.enabled ?? true),
  }));
  distributeAgents(configs, totalAgents);
  return configs;
}

function enabledConfigs(configs = perspectiveConfigs) {
  return configs.filter(item => item.enabled);
}

function distributeAgents(configs, totalAgents) {
  const enabled = enabledConfigs(configs);
  if (!enabled.length) return;
  const base = Math.floor(totalAgents / enabled.length);
  let rest = totalAgents % enabled.length;
  for (const item of configs) {
    if (!item.enabled) {
      item.agents_count = 0;
      continue;
    }
    item.agents_count = base + (rest > 0 ? 1 : 0);
    if (rest > 0) rest -= 1;
  }
}

function totalAgentsFromPerspectives() {
  return perspectiveConfigs
    .filter(item => item.enabled)
    .reduce((sum, item) => sum + Number(item.agents_count || 0), 0);
}

function syncAgentTotalFromPerspectives() {
  const total = totalAgentsFromPerspectives();
  if (total > 0) agentsCountEl.value = String(total);
}

function updatePerspective(index, field, value) {
  const item = perspectiveConfigs[index];
  if (!item) return;
  if (field === 'enabled') item.enabled = Boolean(value);
  else if (field === 'agents_count') item.agents_count = parseInteger(value, 0, 0, 200);
  else if (field === 'temperature') item.temperature = parseNumber(value, item.temperature ?? 0.4, 0, 2);
  else if (field === 'top_p') item.top_p = parseNumber(value, item.top_p ?? 0.85, 0.01, 1);
  else item[field] = String(value ?? '');
  if (field === 'enabled' && !item.enabled) item.agents_count = 0;
  syncAgentTotalFromPerspectives();
  renderPerspectives();
}

function renderPerspectives() {
  perspectivesList.innerHTML = '';
  perspectiveConfigs.forEach((item, index) => {
    const card = document.createElement('div');
    card.className = `perspectiveCard${item.enabled ? '' : ' disabledPerspective'}`;
    card.innerHTML = `
      <div class="perspectiveHead">
        <label class="inlineCheck"><input type="checkbox" data-field="enabled" ${item.enabled ? 'checked' : ''} /> Вкл</label>
        <strong>${escapeHtml(item.title)}</strong>
        <code>${escapeHtml(item.key)}</code>
      </div>
      <div class="perspectiveGrid">
        <label>Агентов<input type="number" min="0" max="200" data-field="agents_count" value="${escapeHtml(item.agents_count)}" /></label>
        <label>Temperature<input type="number" min="0" max="2" step="0.05" data-field="temperature" value="${escapeHtml(item.temperature)}" /></label>
        <label>Top P<input type="number" min="0.01" max="1" step="0.05" data-field="top_p" value="${escapeHtml(item.top_p)}" /></label>
      </div>
      <label>Тональность<input type="text" data-field="tone" value="${escapeHtml(item.tone)}" /></label>
      <label>Инструкция<textarea rows="2" data-field="instruction">${escapeHtml(item.instruction)}</textarea></label>
    `;
    card.querySelectorAll('input, textarea').forEach(control => {
      control.addEventListener('change', event => {
        const field = event.target.dataset.field;
        const value = event.target.type === 'checkbox' ? event.target.checked : event.target.value;
        updatePerspective(index, field, value);
      });
    });
    perspectivesList.appendChild(card);
  });
}

function applyPreset(totalAgents) {
  const max = Number(settingsCache?.max_agents_count || 120);
  const safeTotal = Math.max(1, Math.min(max, Number(totalAgents)));
  agentsCountEl.value = String(safeTotal);
  if (!perspectiveConfigs.length) perspectiveConfigs = cloneDefaultPerspectives(safeTotal);
  distributeAgents(perspectiveConfigs, safeTotal);
  syncAgentTotalFromPerspectives();
  renderPerspectives();
  setMessage(`Выбран пресет: ${safeTotal} агентов.`);
}

async function loadSettings() {
  const settings = await fetchJson('/api/settings');
  settingsCache = settings;
  questionEl.value = 'Когда появится AGI?';
  optionsEl.value = ['2027-2029', '2030-2035', '2035-2040'].join('\n');
  agentsCountEl.value = settings.default_agents_count || 10;
  startButton.disabled = false;
  agentsCountEl.max = settings.max_agents_count || 120;
  useMockEl.checked = Boolean(settings.use_mock_default);

  modelEl.innerHTML = '';
  for (const model of settings.available_models) {
    const option = document.createElement('option');
    option.value = model;
    option.textContent = settings.model_labels[model] ? `${settings.model_labels[model]} (${model})` : model;
    if (model === settings.default_model) option.selected = true;
    modelEl.appendChild(option);
  }

  perspectiveConfigs = cloneDefaultPerspectives(Number(agentsCountEl.value || 10));
  syncAgentTotalFromPerspectives();
  renderPerspectives();
}

function getOptions() {
  return optionsEl.value
    .split('\n')
    .map(item => item.trim())
    .filter(Boolean);
}

function collectPerspectiveConfigs() {
  return perspectiveConfigs.map(item => ({
    key: item.key,
    title: item.title,
    tone: item.tone,
    instruction: item.instruction,
    temperature: parseNumber(item.temperature, 0.4, 0, 2),
    top_p: parseNumber(item.top_p, 0.85, 0.01, 1),
    agents_count: parseInteger(item.agents_count, 0, 0, 200),
    enabled: Boolean(item.enabled),
  }));
}

async function startRun() {
  syncAgentTotalFromPerspectives();
  const payload = {
    question: questionEl.value.trim(),
    options: getOptions(),
    agents_count: parseInteger(agentsCountEl.value, 10, 1, Number(settingsCache?.max_agents_count || 120)),
    model: String(modelEl.value || settingsCache?.default_model || '').trim(),
    use_mock: useMockEl.checked,
    shuffle_options: shuffleOptionsEl.checked,
    diversify_perspectives: diversifyEl.checked,
    perspectives: diversifyEl.checked ? collectPerspectiveConfigs() : [],
  };

  if (!payload.model) {
    setMessage('Не выбрана модель. Проверь .env: OPENCODE_MODEL и CROWD_AVAILABLE_MODELS.', true);
    startButton.disabled = false;
    return;
  }

  if (!payload.question) {
    setMessage('Заполни вопрос.', true);
    return;
  }
  if (payload.options.length < 2) {
    setMessage('Нужно минимум два варианта ответа.', true);
    return;
  }
  if (payload.diversify_perspectives) {
    const totalFromPerspectives = payload.perspectives
      .filter(item => item.enabled)
      .reduce((sum, item) => sum + item.agents_count, 0);
    if (totalFromPerspectives < 1) {
      setMessage('Включи хотя бы одну тональность с количеством агентов больше 0.', true);
      startButton.disabled = false;
      return;
    }
    payload.agents_count = totalFromPerspectives;
  }

  if (payload.agents_count < 1) {
    setMessage('Нужно минимум 1 агент.', true);
    return;
  }

  startButton.disabled = true;
  setMessage('Запуск агентов...');
  runPanel.hidden = false;
  agentsPanel.hidden = false;
  summaryEl.innerHTML = '';
  chartEl.innerHTML = '';
  agentsTable.innerHTML = '';

  try {
    const run = await fetchJson('/api/runs', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    currentRunId = run.run_id;
    exportLink.hidden = true;
    renderRun(run);
    schedulePoll();
  } catch (error) {
    setMessage(`Ошибка запуска: ${error.message}`, true);
    startButton.disabled = false;
  }
}

function schedulePoll() {
  if (pollTimer) clearTimeout(pollTimer);
  pollTimer = setTimeout(pollRun, 1000);
}

async function pollRun() {
  if (!currentRunId) return;
  try {
    const run = await fetchJson(`/api/runs/${currentRunId}`);
    renderRun(run);
    if (run.status === 'running' || run.status === 'queued') {
      schedulePoll();
    } else {
      startButton.disabled = false;
      exportLink.href = `/api/runs/${currentRunId}/export`;
      exportLink.hidden = false;
      setMessage('Готово. Можно запускать следующий эксперимент.');
    }
  } catch (error) {
    setMessage(`Ошибка обновления: ${error.message}`, true);
    startButton.disabled = false;
  }
}

function renderRun(run) {
  const progress = run.progress || {};
  const finished = progress.finished || 0;
  const failed = progress.failed || 0;
  const running = progress.running || 0;
  const queued = progress.queued || 0;

  statusLine.textContent = `Run ${run.run_id}: ${run.status}. Finished: ${finished}, running: ${running}, queued: ${queued}, failed: ${failed}.`;

  const winner = run.winner || 'нет единственного победителя';
  const weightedWinner = run.weighted_winner || 'нет единственного победителя';
  const disagreement = run.disagreement || 'недостаточно данных';

  summaryEl.innerHTML = `
    <div class="summaryCard">Победитель по голосам<strong>${escapeHtml(winner)}</strong></div>
    <div class="summaryCard">Победитель с учетом уверенности<strong>${escapeHtml(weightedWinner)}</strong></div>
    <div class="summaryCard">Разброс мнений<strong>${escapeHtml(disagreement)}</strong></div>
    <div class="summaryCard">Модель<strong>${escapeHtml(run.model)}</strong></div>
  `;

  renderChart(run.distribution || {}, run.agents_count || 0);
  renderAgents(run.agents || []);
}

function renderChart(distribution, totalAgents) {
  const values = Object.values(distribution);
  const maxValue = Math.max(1, ...values);
  chartEl.innerHTML = '';

  for (const [option, votes] of Object.entries(distribution)) {
    const percentOfMax = Math.round((votes / maxValue) * 100);
    const percentOfTotal = totalAgents > 0 ? Math.round((votes / totalAgents) * 100) : 0;
    const row = document.createElement('div');
    row.className = 'barRow';
    row.innerHTML = `
      <div class="barLabel">${escapeHtml(option)}</div>
      <div class="barTrack"><div class="barFill" style="width:${percentOfMax}%"></div></div>
      <div class="barValue">${votes} / ${totalAgents} · ${percentOfTotal}%</div>
    `;
    chartEl.appendChild(row);
  }
}

function renderAgents(agents) {
  agentsTable.innerHTML = '';
  for (const agent of agents.sort((a, b) => a.index - b.index)) {
    const statusClass = `status-${agent.status}`;
    const row = document.createElement('tr');
    const confidence = typeof agent.confidence === 'number' ? agent.confidence.toFixed(2) : '';
    const temp = typeof agent.temperature === 'number' ? agent.temperature.toFixed(2) : '';
    const topP = typeof agent.top_p === 'number' ? agent.top_p.toFixed(2) : '';
    const reasoning = agent.error || agent.reasoning || '';
    row.innerHTML = `
      <td>${agent.index + 1}</td>
      <td class="${statusClass}">${escapeHtml(agent.status)}</td>
      <td><strong>${escapeHtml(agent.perspective_title)}</strong><div class="mutedSmall">${escapeHtml(agent.perspective_tone || '')}</div></td>
      <td>${escapeHtml(temp)}</td>
      <td>${escapeHtml(topP)}</td>
      <td>${escapeHtml(agent.normalized_choice || '')}</td>
      <td>${escapeHtml(agent.opencode_session_id || '')}</td>
      <td>${escapeHtml(confidence)}</td>
      <td>${escapeHtml(reasoning)}</td>
    `;
    agentsTable.appendChild(row);
  }
}

startButton.addEventListener('click', startRun);
preset10Button.addEventListener('click', () => applyPreset(10));
preset100Button.addEventListener('click', () => applyPreset(100));
normalizeButton.addEventListener('click', () => applyPreset(Number(agentsCountEl.value || 10)));
resetPerspectivesButton.addEventListener('click', () => {
  perspectiveConfigs = cloneDefaultPerspectives(Number(agentsCountEl.value || 10));
  renderPerspectives();
  syncAgentTotalFromPerspectives();
});
disableZeroButton.addEventListener('click', () => {
  perspectiveConfigs.forEach(item => {
    if (Number(item.agents_count || 0) <= 0) item.enabled = false;
  });
  renderPerspectives();
  syncAgentTotalFromPerspectives();
});
agentsCountEl.addEventListener('change', () => applyPreset(Number(agentsCountEl.value || 10)));
document.addEventListener('keydown', event => {
  if (!event.altKey) return;
  if (event.code === 'Digit1') {
    event.preventDefault();
    applyPreset(10);
  }
  if (event.code === 'Digit0') {
    event.preventDefault();
    applyPreset(100);
  }
});

loadSettings().catch(error => setMessage(`Не удалось загрузить настройки: ${error.message}`, true));
