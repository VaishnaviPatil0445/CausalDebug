/**
 * CausalDebug Interactive Graph Renderer
 * Engine: Cytoscape.js with Force-Directed Cose/Breadthfirst Physics
 */

let cy = null;
let rawGraphData = { nodes: [], edges: [] };
let activeTypeFilters = new Set();

const NODE_COLORS = {
  Fix: '#34d399',        // Mint Green
  fix: '#34d399',
  RootCause: '#fb923c',  // Amber Orange
  root_cause: '#fb923c',
  Error: '#ff5b5b',      // Coral Red
  error: '#ff5b5b',
  File: '#38bdf8',       // Sky Blue
  file: '#38bdf8',
  Commit: '#c084fc',     // Lilac Purple
  commit: '#c084fc',
  Session: '#94a3b8',
};

const NODE_SHAPES = {
  Fix: 'round-rectangle',
  fix: 'round-rectangle',
  RootCause: 'round-rectangle',
  root_cause: 'round-rectangle',
  Error: 'round-rectangle',
  error: 'round-rectangle',
  File: 'round-rectangle',
  file: 'round-rectangle',
  Commit: 'round-rectangle',
  commit: 'round-rectangle',
  Session: 'round-rectangle',
};

let currentSession = 'universal';

async function initKnowledgeGraph() {
  const container = document.getElementById('cy');
  if (!container) return;

  await initSessionSelector();
  await loadGraphData('universal');
  initLiveEventStream();
}

async function initSessionSelector() {
  await refreshSessionSelectorOptions();

  const sessionSelect = document.getElementById('session-select');
  if (!sessionSelect) return;

  sessionSelect.addEventListener('change', async (e) => {
    currentSession = e.target.value;
    await loadGraphData(currentSession);
  });
}

async function refreshSessionSelectorOptions() {
  const sessionSelect = document.getElementById('session-select');
  if (!sessionSelect) return;

  try {
    const res = await fetch('/api/sessions');
    const data = await res.json();
    const sessions = data.sessions || [];
    const prevVal = sessionSelect.value;

    sessionSelect.innerHTML = '<option value="universal">🌐 Universal Graph (All Sessions)</option>';
    sessions.forEach(s => {
      const opt = document.createElement('option');
      opt.value = s.session_id;
      const count = s.stats ? s.stats.total_nodes : 0;
      opt.innerText = `📁 ${s.session_id} (${s.agent_name || 'Agent'} - ${count} nodes)`;
      sessionSelect.appendChild(opt);
    });

    if ([...sessionSelect.options].some(o => o.value === prevVal)) {
      sessionSelect.value = prevVal;
    }
  } catch (err) {
    console.error('Failed to load sessions for selector:', err);
  }
}

function initLiveEventStream() {
  try {
    const evtSource = new EventSource('/api/stream');
    evtSource.onmessage = async (e) => {
      try {
        const msg = JSON.parse(e.data);
        if (msg.type === 'graph_update') {
          console.log('[LIVE] Live graph update received via SSE:', msg);
          await refreshSessionSelectorOptions();
          await refreshLiveGraph(currentSession);
          showLiveToast('⚡ Live Update: Causal Graph modified by Agent');
        }
      } catch (err) {
        console.error('Error parsing SSE event:', err);
      }
    };
    evtSource.onerror = () => {
      // Browser EventSource automatically reconnects with backoff
    };
  } catch (err) {
    console.warn('SSE stream init warning:', err);
  }

  // Backup fallback heartbeat: checks every 3s in case SSE is blocked
  let lastMtime = null;
  setInterval(async () => {
    try {
      const res = await fetch('/api/version');
      const v = await res.json();
      if (lastMtime !== null && v.db_mtime > lastMtime) {
        await refreshSessionSelectorOptions();
        await refreshLiveGraph(currentSession);
      }
      lastMtime = v.db_mtime;
    } catch (e) {}
  }, 3000);
}

async function refreshLiveGraph(sessionId = 'universal') {
  if (!cy) return;

  try {
    const url = (sessionId && sessionId !== 'universal') 
      ? `/api/graph?session_id=${encodeURIComponent(sessionId)}` 
      : '/api/graph';
    const res = await fetch(url);
    const newGraphData = await res.json();

    const existingNodeIds = new Set(cy.nodes().map(n => n.id()));
    const newElements = buildCytoscapeElements(newGraphData);
    const newNodes = newElements.filter(el => el.group === 'nodes' && !existingNodeIds.has(el.data.id));

    rawGraphData = newGraphData;
    renderGraphMetrics(rawGraphData);

    if (newNodes.length > 0) {
      cy.add(newElements.filter(el => !cy.getElementById(el.data.id).length));
      
      const layout = cy.layout({
        name: 'cose',
        idealEdgeLength: 140,
        nodeOverlap: 30,
        refresh: 20,
        fit: true,
        padding: 40,
        randomize: false,
        componentSpacing: 120,
        nodeRepulsion: 500000,
        edgeElasticity: 100
      });
      layout.run();

      newNodes.forEach(nn => {
        const cyNode = cy.getElementById(nn.data.id);
        if (cyNode) {
          cyNode.flashClass('highlighted', 3500);
        }
      });
    }
  } catch (err) {
    console.error('Failed to live-refresh graph:', err);
  }
}

function showLiveToast(text) {
  let toast = document.getElementById('live-toast');
  if (!toast) {
    toast = document.createElement('div');
    toast.id = 'live-toast';
    toast.style.position = 'fixed';
    toast.style.bottom = '24px';
    toast.style.right = '24px';
    toast.style.backgroundColor = '#10b981';
    toast.style.color = '#ffffff';
    toast.style.padding = '12px 20px';
    toast.style.borderRadius = '8px';
    toast.style.fontWeight = '800';
    toast.style.fontSize = '13px';
    toast.style.border = '2.5px solid #000000';
    toast.style.boxShadow = '3px 3px 0px #000000';
    toast.style.zIndex = '9999';
    toast.style.transition = 'opacity 0.3s ease, transform 0.3s ease';
    toast.style.opacity = '0';
    toast.style.transform = 'translateY(10px)';
    document.body.appendChild(toast);
  }
  toast.innerText = text;
  toast.style.opacity = '1';
  toast.style.transform = 'translateY(0)';
  setTimeout(() => {
    toast.style.opacity = '0';
    toast.style.transform = 'translateY(10px)';
  }, 3000);
}


async function loadGraphData(sessionId = 'universal') {
  const container = document.getElementById('cy');
  if (!container) return;

  try {
    const url = (sessionId && sessionId !== 'universal') 
      ? `/api/graph?session_id=${encodeURIComponent(sessionId)}` 
      : '/api/graph';
    const res = await fetch(url);
    rawGraphData = await res.json();
  } catch (err) {
    console.error('Failed to fetch graph data:', err);
    return;
  }

  // Populate active type filters
  rawGraphData.types.forEach(t => activeTypeFilters.add(t));
  renderFilterChips(rawGraphData.types);
  renderGraphMetrics(rawGraphData);

  const elements = buildCytoscapeElements(rawGraphData);

  if (cy) {
    cy.elements().remove();
    cy.add(elements);
    const layout = cy.layout({
      name: 'cose',
      idealEdgeLength: 140,
      nodeOverlap: 30,
      refresh: 20,
      fit: true,
      padding: 40,
      randomize: false,
      componentSpacing: 120,
      nodeRepulsion: 500000,
      edgeElasticity: 100,
      nestingFactor: 5,
      gravity: 80,
      numIter: 1000,
      initialTemp: 200,
      coolingFactor: 0.95,
      minTemp: 1.0
    });
    layout.run();
    return;
  }

  const isDarkInitial = document.documentElement.getAttribute('data-theme') === 'dark';

  cy = cytoscape({
    container: container,
    elements: elements,
    style: getCytoscapeStyles(isDarkInitial),
    layout: {
      name: 'cose',
      idealEdgeLength: 140,
      nodeOverlap: 30,
      refresh: 20,
      fit: true,
      padding: 40,
      randomize: false,
      componentSpacing: 120,
      nodeRepulsion: 500000,
      edgeElasticity: 100,
      nestingFactor: 5,
      gravity: 80,
      numIter: 1000,
      initialTemp: 200,
      coolingFactor: 0.95,
      minTemp: 1.0
    }
  });

  // Node Click: open Slide-out Drawer
  cy.on('tap', 'node', function(evt) {
    const node = evt.target;
    openNodeDrawer(node.data());
    highlightCausalChain(node);
  });

  // Background Click: unhighlight
  cy.on('tap', function(evt) {
    if (evt.target === cy) {
      cy.elements().removeClass('highlighted dimmed');
    }
  });

  // Setup search box - Highlights matching nodes WITHOUT changing zoom or camera position
  const searchInput = document.getElementById('graph-search');
  if (searchInput) {
    const handleSearch = () => {
      const q = searchInput.value.toLowerCase().trim();
      if (!q) {
        cy.elements().removeClass('dimmed highlighted');
        return;
      }
      cy.batch(() => {
        cy.elements().addClass('dimmed').removeClass('highlighted');
        const matched = cy.nodes().filter(n => {
          const lbl = (n.data('label') || '').toLowerCase();
          const id = (n.data('id') || '').toLowerCase();
          const shortLbl = (n.data('short_label') || '').toLowerCase();
          return lbl.includes(q) || id.includes(q) || shortLbl.includes(q);
        });
        matched.removeClass('dimmed').addClass('highlighted');
        matched.connectedEdges().removeClass('dimmed').addClass('highlighted');
        // Do NOT zoom or animate camera - keep current viewport intact
      });
    };

    searchInput.addEventListener('input', handleSearch);
    searchInput.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') {
        e.preventDefault();
        handleSearch();
      }
    });
  }
}

function getCytoscapeStyles(isDark = false) {
  const edgeLineColor = isDark ? '#94A3B8' : '#000000';
  const edgeArrowColor = isDark ? '#94A3B8' : '#000000';
  const edgeTextColor = isDark ? '#F8FAFC' : '#000000';
  const edgeBgColor = isDark ? '#151D2F' : '#FFFFFF';
  const edgeBorderColor = isDark ? '#475569' : '#000000';
  const shadowColor = isDark ? '#020617' : '#000000';

  return [
    {
      selector: 'node',
      style: {
        'shape': 'round-rectangle',
        'width': 136,
        'height': 38,
        'background-color': ele => NODE_COLORS[ele.data('type')] || '#E2E8F0',
        'border-width': 2.5,
        'border-color': '#000000',
        'label': 'data(short_label)',
        'color': '#000000',
        'font-family': 'Plus Jakarta Sans, Inter, -apple-system, sans-serif',
        'font-size': '11px',
        'font-weight': '800',
        'text-valign': 'center',
        'text-halign': 'center',
        'text-wrap': 'ellipsis',
        'text-max-width': '122px',
        'shadow-blur': 0,
        'shadow-color': shadowColor,
        'shadow-offset-x': 3.5,
        'shadow-offset-y': 3.5,
        'shadow-opacity': 1,
        'transition-property': 'background-color, border-color, width, height, opacity, shadow-offset-x, shadow-offset-y',
        'transition-duration': '0.15s'
      }
    },
    {
      selector: 'edge',
      style: {
        'width': 2.5,
        'line-color': edgeLineColor,
        'target-arrow-color': edgeArrowColor,
        'target-arrow-shape': 'triangle',
        'curve-style': 'bezier',
        'label': 'data(relation)',
        'font-size': '9.5px',
        'font-weight': '800',
        'color': edgeTextColor,
        'text-rotation': 'autorotate',
        'text-margin-y': -8,
        'text-background-color': edgeBgColor,
        'text-background-opacity': 0.95,
        'text-background-padding': '2.5px',
        'text-background-shape': 'roundrectangle',
        'text-border-width': 1,
        'text-border-color': edgeBorderColor,
        'text-border-opacity': 1,
        'opacity': 0.9,
        'arrow-scale': 1.2,
        'transition-property': 'line-color, opacity, width',
        'transition-duration': '0.15s'
      }
    },
    {
      selector: 'node:selected',
      style: {
        'border-width': 3.5,
        'border-color': '#000000',
        'shadow-blur': 0,
        'shadow-color': shadowColor,
        'shadow-offset-x': 5,
        'shadow-offset-y': 5,
        'shadow-opacity': 1
      }
    },
    {
      selector: '.highlighted',
      style: {
        'border-width': 4,
        'border-color': isDark ? '#38BDF8' : '#000000',
        'shadow-blur': isDark ? 8 : 0,
        'shadow-color': isDark ? '#38BDF8' : '#000000',
        'shadow-offset-x': isDark ? 0 : 5,
        'shadow-offset-y': isDark ? 0 : 5,
        'shadow-opacity': 1,
        'opacity': 1,
        'z-index': 999
      }
    },
    {
      selector: '.dimmed',
      style: {
        'opacity': 0.15
      }
    },
    {
      selector: 'edge.highlighted',
      style: {
        'line-color': '#FF5B5B',
        'target-arrow-color': '#FF5B5B',
        'width': 4,
        'opacity': 1
      }
    }
  ];
}

window.updateCytoscapeTheme = function(isDark) {
  if (cy) {
    cy.style(getCytoscapeStyles(isDark));
  }
};

function buildCytoscapeElements(graphData) {
  const eles = [];
  const validNodeIds = new Set();

  graphData.nodes.forEach(n => {
    if (activeTypeFilters.has(n.type)) {
      let rawLbl = n.label || n.id || '';
      let shortLbl = rawLbl.length > 22 ? rawLbl.substring(0, 20) + '...' : rawLbl;
      eles.push({
        group: 'nodes',
        data: {
          id: n.id,
          label: rawLbl,
          short_label: shortLbl,
          type: n.type,
          full_data: n.data,
        }
      });
      validNodeIds.add(n.id);
    }
  });

  graphData.edges.forEach(e => {
    if (validNodeIds.has(e.source) && validNodeIds.has(e.target)) {
      eles.push({
        group: 'edges',
        data: {
          id: e.id,
          source: e.source,
          target: e.target,
          relation: e.relation,
          weight: e.weight,
        }
      });
    }
  });

  return eles;
}

function renderFilterChips(types) {
  const container = document.getElementById('type-filters');
  if (!container) return;
  container.innerHTML = '';

  types.forEach(t => {
    const chip = document.createElement('div');
    chip.className = `filter-chip ${activeTypeFilters.has(t) ? 'active' : ''}`;
    chip.setAttribute('data-type', t);
    chip.innerText = `${t}`;
    chip.addEventListener('click', () => {
      if (activeTypeFilters.has(t)) {
        if (activeTypeFilters.size > 1) activeTypeFilters.delete(t);
      } else {
        activeTypeFilters.add(t);
      }
      chip.classList.toggle('active', activeTypeFilters.has(t));
      updateGraphFiltering();
    });
    container.appendChild(chip);
  });
}

function updateGraphFiltering() {
  if (!cy) return;
  cy.batch(() => {
    cy.nodes().forEach(n => {
      const isVisible = activeTypeFilters.has(n.data('type'));
      n.style('display', isVisible ? 'element' : 'none');
    });
  });
  renderGraphMetrics(rawGraphData);
}

function renderGraphMetrics(graphData) {
  const visibleNodes = graphData.nodes.filter(n => activeTypeFilters.has(n.type)).length;
  const countEl = document.getElementById('stat-node-count');
  if (countEl) countEl.innerText = `${visibleNodes} / ${graphData.total_nodes}`;

  const edgeCountEl = document.getElementById('stat-edge-count');
  if (edgeCountEl) edgeCountEl.innerText = `${graphData.total_edges}`;
}

function highlightCausalChain(node) {
  if (!cy) return;
  cy.batch(() => {
    cy.elements().addClass('dimmed').removeClass('highlighted');
    node.removeClass('dimmed').addClass('highlighted');
    const connected = node.neighborhood();
    connected.removeClass('dimmed').addClass('highlighted');
  });
}

function resetGraphView() {
  if (cy) {
    cy.animate({ fit: { padding: 40 }, duration: 400 });
    cy.elements().removeClass('dimmed highlighted');
    const searchInput = document.getElementById('graph-search');
    if (searchInput) searchInput.value = '';
  }
}

// Automatically resize Cytoscape canvas when window is resized
let resizeTimeout = null;
window.addEventListener('resize', () => {
  clearTimeout(resizeTimeout);
  resizeTimeout = setTimeout(() => {
    if (cy) {
      cy.resize();
      cy.fit(40);
    }
  }, 100);
});

