/**
 * app.js — bootstrapper. Wires together state, UI, document list, and
 * welcome ↔ chat navigation.
 */
(function () {
  // ── DOM refs ─────────────────────────────────────────────────
  const appShell       = document.getElementById('app-shell');
  const welcomeScreen  = document.getElementById('welcome-screen');
  const chatScreen     = document.getElementById('chat-screen');
  const docList        = document.getElementById('doc-list');
  const docListEmpty   = document.getElementById('doc-list-empty');
  const chatDocName    = document.getElementById('chat-doc-name');
  const chatDocDetail  = document.getElementById('chat-doc-detail');
  const chatDocIcon    = document.getElementById('chat-doc-icon');
  const statusDot      = document.getElementById('status-dot');
  const statusText     = document.getElementById('status-text');
  const sidebarToggle  = document.getElementById('sidebar-toggle');
  const sidebar        = document.getElementById('sidebar');
  const themeToggle    = document.getElementById('theme-toggle');

  // Upload triggers
  document.getElementById('upload-trigger-btn').addEventListener('click', () => UploadManager.openModal());
  document.getElementById('welcome-upload-btn').addEventListener('click', () => UploadManager.openModal());

  // ── Theme ────────────────────────────────────────────────────
  const savedTheme = localStorage.getItem('docmind-theme') || 'dark';
  document.documentElement.setAttribute('data-theme', savedTheme);

  themeToggle.addEventListener('click', () => {
    const current = document.documentElement.getAttribute('data-theme');
    const next = current === 'dark' ? 'light' : 'dark';
    document.documentElement.setAttribute('data-theme', next);
    localStorage.setItem('docmind-theme', next);
  });

  // ── Sidebar collapse ─────────────────────────────────────────
  const savedCollapsed = localStorage.getItem('docmind-sidebar-collapsed') === '1';
  if (savedCollapsed) {
    sidebar.classList.add('collapsed');
    appShell.classList.add('sidebar-collapsed');
  }
  sidebarToggle.addEventListener('click', () => {
    sidebar.classList.toggle('collapsed');
    appShell.classList.toggle('sidebar-collapsed');
    localStorage.setItem('docmind-sidebar-collapsed', sidebar.classList.contains('collapsed') ? '1' : '0');
  });

  // ── Screen switching ─────────────────────────────────────────
  function showWelcome() {
    welcomeScreen.classList.remove('hidden');
    chatScreen.classList.add('hidden');
    AppState.activeDocumentId = null;
    ChatManager.clearConversation();
    document.querySelectorAll('.doc-item').forEach((el) => el.classList.remove('active'));
  }

  function showChat(doc) {
    welcomeScreen.classList.add('hidden');
    chatScreen.classList.remove('hidden');

    chatDocName.textContent = doc.name;
    chatDocIcon.innerHTML = UploadManager.getFileIcon(doc.name);

    const parts = [];
    if (doc.chunkCount) parts.push(`${doc.chunkCount} chunks`);
    if (doc.characterCount) parts.push(`${Math.round(doc.characterCount / 1000)}k chars`);
    if (doc.size) parts.push(UploadManager.formatBytes(doc.size));
    chatDocDetail.textContent = parts.join(' · ');

    ChatManager.updateProviderBadge(doc.embeddingProvider || null);
    ChatManager.setSendEnabled(false);

    document.querySelectorAll('.doc-item').forEach((el) => {
      el.classList.toggle('active', el.dataset.docId === doc.id);
    });

    const textarea = document.getElementById('chat-input');
    setTimeout(() => {
      if (doc.status === 'ready') {
        textarea.removeAttribute('disabled');
        textarea.setAttribute('placeholder', 'Ask a question about this document…');
        if (AppState.chatHistory.length === 0) ChatManager.showEmptyState();
        textarea.focus();
      } else {
        textarea.setAttribute('disabled', 'disabled');
        textarea.setAttribute('placeholder', 'Document is still processing…');
      }
    }, 40);
  }

  // ── Document selection ───────────────────────────────────────
  function selectDocument(docId) {
    if (AppState.isStreaming) ChatManager.abortStream();
    AppState.activeDocumentId = docId;
    AppState.chatHistory = [];
    const messagesInner = document.getElementById('messages-inner');
    if (messagesInner) messagesInner.innerHTML = '';

    const doc = AppState.documents.get(docId);
    if (doc) showChat(doc);
  }

  // ── Render doc list ──────────────────────────────────────────
  function renderDocumentList() {
    const docs = Array.from(AppState.documents.values()).sort(
      (a, b) => new Date(b.uploadedAt || 0) - new Date(a.uploadedAt || 0),
    );

    docListEmpty.classList.toggle('hidden', docs.length > 0);

    const existing = new Map(
      Array.from(docList.querySelectorAll('.doc-item')).map((el) => [el.dataset.docId, el]),
    );

    // Clear in-order and re-append to keep sort
    for (const doc of docs) {
      let item = existing.get(doc.id);
      if (!item) {
        item = createDocItem(doc);
      } else {
        populateDocItem(item, doc);
        existing.delete(doc.id);
      }
      docList.appendChild(item);
    }

    for (const el of existing.values()) el.remove();
  }

  function createDocItem(doc) {
    const item = document.createElement('div');
    item.className = 'doc-item';
    item.dataset.docId = doc.id;

    item.addEventListener('click', (e) => {
      if (e.target.closest('.doc-item-delete')) return;
      const current = AppState.documents.get(item.dataset.docId);
      if (!current) return;
      if (current.status !== 'ready') {
        Toast.show('Still processing — please wait', 'info', 2000);
        return;
      }
      selectDocument(current.id);
    });

    populateDocItem(item, doc);
    return item;
  }

  function populateDocItem(item, doc) {
    const isActive = AppState.activeDocumentId === doc.id;
    item.classList.toggle('active', isActive);
    item.innerHTML = `
      <div class="doc-item-icon">${UploadManager.getFileIcon(doc.name)}</div>
      <div class="doc-item-info">
        <div class="doc-item-name" title="${escapeAttr(doc.name)}">${escapeHtml(doc.name)}</div>
        <div class="doc-item-meta">
          ${getStatusBadge(doc.status)}
          <span class="sep">·</span>
          <span>${UploadManager.formatBytes(doc.size)}</span>
        </div>
      </div>
      <button class="doc-item-delete" title="Delete document" aria-label="Delete ${escapeAttr(doc.name)}">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round">
          <polyline points="3 6 5 6 21 6"/>
          <path d="M19 6l-1 14a2 2 0 01-2 2H8a2 2 0 01-2-2L5 6"/>
        </svg>
      </button>
    `;
    wireDeleteBtn(item, doc.id);
  }

  function wireDeleteBtn(item, docId) {
    const btn = item.querySelector('.doc-item-delete');
    if (!btn) return;
    btn.addEventListener('click', async (e) => {
      e.stopPropagation();
      if (!confirm('Delete this document? This cannot be undone.')) return;
      try {
        await API.deleteDocument(docId);
        AppState.documents.delete(docId);
        if (AppState.activeDocumentId === docId) showWelcome();
        renderDocumentList();
        Toast.show('Document deleted', 'info');
      } catch (err) {
        Toast.show(`Delete failed: ${err.message}`, 'error');
      }
    });
  }

  function getStatusBadge(status) {
    if (status === 'processing') {
      return `<span class="doc-status-badge processing"><span class="dot"></span>Processing</span>`;
    }
    if (status === 'error') {
      return `<span class="doc-status-badge error"><span class="dot"></span>Error</span>`;
    }
    return `<span class="doc-status-badge"><span class="dot"></span>Ready</span>`;
  }

  function escapeHtml(str) {
    const d = document.createElement('div');
    d.appendChild(document.createTextNode(str ?? ''));
    return d.innerHTML;
  }

  function escapeAttr(str) {
    return String(str ?? '').replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }

  // ── Health ───────────────────────────────────────────────────
  async function checkHealth() {
    statusDot.className = 'status-dot checking';
    statusText.textContent = 'Checking…';
    try {
      const { status } = await API.healthCheck();
      const ok = status.chromadb === 'ok' && (status.openai || status.gemini);
      statusDot.className = `status-dot ${ok ? 'ok' : 'error'}`;
      if (ok) {
        const primary = status.openai ? 'OpenAI' : 'Gemini';
        const fallback = status.openai && status.gemini ? ' + Gemini' : '';
        statusText.textContent = `${primary}${fallback}`;
      } else {
        const issues = [];
        if (status.chromadb !== 'ok') issues.push('ChromaDB');
        if (!status.openai && !status.gemini) issues.push('No API key');
        statusText.textContent = issues.join(', ') || 'Degraded';
      }
    } catch {
      statusDot.className = 'status-dot error';
      statusText.textContent = 'Offline';
    }
  }

  // ── EventBus ─────────────────────────────────────────────────
  EventBus.on('documentAdded', (doc) => {
    AppState.documents.set(doc.id, doc);
    renderDocumentList();
  });

  EventBus.on('documentUpdated', (doc) => {
    AppState.documents.set(doc.id, doc);
    renderDocumentList();
    if (AppState.activeDocumentId === doc.id) {
      showChat(doc);
    }
  });

  EventBus.on('documentsLoaded', () => {
    renderDocumentList();
  });

  EventBus.on('documentReady', (doc) => {
    selectDocument(doc.id);
  });

  // ── Toast ────────────────────────────────────────────────────
  window.Toast = {
    ICONS: { success: '✓', error: '✕', info: 'i', warning: '!' },

    show(message, type = 'info', duration = 3600) {
      const container = document.getElementById('toast-container');
      const toast = document.createElement('div');
      toast.className = `toast ${type}`;
      toast.innerHTML = `
        <span class="toast-icon">${this.ICONS[type] || 'i'}</span>
        <span class="toast-msg">${escapeHtml(message)}</span>
      `;
      container.appendChild(toast);

      setTimeout(() => {
        toast.classList.add('toast-out');
        toast.addEventListener('animationend', () => toast.remove(), { once: true });
      }, duration);
    },
  };

  // ── Init ─────────────────────────────────────────────────────
  async function init() {
    await UploadManager.loadDocuments();
    checkHealth();
    setInterval(checkHealth, 60_000);
  }

  init();
})();
