/**
 * Upload module — handles file selection, drag & drop, upload progress,
 * and document status polling.
 */
window.UploadManager = (() => {
  const POLL_INTERVAL_MS = 2000;
  const MAX_POLL_ATTEMPTS = 60;

  // SVG file-type icons (stroke inherits currentColor)
  const FILE_ICONS = {
    pdf: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z"/><polyline points="14 2 14 8 20 8"/><path d="M9 15h6M9 18h4"/></svg>`,
    docx: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="8" y1="13" x2="16" y2="13"/><line x1="8" y1="17" x2="13" y2="17"/></svg>`,
    xlsx: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z"/><polyline points="14 2 14 8 20 8"/><path d="M9 13l2 2 4-4M9 18h6"/></svg>`,
    pptx: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z"/><polyline points="14 2 14 8 20 8"/><circle cx="12" cy="15" r="2.5"/></svg>`,
    txt: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="8" y1="13" x2="16" y2="13"/><line x1="8" y1="17" x2="14" y2="17"/></svg>`,
    csv: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="8" y1="13" x2="16" y2="13"/><line x1="8" y1="17" x2="16" y2="17"/><line x1="12" y1="10" x2="12" y2="20"/></svg>`,
  };

  const EXT_ALIASES = { doc: 'docx', xls: 'xlsx', ppt: 'pptx' };

  function getFileIcon(filename) {
    const raw = filename.split('.').pop()?.toLowerCase() || '';
    const ext = EXT_ALIASES[raw] || raw;
    return FILE_ICONS[ext] || FILE_ICONS.txt;
  }

  function formatBytes(bytes) {
    if (bytes == null) return '';
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  }

  // ── DOM refs ─────────────────────────────────────────────────
  const modal = document.getElementById('upload-modal');
  const modalClose = document.getElementById('modal-close');
  const dropZone = document.getElementById('drop-zone');
  const fileInput = document.getElementById('file-input');
  const dropZoneContent = document.getElementById('drop-zone-content');
  const uploadProgress = document.getElementById('upload-progress');
  const upFileName = document.getElementById('up-file-name');
  const upFileSize = document.getElementById('up-file-size');
  const upFileIcon = document.getElementById('up-file-icon');
  const progressBar = document.getElementById('progress-bar');
  const upStatus = document.getElementById('up-status');

  // ── Open / Close ─────────────────────────────────────────────
  function openModal() {
    modal.classList.remove('hidden');
    resetModal();
  }

  function closeModal() {
    modal.classList.add('hidden');
  }

  function resetModal() {
    dropZone.classList.remove('hidden');
    uploadProgress.classList.add('hidden');
    progressBar.style.width = '0%';
    progressBar.style.background = '';
    upStatus.textContent = 'Uploading…';
    upStatus.className = 'up-status';
    fileInput.value = '';
  }

  // ── Drag & Drop ──────────────────────────────────────────────
  dropZone.addEventListener('dragover', (e) => {
    e.preventDefault();
    dropZone.classList.add('drag-over');
  });

  dropZone.addEventListener('dragleave', () => {
    dropZone.classList.remove('drag-over');
  });

  dropZone.addEventListener('drop', (e) => {
    e.preventDefault();
    dropZone.classList.remove('drag-over');
    const file = e.dataTransfer?.files?.[0];
    if (file) handleFile(file);
  });

  fileInput.addEventListener('change', () => {
    const file = fileInput.files?.[0];
    if (file) handleFile(file);
  });

  modalClose.addEventListener('click', closeModal);
  modal.addEventListener('click', (e) => {
    if (e.target === modal) closeModal();
  });
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && !modal.classList.contains('hidden')) closeModal();
  });

  // ── File handling ────────────────────────────────────────────
  async function handleFile(file) {
    dropZone.classList.add('hidden');
    uploadProgress.classList.remove('hidden');
    upFileName.textContent = file.name;
    upFileSize.textContent = formatBytes(file.size);
    upFileIcon.innerHTML = getFileIcon(file.name);
    progressBar.style.width = '0%';
    upStatus.textContent = 'Uploading…';
    upStatus.className = 'up-status';

    let uploadResult;
    try {
      uploadResult = await API.uploadFile(file, (pct) => {
        progressBar.style.width = `${pct}%`;
      });
    } catch (err) {
      upStatus.textContent = `Upload failed: ${err.message}`;
      upStatus.className = 'up-status error';
      progressBar.style.width = '100%';
      progressBar.style.background = 'var(--danger)';
      Toast.show(err.message, 'error');
      return;
    }

    const doc = uploadResult.document;

    AppState.documents.set(doc.id, doc);
    EventBus.emit('documentAdded', doc);

    upStatus.textContent = 'Processing & indexing…';
    progressBar.style.width = '100%';

    const finalDoc = await pollUntilReady(doc.id);

    closeModal();

    // Auto-open the chat for freshly ingested docs so the user can
    // start asking questions without hunting for the sidebar entry.
    if (finalDoc && finalDoc.status === 'ready') {
      EventBus.emit('documentReady', finalDoc);
    }
  }

  async function pollUntilReady(documentId) {
    let attempts = 0;

    return new Promise((resolve) => {
      const intervalId = setInterval(async () => {
        attempts++;
        if (attempts > MAX_POLL_ATTEMPTS) {
          clearInterval(intervalId);
          AppState.pollingIntervals.delete(documentId);
          Toast.show('Document processing timed out', 'warning');
          resolve();
          return;
        }

        try {
          const result = await API.pollDocumentStatus(documentId);
          const updated = result.document;

          AppState.documents.set(documentId, updated);
          EventBus.emit('documentUpdated', updated);

          if (updated.status === 'ready') {
            clearInterval(intervalId);
            AppState.pollingIntervals.delete(documentId);
            Toast.show(`"${updated.name}" is ready`, 'success');
            resolve(updated);
          } else if (updated.status === 'error') {
            clearInterval(intervalId);
            AppState.pollingIntervals.delete(documentId);
            Toast.show(`Processing failed: ${updated.error || 'unknown error'}`, 'error');
            resolve(updated);
          }
        } catch { /* transient — retry */ }
      }, POLL_INTERVAL_MS);

      AppState.pollingIntervals.set(documentId, intervalId);
    });
  }

  async function loadDocuments() {
    try {
      const result = await API.listDocuments();
      for (const doc of result.documents || []) {
        AppState.documents.set(doc.id, doc);
      }
      EventBus.emit('documentsLoaded', result.documents || []);
    } catch (err) {
      console.warn('Could not load documents:', err.message);
    }
  }

  return { openModal, closeModal, loadDocuments, getFileIcon, formatBytes };
})();
