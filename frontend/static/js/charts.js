// Small offline chart drawing, so the app works without an internet connection.
function drawChart(canvas, values, {labels = [], bars = false, max} = {}) {
  const ratio = window.devicePixelRatio || 1, w = canvas.clientWidth, h = canvas.clientHeight;
  if (!w) return;                       // hidden page
  canvas.width = w * ratio; canvas.height = h * ratio;
  const g = canvas.getContext('2d');
  g.scale(ratio, ratio);
  g.font = '11px system-ui'; g.fillStyle = '#8c9bad'; g.strokeStyle = '#263141';
  if (!values.length) { g.fillText('No data yet', w / 2 - 30, h / 2); return; }
  const top = max ?? Math.max(1, ...values) * 1.1, low = Math.min(0, ...values);
  const left = 34, bottom = labels.length ? 18 : 6, plotW = w - left - 4, plotH = h - bottom - 8;
  const y = v => 8 + plotH - (v - low) / (top - low) * plotH;
  for (const f of [0, .5, 1]) {
    const v = low + (top - low) * f;
    g.beginPath(); g.moveTo(left, y(v)); g.lineTo(w, y(v)); g.stroke();
    g.fillText(Math.round(v * 10) / 10, 2, y(v) + 4);
  }
  g.fillStyle = g.strokeStyle = '#4cc9f0';
  if (bars) {
    const step = plotW / values.length;
    values.forEach((v, i) => g.fillRect(left + i * step + step * .15, y(v), Math.min(step * .7, 60), y(low) - y(v)));
    g.fillStyle = '#8c9bad';
    const every = Math.ceil(values.length / Math.max(1, Math.floor(plotW / 60)));
    labels.forEach((t, i) => { if (i % every === 0) g.fillText(t, left + i * step + step * .15, h - 4); });
  } else {
    g.lineWidth = 2; g.beginPath();
    values.forEach((v, i) => {
      const x = left + (values.length < 2 ? 0 : i * plotW / (values.length - 1));
      i ? g.lineTo(x, y(v)) : g.moveTo(x, y(v));
    });
    g.stroke();
  }
}
