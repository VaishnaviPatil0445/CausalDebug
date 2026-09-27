/**
 * CausalDebug Main Application Controller
 * Manages Tab Navigation, Slide-Out Drawer, 5-Factor Simulator, Analytics, and Events.
 */

document.addEventListener('DOMContentLoaded', () => {
  initThemeToggle();
  initTabs();
  initDrawer();
  initSimulator();
  initAnalytics();
  initEvents();
  checkHealth();

  // Initialize graph
  if (typeof initKnowledgeGraph === 'function') {
    initKnowledgeGraph();
  }
});

/* -------------------------------------------------------------------------- */
/* Theme Toggle (Dark / Light NeoBrutalist Mode)                              */
/* -------------------------------------------------------------------------- */

function initThemeToggle() {
  const toggleBtn = document.getElementById('theme-toggle-btn');
  const themeIcon = document.getElementById('theme-icon');
  const themeText = document.getElementById('theme-text');

  const savedTheme = localStorage.getItem('causaldebug_theme');
  const systemPrefersDark = window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches;
  const isDark = savedTheme === 'dark' || (!savedTheme && systemPrefersDark);

  applyTheme(isDark);

  if (toggleBtn) {
    toggleBtn.addEventListener('click', () => {
      const currentlyDark = document.documentElement.getAttribute('data-theme') === 'dark';
      applyTheme(!currentlyDark);
    });
  }

  function applyTheme(dark) {
    if (dark) {
      document.documentElement.setAttribute('data-theme', 'dark');
      localStorage.setItem('causaldebug_theme', 'dark');
      if (themeIcon) themeIcon.innerText = '☀️';
      if (themeText) themeText.innerText = 'Light';
    } else {
      document.documentElement.removeAttribute('data-theme');
      localStorage.setItem('causaldebug_theme', 'light');
      if (themeIcon) themeIcon.innerText = '🌙';
      if (themeText) themeText.innerText = 'Dark';
    }

    if (typeof window.updateCytoscapeTheme === 'function') {
      window.updateCytoscapeTheme(dark);
    }
  }
}

/* -------------------------------------------------------------------------- */
/* Tab Switching                                                              */
/* -------------------------------------------------------------------------- */

function initTabs() {
  const tabButtons = document.querySelectorAll('.tab-btn');
  tabButtons.forEach(btn => {
    btn.addEventListener('click', () => {
      const targetId = btn.getAttribute('data-tab');
      tabButtons.forEach(b => b.classList.remove('active'));
      document.querySelectorAll('.tab-content').forEach(c => c.classList.remove('active'));

      btn.classList.add('active');
      const targetContent = document.getElementById(targetId);
      if (targetContent) {
        targetContent.classList.add('active');
      }

      // If returning to graph tab, resize and fit Cytoscape viewport
      if (targetId === 'tab-graph' && window.cy) {
        setTimeout(() => {
          window.cy.resize();
          window.cy.fit(40);
        }, 50);
      }
    });
  });
}

/* -------------------------------------------------------------------------- */
/* Slide-Out Code & Metadata Drawer                                           */
/* -------------------------------------------------------------------------- */

function initDrawer() {
  const closeBtn = document.getElementById('close-drawer');
  if (closeBtn) {
    closeBtn.addEventListener('click', closeNodeDrawer);
  }

  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') closeNodeDrawer();
  });
}

async function openNodeDrawer(node) {
  const drawer = document.getElementById('node-drawer');
  if (!drawer) return;

  drawer.classList.add('open');

  const titleEl = document.getElementById('drawer-node-id');
  const typeEl = document.getElementById('drawer-node-type');
  const metaContainer = document.getElementById('drawer-metadata');
  const codeContainer = document.getElementById('drawer-code-block');

  if (titleEl) titleEl.innerText = node.id;
  if (typeEl) {
    typeEl.innerText = node.type;
    typeEl.className = 'drawer-node-type-badge';
    typeEl.style.backgroundColor = NODE_COLORS[node.type] || '#FFDE59';
    typeEl.style.color = '#000000';
  }

  // Fetch full details from API
  try {
    const res = await fetch(`/api/node/${encodeURIComponent(node.id)}`);
    const fullNode = await res.json();
    const data = fullNode.data || {};

    let metaHtml = `
      <div class="drawer-meta-box">
        <div style="font-size: 13.5px; line-height: 1.9;">
          <div><strong style="color: var(--text-main);">Entity ID:</strong> <code>${fullNode.id}</code></div>
          <div><strong style="color: var(--text-main);">Entity Type:</strong> <span class="drawer-node-type-badge" style="background-color: ${NODE_COLORS[fullNode.type] || '#FFDE59'}; color: #000;">${fullNode.type}</span></div>
          <div><strong style="color: var(--text-main);">Session ID:</strong> <code>${data.session_id || 'default'}</code></div>
          <div><strong style="color: var(--text-main);">Embedding:</strong> ${fullNode.has_embedding ? '✅ 384-dim float32 vector' : 'None'}</div>
        </div>
      </div>
    `;

    if (fullNode.connected_edges && fullNode.connected_edges.length > 0) {
      metaHtml += `<div style="font-size: 13px; margin-top: 12px; margin-bottom: 16px;">
        <strong style="color: var(--text-main); font-size: 13.5px;">Connected Causal Edges:</strong>
        <ul style="margin-left: 20px; margin-top: 8px;">
          ${fullNode.connected_edges.map(e => `
            <li style="margin-bottom: 6px;">
              <span style="color: var(--text-main); font-weight: 800;">${e.direction === 'outgoing' ? '➔' : '⬅'}</span> 
              <span style="font-weight: 800; color: #000; background: var(--color-cyan); padding: 1px 6px; border-radius: 4px; border: 1px solid #000; box-shadow: 1px 1px 0 #000;">${e.relation}</span>: 
              <code style="font-weight: 700;">${e.direction === 'outgoing' ? e.target : e.source}</code>
            </li>
          `).join('')}
        </ul>
      </div>`;
    }

    if (metaContainer) metaContainer.innerHTML = metaHtml;

    // Code & Diff display
    if (codeContainer) {
      if (data.diff) {
        codeContainer.innerHTML = `
          <div style="font-size: 12px; font-weight: 700; color: var(--color-fix); margin-bottom: 4px;">EXACT CODE PATCH DIFF:</div>
          <div class="code-block">${formatDiffSnippet(data.diff)}</div>
        `;
      } else if (data.stack_trace || data.signature) {
        codeContainer.innerHTML = `
          <div style="font-size: 12px; font-weight: 700; color: var(--color-error); margin-bottom: 4px;">ERROR TRACEBACK:</div>
          <div class="code-block">${escapeHtml(data.stack_trace || data.signature)}</div>
        `;
      } else if (data.description) {
        codeContainer.innerHTML = `
          <div style="font-size: 12px; font-weight: 700; color: var(--color-rootcause); margin-bottom: 4px;">ROOT CAUSE EXPLANATION:</div>
          <div class="code-block">${escapeHtml(data.description)}</div>
        `;
      } else {
        codeContainer.innerHTML = `
          <div class="code-block">${escapeHtml(JSON.stringify(data, null, 2))}</div>
        `;
      }
    }
  } catch (err) {
    console.error('Error fetching node detail:', err);
  }
}

function closeNodeDrawer() {
  const drawer = document.getElementById('node-drawer');
  if (drawer) drawer.classList.remove('open');
}

function formatDiffSnippet(diffText) {
  return diffText.split('\n').map(line => {
    if (line.startsWith('+') && !line.startsWith('+++')) {
      return `<span class="code-diff-added">${escapeHtml(line)}</span>`;
    } else if (line.startsWith('-') && !line.startsWith('---')) {
      return `<span class="code-diff-removed">${escapeHtml(line)}</span>`;
    }
    return escapeHtml(line);
  }).join('\n');
}

function escapeHtml(text) {
  const map = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#039;' };
  return String(text).replace(/[&<>"']/g, m => map[m]);
}

/* -------------------------------------------------------------------------- */
/* Tab 2: 5-Factor Scoring Simulator                                          */
/* -------------------------------------------------------------------------- */

let simulatorDebounceTimer = null;

function initSimulator() {
  const sliders = ['sim', 'rec', 'freq', 'cooc', 'struct'];
  sliders.forEach(key => {
    const el = document.getElementById(`weight-${key}`);
    const badge = document.getElementById(`val-${key}`);
    if (el && badge) {
      el.addEventListener('input', (e) => {
        badge.innerText = parseFloat(e.target.value).toFixed(2);
        debounceRunSimulation();
      });
    }
  });

  const queryInput = document.getElementById('sim-query-input');
  if (queryInput) {
    queryInput.addEventListener('input', debounceRunSimulation);
  }

  // Run initial simulation
  runSimulation();
}

function debounceRunSimulation() {
  clearTimeout(simulatorDebounceTimer);
  simulatorDebounceTimer = setTimeout(runSimulation, 250);
}

async function runSimulation() {
  const query = document.getElementById('sim-query-input')?.value || 'ValueError: Invalid timeout value in network client';
  const weights = {
    sim: parseFloat(document.getElementById('weight-sim')?.value || 0.35),
    rec: parseFloat(document.getElementById('weight-rec')?.value || 0.20),
    freq: parseFloat(document.getElementById('weight-freq')?.value || 0.15),
    hist: parseFloat(document.getElementById('weight-freq')?.value || 0.15),
    cooc: parseFloat(document.getElementById('weight-cooc')?.value || 0.15),
    struct: parseFloat(document.getElementById('weight-struct')?.value || 0.15),
  };

  try {
    const res = await fetch('/api/rank', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ query, weights, top_k: 5 }),
    });
    const data = await res.json();
    renderSimulationTable('table-full-rankings', data.full_rankings);
    renderSimulationTable('table-struct-rankings', data.structural_rankings, true);
  } catch (err) {
    console.error('Error running simulator:', err);
  }
}

function renderSimulationTable(tableId, rankings, isStructural = false) {
  const tbody = document.getElementById(tableId);
  if (!tbody) return;
  tbody.innerHTML = '';

  if (!rankings || rankings.length === 0) {
    tbody.innerHTML = '<tr><td colspan="7" style="text-align:center; color: var(--text-dim); font-weight: 700; padding: 20px;">No candidates found</td></tr>';
    return;
  }

  rankings.forEach((r, idx) => {
    const row = document.createElement('tr');
    row.innerHTML = `
      <td style="font-weight: 900; color: var(--text-main);">#${idx + 1}</td>
      <td><code style="font-weight: 700;">${r.rc_id}</code></td>
      <td style="max-width: 240px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-weight: 700; color: var(--text-main);">${escapeHtml(r.label)}</td>
      <td style="font-weight: 900; color: var(--text-main);"><span style="background: var(--color-cyan); color: #000; padding: 2px 8px; border-radius: 6px; border: 1.5px solid #000; box-shadow: 1.5px 1.5px 0 #000;">${r.final_score.toFixed(4)}</span></td>
      <td style="font-weight: 700; color: var(--text-main);">${r.struct.toFixed(3)}</td>
      <td style="font-weight: 700; color: var(--text-main);">${isStructural ? '0.000' : r.recency.toFixed(3)}</td>
      <td style="font-weight: 700; color: var(--text-main);">${isStructural ? '0.000' : r.sim.toFixed(3)}</td>
    `;
    tbody.appendChild(row);
  });
}

/* -------------------------------------------------------------------------- */
/* Tab 3: Benchmark Analytics Visualizations                                  */
/* -------------------------------------------------------------------------- */

async function initAnalytics() {
  try {
    const res = await fetch('/api/analytics');
    const data = await res.json();
    renderAnalyticsKpis(data.kpis);
    renderAnalyticsCharts(data.tasks);
    renderAnalyticsTable(data.raw_data);
  } catch (err) {
    console.error('Failed to load analytics:', err);
  }
}

function renderAnalyticsKpis(kpis) {
  if (!kpis) return;
  const setKpi = (id, val) => {
    const el = document.getElementById(id);
    if (el) el.innerText = val;
  };
  setKpi('kpi-tok-saving', `${kpis.token_saving_pct || 0}%`);
  setKpi('kpi-speedup', `${kpis.time_saving_pct || 0}%`);
  setKpi('kpi-pass-rate', `${kpis.pass_rate_pct || 100}%`);
  setKpi('kpi-total-cost', `$${(kpis.total_cost_usd || 0).toFixed(4)}`);
}

function renderAnalyticsCharts(tasks) {
  const container = document.getElementById('analytics-charts');
  if (!container || !tasks || tasks.length === 0) return;

  container.innerHTML = `
    <div class="chart-card">
      <div class="chart-title">📊 Token Consumption per Task Fixture</div>
      <div style="display: flex; flex-direction: column; gap: 14px;">
        ${tasks.map(t => `
          <div>
            <div style="font-size: 13px; font-weight: 800; margin-bottom: 6px; display: flex; justify-content: space-between;">
              <span style="color: var(--text-main);">${t.instance_id}</span>
              <span><span style="background: var(--color-mint); color: #000; padding: 2px 6px; border-radius: 4px; border: 1px solid #000; box-shadow: 1px 1px 0 #000; margin-right: 6px;">Causal: ${t.causal_tokens} tok</span> <span style="background: var(--color-coral); color: #000; padding: 2px 6px; border-radius: 4px; border: 1px solid #000; box-shadow: 1px 1px 0 #000;">Baseline: ${t.baseline_tokens} tok</span></span>
            </div>
            <div class="neo-bar-track">
              <div style="width: ${(t.causal_tokens / Math.max(t.baseline_tokens, 1) * 50)}%; background: var(--color-mint); border-right: 2px solid #000;" title="CausalDebug"></div>
              <div style="width: ${(t.baseline_tokens / Math.max(t.baseline_tokens, 1) * 50)}%; background: var(--color-coral);" title="Baseline"></div>
            </div>
          </div>
        `).join('')}
      </div>
    </div>

    <div class="chart-card">
      <div class="chart-title">⚡ Wall-Clock Duration Comparison (Seconds)</div>
      <div style="display: flex; flex-direction: column; gap: 14px;">
        ${tasks.map(t => `
          <div>
            <div style="font-size: 13px; font-weight: 800; margin-bottom: 6px; display: flex; justify-content: space-between;">
              <span style="color: var(--text-main);">${t.instance_id}</span>
              <span><span style="background: var(--color-cyan); color: #000; padding: 2px 6px; border-radius: 4px; border: 1px solid #000; box-shadow: 1px 1px 0 #000; margin-right: 6px;">Causal: ${t.causal_time}s</span> <span style="background: var(--color-coral); color: #000; padding: 2px 6px; border-radius: 4px; border: 1px solid #000; box-shadow: 1px 1px 0 #000;">Baseline: ${t.baseline_time}s</span></span>
            </div>
            <div class="neo-bar-track">
              <div style="width: ${(t.causal_time / Math.max(t.baseline_time, 1) * 50)}%; background: var(--color-cyan); border-right: 2px solid #000;" title="CausalDebug"></div>
              <div style="width: ${(t.baseline_time / Math.max(t.baseline_time, 1) * 50)}%; background: var(--color-coral);" title="Baseline"></div>
            </div>
          </div>
        `).join('')}
      </div>
    </div>
  `;
}

function renderAnalyticsTable(rows) {
  const tbody = document.getElementById('table-analytics-raw');
  if (!tbody || !rows || rows.length === 0) return;
  tbody.innerHTML = rows.slice(0, 20).map(r => `
    <tr>
      <td><code style="font-weight: 700;">${r.instance_id || 'N/A'}</code></td>
      <td><span style="font-weight: 800; padding: 2px 8px; border-radius: 6px; border: 1.5px solid #000; box-shadow: 1.5px 1.5px 0 #000; background: ${r.condition === 'causaldebug' ? 'var(--color-mint)' : 'var(--color-coral)'}; color: #000;">${r.condition}</span></td>
      <td style="font-weight: 800; color: var(--text-main);">${r.resolved ? '✅ Passed' : '❌ Failed'}</td>
      <td style="font-weight: 700; color: var(--text-main);">${r.total_tokens || 0}</td>
      <td style="font-weight: 700; color: var(--text-main);">${r.wall_clock_sec ? parseFloat(r.wall_clock_sec).toFixed(1) + 's' : '0s'}</td>
      <td style="font-weight: 800; color: var(--text-main);">$${r.api_cost_usd ? parseFloat(r.api_cost_usd).toFixed(4) : '0.0000'}</td>
    </tr>
  `).join('');
}

/* -------------------------------------------------------------------------- */
/* Tab 4: Live Event Stream Tailer                                            */
/* -------------------------------------------------------------------------- */

async function initEvents() {
  const tailer = document.getElementById('event-stream-container');
  if (!tailer) return;

  try {
    const res = await fetch('/api/events?limit=40');
    const data = await res.json();
    if (data.events && data.events.length > 0) {
      tailer.innerHTML = data.events.map(ev => {
        const rawType = (ev.event_type || ev.type || 'EVENT').toLowerCase();
        let typeClass = 'event-type-commit';
        if (rawType.includes('error') || rawType.includes('fail')) {
          typeClass = 'event-type-error';
        } else if (rawType.includes('fix') || rawType.includes('edit')) {
          typeClass = 'event-type-fix';
        }
        return `
          <div class="event-entry">
            <span class="event-timestamp">[${ev.timestamp || 'N/A'}]</span>
            <span class="${typeClass}">[${rawType.toUpperCase()}]</span> 
            <span>Session: <code>${ev.session_id || 'default'}</code></span> - 
            <span>${escapeHtml(JSON.stringify(ev.payload || {}))}</span>
          </div>
        `;
      }).join('');
    } else {
      tailer.innerHTML = '<div style="color: #64748b; padding: 20px;">No events in events.jsonl yet. Run an OpenCode session to stream events here!</div>';
    }
  } catch (err) {
    console.error('Failed to load events:', err);
  }
}

/* -------------------------------------------------------------------------- */
/* Health Check Status                                                        */
/* -------------------------------------------------------------------------- */

async function checkHealth() {
  try {
    const res = await fetch('/api/health');
    const data = await res.json();
    const statusText = document.getElementById('server-status-text');
    if (statusText) {
      statusText.innerText = `ONLINE (${data.database})`;
    }
  } catch (err) {
    const statusText = document.getElementById('server-status-text');
    if (statusText) statusText.innerText = 'OFFLINE';
  }
}
