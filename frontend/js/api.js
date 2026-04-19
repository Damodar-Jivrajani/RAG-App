/**
 * API client — all fetch calls live here.
 */
window.API = {
  BASE: '/api',

  /** Wrapper with unified error handling */
  async _fetch(path, options = {}) {
    const res = await fetch(`${this.BASE}${path}`, options);
    if (!res.ok) {
      let msg = `HTTP ${res.status}`;
      try {
        const body = await res.json();
        msg = body?.error?.message || msg;
      } catch { /* ignore */ }
      const err = new Error(msg);
      err.status = res.status;
      throw err;
    }
    return res.json();
  },

  // ── Documents ────────────────────────────────────────────────

  /** List all documents */
  async listDocuments() {
    return this._fetch('/documents');
  },

  /** Get single document */
  async getDocument(id) {
    return this._fetch(`/upload/status/${id}`);
  },

  /** Upload a file — returns the initial document record */
  async uploadFile(file, onProgress) {
    return new Promise((resolve, reject) => {
      const formData = new FormData();
      formData.append('file', file);

      const xhr = new XMLHttpRequest();

      xhr.upload.addEventListener('progress', (e) => {
        if (e.lengthComputable && onProgress) {
          onProgress(Math.round((e.loaded / e.total) * 100));
        }
      });

      xhr.addEventListener('load', () => {
        if (xhr.status === 202 || xhr.status === 200) {
          try {
            resolve(JSON.parse(xhr.responseText));
          } catch {
            reject(new Error('Invalid response from server'));
          }
        } else {
          try {
            const body = JSON.parse(xhr.responseText);
            reject(new Error(body?.error?.message || `Upload failed (${xhr.status})`));
          } catch {
            reject(new Error(`Upload failed (${xhr.status})`));
          }
        }
      });

      xhr.addEventListener('error', () => reject(new Error('Network error during upload')));
      xhr.addEventListener('abort', () => reject(new Error('Upload aborted')));

      xhr.open('POST', `${this.BASE}/upload`);
      xhr.send(formData);
    });
  },

  /** Poll document status until ready/error */
  async pollDocumentStatus(id) {
    return this._fetch(`/upload/status/${id}`);
  },

  /** Delete a document */
  async deleteDocument(id) {
    return this._fetch(`/upload/${id}`, { method: 'DELETE' });
  },

  // ── Health ───────────────────────────────────────────────────

  async healthCheck() {
    return this._fetch('/documents/system/health');
  },

  // ── Chat (streaming) ─────────────────────────────────────────

  /**
   * Send a chat message and stream the response via fetch ReadableStream.
   *
   * @param {string}   documentId
   * @param {string}   message
   * @param {Array}    history
   * @param {Function} onChunk     - Called with each text chunk: (text, provider) => void
   * @param {Function} onDone      - Called when stream ends: (provider) => void
   * @param {Function} onError     - Called on error: (message) => void
   * @param {AbortSignal} signal   - Optional abort signal
   */
  async streamChat(documentId, message, history, { onChunk, onDone, onError, signal }) {
    let response;
    try {
      response = await fetch(`${this.BASE}/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ documentId, message, history }),
        signal,
      });
    } catch (err) {
      if (err.name === 'AbortError') return;
      onError?.(err.message || 'Network error');
      return;
    }

    if (!response.ok) {
      let msg = `HTTP ${response.status}`;
      try {
        const body = await response.json();
        msg = body?.error?.message || msg;
      } catch { /* ignore */ }
      onError?.(msg);
      return;
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';
    let provider = null;

    try {
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });

        // Process complete SSE lines
        const lines = buffer.split('\n');
        buffer = lines.pop() ?? ''; // keep incomplete line

        for (const line of lines) {
          if (!line.startsWith('data: ')) continue;
          const raw = line.slice(6).trim();
          if (!raw) continue;

          try {
            const parsed = JSON.parse(raw);

            if (parsed.error) {
              onError?.(parsed.error);
              return;
            }

            if (parsed.providerSwitch) {
              provider = parsed.providerSwitch;
              continue;
            }

            if (parsed.done) {
              provider = parsed.provider || provider;
              onDone?.(provider);
              return;
            }

            if (parsed.content) {
              if (parsed.provider) provider = parsed.provider;
              onChunk?.(parsed.content, provider);
            }
          } catch { /* skip malformed SSE line */ }
        }
      }

      // Handle any remaining buffer
      if (buffer.startsWith('data: ')) {
        try {
          const parsed = JSON.parse(buffer.slice(6));
          if (parsed.done) onDone?.(parsed.provider || provider);
        } catch { /* ignore */ }
      }
    } catch (err) {
      if (err.name === 'AbortError') return;
      onError?.(err.message || 'Stream read error');
    }
  },
};
