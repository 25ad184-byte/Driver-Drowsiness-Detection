// Camera capture, frame upload, overlay, alarm and live readouts.
const $ = s => document.querySelector(s);
const api = async (url, options = {}) => {
  options.headers = {'X-DriveSafe': '1', ...(options.headers || {})};
  const res = await fetch(url, options);
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw Object.assign(new Error(body.error || `Request failed (${res.status})`), {status: res.status});
  }
  return res.json();
};
const clockText = s => (s >= 3600 ? Math.floor(s / 3600) + ':' : '') +
  String(Math.floor(s / 60) % 60).padStart(2, '0') + ':' + String(Math.floor(s % 60)).padStart(2, '0');

const Live = {
  settings: {}, session: null, stream: null, timer: null, audio: null, alarmTimer: null,
  history: [], events: [], lastSample: 0, failures: 0, starting: false,

  banner(text) { $('#banner').textContent = text; $('#banner').hidden = !text; },

  initAudio() {                          // browsers only allow sound after a click
    this.audio ||= new (window.AudioContext || window.webkitAudioContext)();
    this.audio.resume();
  },
  tone(freq, seconds, delay = 0) {
    if (!this.audio || !this.settings.sound_enabled) return;
    const osc = this.audio.createOscillator(), gain = this.audio.createGain();
    const at = this.audio.currentTime + delay;
    osc.type = 'square'; osc.frequency.value = freq;
    gain.gain.value = 0.5 * this.settings.volume;
    osc.connect(gain).connect(this.audio.destination);
    osc.start(at); osc.stop(at + seconds);
  },
  alarm(on) {
    if (on && !this.alarmTimer) {
      const ring = () => { this.tone(950, .22); this.tone(700, .22, .25); };
      ring(); this.alarmTimer = setInterval(ring, 550);
    } else if (!on && this.alarmTimer) {
      clearInterval(this.alarmTimer); this.alarmTimer = null;
    }
  },

  // Opens the chosen camera; falls back to any camera if that one fails.
  async openCamera() {
    if (!navigator.mediaDevices?.getUserMedia)
      throw new Error('This window cannot use the camera. Open http://127.0.0.1:5000 in Chrome or Edge (not the VS Code preview).');
    const video = {width: {ideal: 640}, height: {ideal: 480}};
    if (this.settings.camera_id) video.deviceId = {exact: this.settings.camera_id};
    try {
      return await navigator.mediaDevices.getUserMedia({video});
    } catch (e) {
      if (e.name === 'NotAllowedError') throw e;
      return navigator.mediaDevices.getUserMedia({video: true});
    }
  },

  async listCameras() {
    if (!navigator.mediaDevices?.enumerateDevices) return;
    const cams = (await navigator.mediaDevices.enumerateDevices()).filter(d => d.kind === 'videoinput' && d.deviceId);
    const current = this.stream?.getVideoTracks()[0].getSettings().deviceId || this.settings.camera_id;
    for (const select of document.querySelectorAll('select.cameras')) {
      select.replaceChildren(new Option('Default camera', ''),
        ...cams.map((c, i) => new Option(c.label || 'Camera ' + (i + 1), c.deviceId)));
      select.value = cams.some(c => c.deviceId === current) ? current : '';
    }
  },

  async start() {
    if (this.session || this.starting) return;
    this.starting = true; $('#start').disabled = true; this.banner(''); this.initAudio();
    try {
      this.stream = await this.openCamera();
      const track = this.stream.getVideoTracks()[0];
      $('#video').srcObject = this.stream;
      await $('#video').play();
      $('#placeholder').hidden = true; $('#stop').disabled = false;
      $('#hCamera').textContent = 'Connected: ' + track.label;
      track.onended = () => { this.stop(); this.banner('The camera was disconnected.'); };
      await this.listCameras();
      this.session = (await api('/api/session/start', {method: 'POST'})).session_id;
      this.history = []; this.events = []; this.failures = 0; this.darkFrames = 0;
      document.dispatchEvent(new Event('live'));
      this.loop();
    } catch (e) {
      if (this.stream && e.status === 503) {      // camera is fine, detection is not: keep the preview
        this.banner('The camera works, but detection is OFF: ' + e.message);
        $('#stateName').textContent = 'PREVIEW ONLY';
        $('#stateText').textContent = 'Drowsiness is NOT being monitored.';
      } else {
        this.release();
        const why = {NotAllowedError: 'Camera permission was denied. Click the camera or lock icon in the address bar, choose Allow, and reload. On Windows also check Settings > Privacy & security > Camera.',
          NotFoundError: 'No camera was found.',
          NotReadableError: 'The camera could not be opened. Close Zoom, Teams, the Camera app and other tabs, then try again.'}[e.name];
        this.banner(why ? `${why} (${e.name})` : e.message);
      }
    } finally { this.starting = false; }
  },

  release() {
    clearTimeout(this.timer); this.alarm(false);
    this.stream?.getTracks().forEach(t => t.stop());
    this.stream = null; this.session = null;
    $('#video').srcObject = null; $('#placeholder').hidden = false;
    $('#start').disabled = false; $('#stop').disabled = true;
    $('#hCamera').textContent = 'Not connected';
    const o = $('#overlay'); o.getContext('2d').clearRect(0, 0, o.width, o.height);
    $('#state').className = 'state idle';
    $('#stateName').textContent = 'NOT MONITORING';
    $('#stateText').textContent = 'Click Start Monitoring to begin.';
  },

  async stop() {
    const id = this.session;
    this.release();
    if (id) await api(`/api/session/${id}/stop`, {method: 'POST'}).catch(() => {});
    document.dispatchEvent(new Event('live'));
  },

  grab() {
    const v = $('#video'), c = this.capture ||= document.createElement('canvas');
    c.width = 480; c.height = Math.round(480 * (v.videoHeight || 3) / (v.videoWidth || 4));
    const g = c.getContext('2d');
    g.drawImage(v, 0, 0, c.width, c.height);
    const pixels = g.getImageData(0, 0, c.width, c.height).data;
    let sum = 0, n = 0;
    for (let i = 0; i < pixels.length; i += 4000) { sum += pixels[i] + pixels[i + 1] + pixels[i + 2]; n++; }
    this.darkFrames = sum / (3 * n) < 8 ? (this.darkFrames || 0) + 1 : 0;
    return new Promise(done => c.toBlob(done, 'image/jpeg', .8));
  },

  async loop() {
    const id = this.session, began = performance.now();
    if (!id) return;
    try {
      const body = await this.grab();
      const state = await api(`/api/session/${id}/frame`, {
        method: 'POST', body, headers: {'Content-Type': 'image/jpeg'}, signal: AbortSignal.timeout(5000)});
      if (this.session !== id) return;
      this.failures = 0; this.banner(this.darkFrames > 15 ? 'The camera picture is black. Open the lens cover, check the camera key on your laptop, or choose another camera.'
        : state.low_light ? 'Low light: add light on your face for reliable detection.'
        : !state.face ? 'No face visible. Sit facing the camera.' : '');
      this.render(state);
    } catch (e) {
      if (this.session !== id) return;
      if (e.status === 409) { this.release(); this.banner('This session was ended, possibly from another tab.'); return; }
      if (++this.failures >= 3) {      // never fail silently: the driver must know
        this.banner('DETECTION IS NOT RUNNING: ' + e.message);
        this.alarm(false); this.tone(400, .6);
        $('#state').className = 'state WARNING';
        $('#stateName').textContent = 'NOT DETECTING';
        $('#stateText').textContent = 'Check that main.py is still running.';
      }
    }
    const wait = 1000 / (this.settings.fps || 10) - (performance.now() - began);
    this.timer = setTimeout(() => this.loop(), Math.max(this.failures ? 1000 : 0, wait));
  },

  overlay(s) {
    const o = $('#overlay'), v = $('#video');
    o.width = v.videoWidth; o.height = v.videoHeight;
    const g = o.getContext('2d');
    if (!s.box) return;
    const color = {SAFE: '#3ddc97', WARNING: '#ffc145', DROWSY: '#ff5d5d'}[s.status];
    g.strokeStyle = color; g.lineWidth = 3;
    g.strokeRect(s.box[0] * o.width, s.box[1] * o.height, s.box[2] * o.width, s.box[3] * o.height);
    g.lineWidth = 2;
    for (const [shape, c] of [[s.eyes[0], s.eye_state === 'CLOSED' ? '#ff5d5d' : '#4cc9f0'],
                              [s.eyes[1], s.eye_state === 'CLOSED' ? '#ff5d5d' : '#4cc9f0'],
                              [s.mouth, s.yawning ? '#ffc145' : '#4cc9f0']]) {
      g.strokeStyle = c; g.beginPath();
      shape.forEach(([x, y], i) => i ? g.lineTo(x * o.width, y * o.height) : g.moveTo(x * o.width, y * o.height));
      g.closePath(); g.stroke();
    }
  },

  render(s) {
    this.overlay(s);
    this.alarm(s.alarm);
    if (this.settings.yawn_sound && !s.alarm && s.events.some(e => e.event === 'Yawning detected')) this.tone(520, .15);
    $('#state').className = 'state ' + s.status;
    $('#stateName').textContent = s.status;
    $('#stateText').textContent = s.status === 'DROWSY' ? 'Pull over safely and rest.'
      : s.status === 'WARNING' ? 'Fatigue indicators detected. Consider a break.'
      : !s.face ? 'Waiting for your face.' : 'No sustained drowsiness indicators.';
    const set = (id, v) => $(id).textContent = v;
    set('#cEye', s.eye_state); set('#cRisk', s.risk); set('#cAlerts', s.alerts); set('#cTime', clockText(s.duration));
    set('#dFace', s.face ? 'Detected' : 'Not visible');
    set('#dScore', s.score + ' / 100'); $('#scoreBar').style.width = s.score + '%';
    $('#scoreBar').style.background = {SAFE: 'var(--safe)', WARNING: 'var(--warn)', DROWSY: 'var(--bad)'}[s.status];
    set('#dClosure', s.closure.toFixed(1) + ' s');
    set('#dYawn', s.yawning ? 'Wide open / yawning' : 'Normal');
    set('#dHead', s.pitch > 15 ? 'Dropped forward' : Math.abs(s.yaw) > 35 ? 'Turned away' : 'Upright');
    set('#dConf', Math.round(s.confidence * 100) + '%');
    set('#dCal', s.calibrated ? 'Personal baseline set' : 'Calibrating: look ahead, eyes open');
    set('#hMs', s.processing_ms + ' ms');
    set('#aPerclos', s.perclos + '%'); set('#aBlink', s.blink_rate);
    set('#aLongest', s.longest_closure.toFixed(1) + ' s'); set('#aYawns', s.yawns);
    set('#pose', `Head drop ${s.pitch}°, turn ${s.yaw}°`);
    const f = s.forecast;
    set('#forecast', f.in_60s === null ? 'Collecting data (about 20 seconds)…'
      : `Trend: ${f.trend}. Slow-fatigue level in one minute: about ${f.in_60s}/100.` +
        (f.eta_seconds ? ` At this rate it reaches the drowsy level in about ${f.eta_seconds} s.` : ''));
    const names = {closure: 'Current eye closure', perclos: 'PERCLOS', yawn: 'Yawning', nod: 'Head nodding', blink: 'Long blinks'};
    $('#evidence').innerHTML = Object.entries(s.evidence).map(([k, v]) =>
      `<p>${names[k]} <span class="muted">${Math.round(v * 100)}%</span></p><div class="meter"><i style="width:${v * 100}%"></i></div>`).join('');
    if (performance.now() - this.lastSample >= 1000) {
      this.lastSample = performance.now();
      this.history.push({...s, level: ['SAFE', 'WARNING', 'DROWSY'].indexOf(s.status)});
      if (this.history.length > 120) this.history.shift();
    }
    this.events.push(...s.events);
    document.dispatchEvent(new Event('live'));
  },
};
$('#cameraPick').onchange = async e => {
  Live.settings.camera_id = e.target.value;
  await api('/api/settings', {method: 'POST', body: JSON.stringify({camera_id: e.target.value}),
    headers: {'Content-Type': 'application/json'}}).catch(x => Live.banner(x.message));
  if (Live.stream) { await Live.stop(); Live.start(); }
};
navigator.mediaDevices?.addEventListener?.('devicechange', () => Live.listCameras());
$('#start').onclick = () => Live.start();
$('#stop').onclick = () => Live.stop();
$('#testAlarm').onclick = () => {
  Live.initAudio();
  if (!Live.settings.sound_enabled) return Live.banner('Alarm sound is turned off in Settings.');
  Live.alarm(true); setTimeout(() => { if (!Live.session) Live.alarm(false); }, 1500);
};
window.addEventListener('pagehide', () => {
  if (Live.session) fetch(`/api/session/${Live.session}/stop`, {method: 'POST', keepalive: true, headers: {'X-DriveSafe': '1'}});
});
window.addEventListener('pageshow', e => { if (e.persisted) Live.release(); });
document.addEventListener('visibilitychange', () => {
  if (document.hidden && Live.session) Live.banner('Keep this tab visible: browsers slow down hidden tabs and detection becomes unreliable.');
});
