/* Social Insights — Dashboard JS */

let distChart = null;
let activeCollectionId = null;
let activeBriefId = null;

const CATEGORY_LABELS = {
  pain_point: 'Pain Points',
  feature_request: 'Feature Requests',
  competitor_mention: 'Competitor Mentions',
  general_trend: 'General Trends',
  other: 'Other',
};

const CATEGORY_COLORS = {
  pain_point: '#ef4444',
  feature_request: '#3b82f6',
  competitor_mention: '#f59e0b',
  general_trend: '#10b981',
  other: '#6b7280',
};

async function api(path) {
  const r = await fetch('/api' + path);
  if (!r.ok) throw new Error(`API error ${r.status}`);
  return r.json();
}

// ── Stats ──────────────────────────────────────────────────────────────────

async function fetchStats() {
  try {
    const stats = await api('/insights/stats');

    document.getElementById('stat-posts').textContent = stats.total_posts.toLocaleString();
    document.getElementById('stat-groups').textContent = stats.total_signal_groups.toLocaleString();
    document.getElementById('stat-briefs').textContent = stats.total_briefs.toLocaleString();
    document.getElementById('stat-sources').textContent = Object.keys(stats.posts_by_source).length;

    if (stats.last_collection) {
      document.getElementById('last-run').textContent =
        'Last run: ' + new Date(stats.last_collection).toLocaleString();
    }

    renderDistChart(stats.signals_by_category);
  } catch (e) {
    console.warn('Stats fetch failed', e);
  }
}

function renderDistChart(signalsByCategory) {
  const labels = Object.keys(signalsByCategory).map(k => CATEGORY_LABELS[k] || k);
  const data = Object.values(signalsByCategory);
  const colors = Object.keys(signalsByCategory).map(k => CATEGORY_COLORS[k] || '#6b7280');

  const ctx = document.getElementById('dist-chart').getContext('2d');
  if (distChart) distChart.destroy();

  distChart = new Chart(ctx, {
    type: 'bar',
    data: {
      labels,
      datasets: [{
        label: 'Signals',
        data,
        backgroundColor: colors,
        borderRadius: 4,
      }],
    },
    options: {
      indexAxis: 'y',
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { display: false } },
      scales: { x: { beginAtZero: true, ticks: { stepSize: 1 } } },
    },
  });
}

// ── Insights ───────────────────────────────────────────────────────────────

async function loadInsights() {
  const category = document.getElementById('category-filter').value;
  const q = category ? `?category=${category}&limit=50` : '?limit=50';
  const container = document.getElementById('insights-container');

  try {
    const groups = await api('/insights' + q);

    if (!groups.length) {
      container.innerHTML = '<p class="empty-state">No insights yet — run a collection first.</p>';
      return;
    }

    const rows = groups.map((g, i) => {
      const sources = JSON.parse(g.sources || '[]').join(', ') || '—';
      const strength = g.signal_strength.toFixed(2);
      const cat = CATEGORY_LABELS[g.category] || g.category;
      return `<tr>
        <td>${i + 1}</td>
        <td>${escHtml(g.theme)}</td>
        <td><span class="chip">${cat}</span></td>
        <td>${strength}</td>
        <td>${sources}</td>
        <td>${g.signal_count}</td>
        <td><a href="#" onclick="showExamples(${g.id}); return false;">View</a></td>
      </tr>`;
    }).join('');

    container.innerHTML = `
      <figure><table>
        <thead><tr>
          <th>#</th><th>Theme</th><th>Category</th>
          <th>Strength</th><th>Sources</th><th>Posts</th><th></th>
        </tr></thead>
        <tbody>${rows}</tbody>
      </table></figure>
      <div id="examples-panel"></div>`;
  } catch (e) {
    container.innerHTML = `<p class="empty-state">Error loading insights: ${e.message}</p>`;
  }
}

async function showExamples(groupId) {
  const panel = document.getElementById('examples-panel');
  try {
    const g = await api('/insights/' + groupId);
    const examples = JSON.parse(g.top_examples || '[]');
    if (!examples.length) {
      panel.innerHTML = '<p class="empty-state">No examples available.</p>';
      return;
    }
    panel.innerHTML = `<h4>Examples for: ${escHtml(g.theme)}</h4>` +
      examples.map(ex => `<blockquote>${escHtml(ex)}</blockquote>`).join('');
    panel.scrollIntoView({ behavior: 'smooth' });
  } catch (e) {
    panel.innerHTML = `<p class="empty-state">Error: ${e.message}</p>`;
  }
}

// ── Briefs ─────────────────────────────────────────────────────────────────

async function fetchBriefs() {
  const container = document.getElementById('briefs-container');
  try {
    const briefs = await api('/briefs?limit=10');

    if (!briefs.length) {
      container.innerHTML = '<p class="empty-state">No briefs yet.</p>';
      return;
    }

    container.innerHTML = briefs.map(b => {
      const date = new Date(b.generated_at).toLocaleDateString();
      const badge = `<span class="badge badge-${b.status}">${b.status}</span>`;
      const link = b.status === 'complete'
        ? `<a href="/brief/${b.id}?id=${b.id}" role="button" class="secondary" style="font-size:0.85rem;">View Brief</a>`
        : '';
      return `<div class="brief-card">
        <h3>${escHtml(b.title)}</h3>
        <p class="meta">${date} &middot; ${b.ai_provider}</p>
        <div style="display:flex;gap:0.5rem;align-items:center;flex-wrap:wrap;">
          ${badge}${link}
        </div>
      </div>`;
    }).join('');
  } catch (e) {
    container.innerHTML = `<p class="empty-state">Error: ${e.message}</p>`;
  }
}

// ── Collections log ────────────────────────────────────────────────────────

async function fetchCollections() {
  const container = document.getElementById('collections-container');
  try {
    const runs = await api('/collections?limit=20');

    if (!runs.length) {
      container.innerHTML = '<p class="empty-state">No collection runs yet.</p>';
      return;
    }

    const rows = runs.map(r => {
      const started = new Date(r.started_at).toLocaleString();
      const duration = r.finished_at
        ? ((new Date(r.finished_at) - new Date(r.started_at)) / 1000).toFixed(0) + 's'
        : '—';
      const badge = `<span class="badge badge-${r.status}">${r.status}</span>`;
      const err = r.error_message ? `<br><small>${escHtml(r.error_message)}</small>` : '';
      return `<tr>
        <td>${r.id}</td>
        <td>${started}</td>
        <td>${badge}${err}</td>
        <td>${duration}</td>
        <td>${r.posts_collected}</td>
      </tr>`;
    }).join('');

    container.innerHTML = `<figure><table>
      <thead><tr><th>ID</th><th>Started</th><th>Status</th><th>Duration</th><th>Posts</th></tr></thead>
      <tbody>${rows}</tbody>
    </table></figure>`;
  } catch (e) {
    container.innerHTML = `<p class="empty-state">Error: ${e.message}</p>`;
  }
}

// ── Actions ────────────────────────────────────────────────────────────────

async function triggerCollection() {
  const btn = document.getElementById('btn-collect');
  btn.disabled = true;
  btn.innerHTML = '<span class="spinner"></span>Running…';

  try {
    const run = await fetch('/api/collections/run', { method: 'POST' }).then(r => r.json());
    activeCollectionId = run.id;
    pollCollection(run.id, btn);
  } catch (e) {
    btn.disabled = false;
    btn.textContent = 'Run Collection';
    alert('Failed to start collection: ' + e.message);
  }
}

function pollCollection(runId, btn) {
  const interval = setInterval(async () => {
    try {
      const run = await api('/collections/' + runId);
      if (run.status === 'complete' || run.status === 'failed') {
        clearInterval(interval);
        btn.disabled = false;
        btn.textContent = 'Run Collection';
        refreshAll();
      }
    } catch {
      clearInterval(interval);
      btn.disabled = false;
      btn.textContent = 'Run Collection';
    }
  }, 5000);
}

async function triggerBriefGeneration() {
  const btn = document.getElementById('btn-brief');
  btn.disabled = true;
  btn.innerHTML = '<span class="spinner"></span>Generating…';

  try {
    const brief = await fetch('/api/briefs/generate?top_n=20', { method: 'POST' }).then(r => r.json());
    pollBrief(brief.id, btn);
  } catch (e) {
    btn.disabled = false;
    btn.textContent = 'Generate Brief';
    alert('Failed to start brief generation: ' + e.message);
  }
}

function pollBrief(briefId, btn) {
  const interval = setInterval(async () => {
    try {
      const brief = await api('/briefs/' + briefId);
      if (brief.status === 'complete' || brief.status === 'failed') {
        clearInterval(interval);
        btn.disabled = false;
        btn.textContent = 'Generate Brief';
        fetchBriefs();
      }
    } catch {
      clearInterval(interval);
      btn.disabled = false;
      btn.textContent = 'Generate Brief';
    }
  }, 5000);
}

// ── Utilities ──────────────────────────────────────────────────────────────

function escHtml(str) {
  return String(str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

async function refreshAll() {
  await Promise.all([fetchStats(), loadInsights(), fetchBriefs(), fetchCollections()]);
}

// ── Init ───────────────────────────────────────────────────────────────────
refreshAll();
