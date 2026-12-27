// Page switching and the history, analytics, alerts, reports and settings views.
const esc = v => String(v).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const when = ts => new Date(ts * 1000).toLocaleString();
const table = (head, rows, empty = 'Nothing recorded yet.') => rows.length
  ? `<table><tr>${head.map(h => `<th>${h}</th>`).join('')}</tr>${rows.join('')}</table>` : `<p class="muted">${empty}</p>`;
const eventRow = e => `<tr><td>${when(e.ts)}</td><td>${esc(e.event)}</td><td class="${esc(e.severity)}">${esc(e.severity)}</td></tr>`;
const downloads = id => `<a class="btn small" href="/api/sessions/${id}/report.pdf">PDF</a> <a class="btn small" href="/api/sessions/${id}/report.csv">CSV</a>`;
let view = 'dashboard', range = 'daily', severity = '';

function drawLive() {
  document.querySelectorAll('canvas[data-live]').forEach(c =>
    drawChart(c, Live.history.map(s => s[c.dataset.live]), {max: c.dataset.max ? +c.dataset.max : undefined}));
  $('#recent').innerHTML = table(['Time', 'Event', 'Severity'], Live.events.slice(-8).reverse().map(eventRow),
    'No events in this session.');
}

async function loadHistory() {
  const rows = await api('/api/sessions');
  $('#historyTable').innerHTML = table(['Started', 'Ended', 'Driver', 'Duration', 'Alerts', 'Highest risk', ''],
    rows.map(s => `<tr class="${s.max_level}"><td>${when(s.start)}</td><td>${s.end ? when(s.end) : '—'}</td><td>${esc(s.driver_id)}</td>
      <td>${clockText(s.duration)}</td><td>${s.alerts}</td><td class="level">${s.max_level}</td>
      <td><button class="small" data-open="${s.id}">Summary</button> <button class="small" data-del="${s.id}">Delete</button></td></tr>`));
}

async function openSession(id) {
  const {session: s, events, samples} = await api('/api/sessions/' + id);
  const d = $('#detail'); d.hidden = false;
  d.innerHTML = `<h3>Session ${s.id}: ${esc(s.driver_id)}, ${when(s.start)}</h3>
    <p>${clockText(s.duration)} monitored, ${s.alerts} drowsiness alerts, ${s.yawns} yawns, average score ${s.avg_score.toFixed(1)},
    peak PERCLOS ${s.max_perclos.toFixed(1)}%, longest eye closure ${s.longest_closure.toFixed(1)} s.</p>
    <figure><figcaption>Drowsiness score</figcaption><canvas></canvas></figure>
    <p>${downloads(s.id)}</p>` + table(['Time', 'Event', 'Severity'], events.map(eventRow), 'No events.');
  drawChart(d.querySelector('canvas'), samples.map(x => x.score), {max: 100});
  d.scrollIntoView({behavior: 'smooth'});
}

function weekly(days) {
  const weeks = {};
  for (const d of days) {
    const date = new Date(d.day + 'T12:00'); date.setDate(date.getDate() - (date.getDay() + 6) % 7);
    const key = date.toLocaleDateString('en-CA');
    const w = weeks[key] ||= {day: key, duration: 0, alerts: 0, yawns: 0, weighted: 0, perclos: 0};
    w.duration += d.duration; w.alerts += d.alerts; w.yawns += d.yawns;
    w.weighted += d.avg_score * d.duration; w.perclos = Math.max(w.perclos, d.perclos);
  }
  return Object.values(weeks).map(w => ({...w, avg_score: w.duration ? w.weighted / w.duration : 0}));
}

async function loadAnalytics() {
  const {total, daily} = await api('/api/analytics');
  $('#totals').innerHTML = [['Sessions', total.sessions], ['Total monitoring', clockText(total.duration)],
    ['Drowsiness alerts', total.alerts], ['Average risk score', total.avg_score.toFixed(1)]]
    .map(([k, v]) => `<div class="card"><b>${v}</b><small>${k}</small></div>`).join('');
  const data = range === 'daily' ? daily.slice(-14) : weekly(daily);
  const labels = data.map(d => d.day.slice(5));
  for (const [id, fn] of [['#chAlerts', d => d.alerts], ['#chMinutes', d => d.duration / 60],
      ['#chScore', d => d.avg_score], ['#chPerclos', d => d.perclos], ['#chYawns', d => d.yawns]])
    drawChart($(id), data.map(fn), {labels, bars: true});
}

async function loadAlerts() {
  const events = (await api('/api/events')).filter(e => !severity || e.severity === severity);
  $('#alertTable').innerHTML = table(['Time', 'Event', 'Severity'], events.map(eventRow));
}

async function loadReports() {
  const [{total}, rows] = await Promise.all([api('/api/analytics'), api('/api/sessions')]);
  $('#performance').innerHTML = [['Sessions analysed', total.sessions], ['Face visible', total.face_pct.toFixed(1) + '%'],
    ['Average processing time per frame', total.avg_ms.toFixed(1) + ' ms'], ['Drowsiness alerts', total.alerts], ['Yawns', total.yawns]]
    .map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`).join('');
  $('#reportTable').innerHTML = table(['Session', 'Started', 'Driver', 'Download'],
    rows.map(s => `<tr><td>${s.id}</td><td>${when(s.start)}</td><td>${esc(s.driver_id)}</td><td>${downloads(s.id)}</td></tr>`));
}

function fillSettings() {
  for (const el of $('#settings').elements) {
    if (!el.name) continue;
    el.type === 'checkbox' ? el.checked = Live.settings[el.name] : el.value = Live.settings[el.name];
  }
}

function show() {
  view = location.hash.slice(1) || 'dashboard';
  if (!document.querySelector(`nav a[href="#${view}"]`)) view = 'dashboard';
  document.querySelectorAll('section[data-view]').forEach(s => s.hidden = !s.dataset.view.split(' ').includes(view));
  document.querySelectorAll('nav a').forEach(a => a.classList.toggle('on', a.hash === '#' + view));
  const loaders = {history: loadHistory, analytics: loadAnalytics, alerts: loadAlerts, reports: loadReports,
    settings: async () => { fillSettings(); await Live.listCameras(); }};
  loaders[view]?.().catch(e => Live.banner(e.message));
  drawLive();
  window.scrollTo(0, 0);
}

document.addEventListener('click', async e => {
  const d = e.target.dataset;
  const pick = (attr) => { e.target.parentNode.querySelectorAll('button').forEach(b => b.classList.toggle('on', b === e.target)); };
  if (d.range) { range = d.range; pick(); loadAnalytics(); }
  if (d.sev !== undefined) { severity = d.sev; pick(); loadAlerts(); }
  if (d.open) openSession(d.open);
  if (d.del && confirm('Delete this session and its events?')) {
    await api('/api/sessions/' + d.del, {method: 'DELETE'}).catch(x => alert(x.status === 409 ? 'Stop monitoring first.' : x.message));
    $('#detail').hidden = true; loadHistory();
  }
});

$('#settings').onsubmit = async e => {
  e.preventDefault();
  const data = {};
  for (const el of e.target.elements) if (el.name) data[el.name] = el.type === 'checkbox' ? el.checked : el.value;
  Live.settings = await api('/api/settings', {method: 'POST', body: JSON.stringify(data), headers: {'Content-Type': 'application/json'}});
  fillSettings(); $('#saved').textContent = 'Saved.';
  setTimeout(() => $('#saved').textContent = '', 2000);
};

async function checkStatus() {
  const pill = $('#system');
  try {
    const s = await api('/api/status');
    pill.textContent = s.model_loaded ? (Live.session ? 'Monitoring' : 'System ready') : 'Model missing';
    pill.className = 'pill ' + (s.model_loaded ? 'ok' : 'bad');
    $('#hModel').textContent = s.model_loaded ? (s.eye_model ? 'Loaded + your eye model' : 'Loaded') : 'Not loaded';
  } catch {
    pill.textContent = 'Server offline'; pill.className = 'pill bad';
  }
}

window.addEventListener('hashchange', show);
document.addEventListener('live', drawLive);
(async () => {
  Live.settings = await api('/api/settings');
  await Live.listCameras().catch(() => {});
  show(); checkStatus(); setInterval(checkStatus, 5000);
})();
