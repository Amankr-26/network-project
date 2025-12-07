// static/main.js
const REFRESH = 8000;
const MAX_SAMPLES = 10;

// history[host] = { ping: [...], http: [...] }
let history = {};

async function fetchStatus() {
  try {
    const r = await fetch('/api/status');
    const json = await r.json();
    updateTable(json);
  } catch (e) {
    console.error("Fetch error", e);
  }
}

function updateTable(data) {
  const tbody = document.querySelector('#hosts-table tbody');
  tbody.innerHTML = '';

  const lastUpdateEl = document.getElementById('last-update');
  if (lastUpdateEl) {
    lastUpdateEl.textContent = 'Last update: ' + new Date().toLocaleTimeString();
  }

  for (const [host, info] of Object.entries(data)) {
    const tr = document.createElement('tr');

    const name = info.name || info.host;
    const status = info.status || 'unknown';

    // Ping (ICMP or fallback)
    const rawPing = info.last_ping_ms === null ? null : Math.round(info.last_ping_ms);
    const pingDisplay = rawPing === null ? '-' : `${rawPing} ms`;

    // Ports summary
    let ports = '-';
    if (info.tcp && Object.keys(info.tcp).length > 0) {
      ports = Object.entries(info.tcp)
        .map(([p, v]) => `${p}:${v.ok ? 'open' : 'closed'}`)
        .join(', ');
    }

    // HTTP status + latency
    let httpDisplay = '-';
    let httpLatencyVal = null;
    if (info.http_status && info.http_status.status) {
      httpLatencyVal = Math.round(info.http_status.latency_ms || 0);
      httpDisplay = `${info.http_status.status} (${httpLatencyVal} ms)`;
    }

    const lastseen = info.last_seen
      ? new Date(info.last_seen * 1000).toLocaleTimeString()
      : '-';

    // status badge class
    let statusClass = 'badge badge-unknown';
    if (status === 'up') statusClass = 'badge badge-up';
    else if (status === 'down') statusClass = 'badge badge-down';

    tr.innerHTML = `
      <td>${name}</td>
      <td>${info.host}</td>
      <td><span class="${statusClass}">${status}</span></td>
      <td>${pingDisplay}</td>
      <td>${ports}</td>
      <td>${httpDisplay}</td>
      <td>${lastseen}</td>
    `;
    tbody.appendChild(tr);

    // ---- history for charts ----
    if (!(info.host in history)) {
      history[info.host] = { ping: [], http: [] };
    }
    const hist = history[info.host];

    hist.ping.push(rawPing);
    if (hist.ping.length > MAX_SAMPLES) hist.ping.shift();

    hist.http.push(httpLatencyVal);
    if (hist.http.length > MAX_SAMPLES) hist.http.shift();
  }

  drawCharts();
}

function drawCharts() {
  const container = document.getElementById('charts');
  container.innerHTML = '';

  for (const [host, hist] of Object.entries(history)) {
    const wrapper = document.createElement('div');
    const labelEl = document.createElement('div');
    labelEl.style.marginBottom = '4px';
    labelEl.style.fontSize = '0.9rem';
    labelEl.style.fontWeight = '500';
    labelEl.textContent = host;

    const canvas = document.createElement('canvas');
    canvas.style.maxWidth = '650px';

    wrapper.appendChild(labelEl);
    wrapper.appendChild(canvas);
    container.appendChild(wrapper);

    const ctx = canvas.getContext('2d');
    const maxLen = Math.max(hist.ping.length, hist.http.length);
    const labels = Array.from({ length: maxLen }, (_, i) => i + 1);

    new Chart(ctx, {
      type: 'line',
      data: {
        labels: labels,
        datasets: [
          {
            label: 'Ping (ms)',
            data: hist.ping,
            spanGaps: true,
            tension: 0.3
          },
          {
            label: 'HTTP (ms)',
            data: hist.http,
            spanGaps: true,
            tension: 0.3,
            borderDash: [4, 3]
          }
        ]
      },
      options: {
        scales: {
          y: { beginAtZero: true }
        },
        plugins: {
          legend: { display: true }
        }
      }
    });
  }
}

// initial load + auto-refresh
fetchStatus();
setInterval(fetchStatus, REFRESH);
