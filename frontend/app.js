let _lastPayload = null;

async function processOrg() {
  const orgId    = document.getElementById('org-id').value.trim();
  const dateFrom = document.getElementById('date-from').value || null;
  const dateTo   = document.getElementById('date-to').value || null;

  if (!orgId) { showBanner('Please enter an Organization ID.', 'error'); return; }

  _lastPayload = { org_id: orgId, date_from: dateFrom, date_to: dateTo };

  document.getElementById('process-btn').disabled = true;
  hideBanner();
  hideResults();
  showProgress();
  resetSteps();

  setStep('jira', 'running', 'Fetching tickets from queue...');

  let ticketCount = 0;
  let matchCount  = 0;

  try {
    const res = await fetch('/api/process/stream', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(_lastPayload),
    });

    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || 'Server error');
    }

    const reader  = res.body.getReader();
    const decoder = new TextDecoder();
    let   buffer  = '';

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split('\n');
      buffer = lines.pop(); // keep incomplete line

      for (const line of lines) {
        if (!line.startsWith('data: ')) continue;
        let event;
        try { event = JSON.parse(line.slice(6)); } catch { continue; }
        handleEvent(event, orgId, { ticketCount, matchCount },
          (tc, mc) => { ticketCount = tc; matchCount = mc; });
      }
    }

  } catch (err) {
    setStep('jira', 'failed', err.message);
    setStep('mongo', 'failed', '');
    setStep('excel', 'failed', '');
    showBanner(err.message || 'Something went wrong.', 'error');
  } finally {
    document.getElementById('process-btn').disabled = false;
  }
}

function handleEvent(event, orgId, counts, setCounts) {
  let { ticketCount, matchCount } = counts;

  switch (event.type) {
    case 'ticket':
      ticketCount++;
      setCounts(ticketCount, matchCount);
      appendLog('jira', `${event.key}${event.session_id ? ' · ' + event.session_id : ''}`);
      setStepTitle('jira', `Fetching tickets… (${ticketCount} fetched)`);
      break;

    case 'mongo_start':
      matchCount = event.count;
      setCounts(ticketCount, matchCount);
      setStep('jira', 'done', `${ticketCount} tickets fetched · ${matchCount} matched org ${orgId}`);
      setStep('mongo', 'running', `Resolving ${matchCount} document IDs…`);
      break;

    case 'document':
      appendLog('mongo', `${event.session_id}  →  ${event.document_id}`);
      break;

    case 'complete':
      setStep('mongo', 'done', `${Object.keys(event.rows.filter(r => r.session_url)).length} document IDs resolved`);
      setStep('excel', 'done', 'Ready to download');
      showBanner(
        `Found <strong>${event.total}</strong> ticket${event.total !== 1 ? 's' : ''} for Organization ${orgId}.`,
        'success'
      );
      renderResults(event.rows, event.total);
      break;

    case 'error':
      setStep('jira', 'failed', event.msg);
      setStep('mongo', 'failed', '');
      setStep('excel', 'failed', '');
      showBanner(event.msg, 'error');
      break;
  }
}

/* ── Download ────────────────────────────────────────────────────────────── */

async function downloadExcel() {
  if (!_lastPayload) return;
  const dlBtn = document.getElementById('download-btn');
  dlBtn.disabled = true;
  dlBtn.textContent = 'Downloading…';
  try {
    const res = await fetch('/api/download', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(_lastPayload),
    });
    if (!res.ok) { const e = await res.json(); throw new Error(e.detail); }
    const blob = await res.blob();
    const a = Object.assign(document.createElement('a'), {
      href: URL.createObjectURL(blob),
      download: `org_${_lastPayload.org_id}_sessions.xlsx`,
    });
    a.click();
    URL.revokeObjectURL(a.href);
  } catch (err) {
    showBanner(err.message, 'error');
  } finally {
    dlBtn.disabled = false;
    dlBtn.textContent = 'Download Excel';
  }
}

/* ── Step helpers ────────────────────────────────────────────────────────── */

function showProgress() { document.getElementById('progress-section').classList.remove('hidden'); }

function resetSteps() {
  ['jira', 'mongo', 'excel'].forEach(id => {
    setStep(id, 'pending', '');
    const log = document.getElementById(`log-${id}`);
    if (log) { log.textContent = ''; log.classList.remove('active'); }
  });
  setStepTitle('jira', 'Fetching Jira tickets');
  setStepTitle('mongo', 'Resolving session URLs');
  setStepTitle('excel', 'Ready to download');
}

function setStep(id, state, detail) {
  const icon     = document.querySelector(`#step-${id} .step-icon`);
  const detailEl = document.getElementById(`step-${id}-detail`);
  icon.className = 'step-icon ' + state;
  icon.innerHTML = state === 'running' ? '<div class="spinner-sm"></div>' : '';
  if (detail !== undefined) detailEl.textContent = detail;
}

function setStepTitle(id, title) {
  const el = document.querySelector(`#step-${id} .step-name`);
  if (el) el.textContent = title;
}

function appendLog(stepId, text) {
  const log = document.getElementById(`log-${stepId}`);
  if (!log) return;
  log.classList.add('active');
  log.textContent += text + '\n';
  log.scrollTop = log.scrollHeight;
}

/* ── Results ─────────────────────────────────────────────────────────────── */

function renderResults(rows, total) {
  const section = document.getElementById('results-section');
  document.getElementById('results-count').textContent = `${total} ticket${total !== 1 ? 's' : ''}`;

  document.getElementById('results-body').innerHTML = rows.map(row => `
    <tr>
      <td><strong>${esc(row.ticket_id)}</strong></td>
      <td style="font-size:12px;color:var(--text-2)">${esc(row.session_id || '—')}</td>
      <td class="url-cell">${row.session_url
        ? `<a href="${esc(row.session_url)}" target="_blank" rel="noreferrer">${esc(row.session_url)}</a>`
        : '<span class="muted">Not found</span>'}</td>
      <td class="note-cell">${esc(row.note || '—')}</td>
      <td class="muted">—</td><td class="muted">—</td><td class="muted">—</td>
    </tr>
  `).join('');

  section.classList.remove('hidden');
}

function hideResults() { document.getElementById('results-section').classList.add('hidden'); }

/* ── Banner ──────────────────────────────────────────────────────────────── */

function showBanner(msg, type) {
  const el = document.getElementById('status-banner');
  el.innerHTML = msg;
  el.className = 'status-banner ' + type;
  el.classList.remove('hidden');
}

function hideBanner() { document.getElementById('status-banner').classList.add('hidden'); }

function esc(s) {
  return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
}
