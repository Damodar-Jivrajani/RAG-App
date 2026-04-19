/**
 * Chat module — renders messages, handles streaming, manages history,
 * and shows an empty-chat state with suggested prompts.
 */
window.ChatManager = (() => {
  const messagesInner = document.getElementById('messages-inner');
  const messagesContainer = document.getElementById('messages-container');
  const chatInput = document.getElementById('chat-input');
  const sendBtn = document.getElementById('send-btn');
  const charCount = document.getElementById('char-count');
  const providerName = document.getElementById('provider-name');
  const providerBadge = document.getElementById('provider-badge');
  const clearChatBtn = document.getElementById('clear-chat-btn');

  let abortController = null;

  const SUGGESTED_PROMPTS = [
    { label: 'Summarize this document', text: 'Give me a concise summary of this document.' },
    { label: 'Key takeaways',            text: 'What are the key takeaways or main points?' },
    { label: 'Find action items',        text: 'List any action items, decisions, or next steps mentioned.' },
    { label: 'Explain like I am new',    text: 'Explain the main ideas in plain language for someone unfamiliar with the topic.' },
  ];

  // ── Markdown ─────────────────────────────────────────────────
  function renderMarkdown(text) {
    if (typeof marked === 'undefined') return escapeHtml(text);
    const html = marked.parse(text, { breaks: true, gfm: true });
    return typeof DOMPurify !== 'undefined'
      ? DOMPurify.sanitize(html, { USE_PROFILES: { html: true } })
      : html;
  }

  function escapeHtml(text) {
    const div = document.createElement('div');
    div.appendChild(document.createTextNode(text ?? ''));
    return div.innerHTML;
  }

  function formatTime(date) {
    return (date || new Date()).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  }

  // ── Scroll ───────────────────────────────────────────────────
  function scrollToBottom(behavior = 'smooth') {
    messagesContainer.scrollTo({ top: messagesContainer.scrollHeight, behavior });
  }

  function isNearBottom() {
    const { scrollTop, scrollHeight, clientHeight } = messagesContainer;
    return scrollHeight - scrollTop - clientHeight < 140;
  }

  // ── Empty state ──────────────────────────────────────────────
  function showEmptyState() {
    const doc = AppState.documents.get(AppState.activeDocumentId);
    const docName = doc?.name || 'this document';
    messagesInner.innerHTML = `
      <div class="chat-empty">
        <div class="chat-empty-icon">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round">
            <path d="M21 15a2 2 0 01-2 2H7l-4 4V5a2 2 0 012-2h14a2 2 0 012 2z"/>
          </svg>
        </div>
        <h3>Ready when you are</h3>
        <p>Ask anything about <strong>${escapeHtml(docName)}</strong>. Try one of these to get started:</p>
        <div class="suggested-prompts">
          ${SUGGESTED_PROMPTS.map((p, i) => `
            <button class="suggested-prompt" data-prompt-idx="${i}">${escapeHtml(p.label)}</button>
          `).join('')}
        </div>
      </div>
    `;

    messagesInner.querySelectorAll('.suggested-prompt').forEach((btn) => {
      btn.addEventListener('click', () => {
        const idx = Number(btn.dataset.promptIdx);
        const prompt = SUGGESTED_PROMPTS[idx];
        if (!prompt) return;
        chatInput.value = prompt.text;
        chatInput.dispatchEvent(new Event('input'));
        chatInput.focus();
      });
    });
  }

  function hideEmptyState() {
    const empty = messagesInner.querySelector('.chat-empty');
    if (empty) empty.remove();
  }

  // ── Messages ─────────────────────────────────────────────────
  function avatarFor(role) {
    return role === 'user' ? 'You' : 'AI';
  }

  function roleLabel(role) {
    return role === 'user' ? 'You' : 'Assistant';
  }

  function createMessageEl(role, content, time) {
    const el = document.createElement('div');
    el.className = `message ${role}`;

    el.innerHTML = `
      <div class="message-avatar">${avatarFor(role).charAt(0)}</div>
      <div class="message-body">
        <div class="message-head">
          <span class="message-role">${roleLabel(role)}</span>
          <span class="message-time">${formatTime(time)}</span>
        </div>
        <div class="message-content"></div>
      </div>
    `;

    const contentEl = el.querySelector('.message-content');
    if (content) {
      contentEl.innerHTML = role === 'assistant' ? renderMarkdown(content) : escapeHtml(content);
      if (role === 'assistant') highlightCode(contentEl);
    }
    return el;
  }

  function highlightCode(el) {
    if (typeof hljs === 'undefined') return;
    el.querySelectorAll('pre code').forEach((block) => hljs.highlightElement(block));
  }

  function appendMessage(role, content, time) {
    hideEmptyState();
    const el = createMessageEl(role, content, time);
    messagesInner.appendChild(el);
    scrollToBottom();
    return el;
  }

  // ── Typing indicator ─────────────────────────────────────────
  let typingEl = null;

  function showTypingIndicator() {
    hideEmptyState();
    typingEl = document.createElement('div');
    typingEl.className = 'message assistant';
    typingEl.innerHTML = `
      <div class="message-avatar">A</div>
      <div class="message-body">
        <div class="message-head">
          <span class="message-role">Assistant</span>
        </div>
        <div class="typing-indicator">
          <div class="typing-dot"></div>
          <div class="typing-dot"></div>
          <div class="typing-dot"></div>
        </div>
      </div>
    `;
    messagesInner.appendChild(typingEl);
    scrollToBottom();
  }

  function removeTypingIndicator() {
    if (typingEl) {
      typingEl.remove();
      typingEl = null;
    }
  }

  // ── Streaming ────────────────────────────────────────────────
  function startStreamMessage(time) {
    removeTypingIndicator();

    const el = document.createElement('div');
    el.className = 'message assistant';
    el.innerHTML = `
      <div class="message-avatar">A</div>
      <div class="message-body">
        <div class="message-head">
          <span class="message-role">Assistant</span>
          <span class="message-time">${formatTime(time)}</span>
        </div>
        <div class="message-content"><span class="stream-cursor"></span></div>
      </div>
    `;
    messagesInner.appendChild(el);
    scrollToBottom();
    return el;
  }

  let streamBuffer = '';
  let streamEl = null;
  let renderPending = false;

  function appendStreamChunk(el, chunk) {
    streamBuffer += chunk;
    if (!renderPending) {
      renderPending = true;
      requestAnimationFrame(() => {
        if (!streamEl) { renderPending = false; return; }
        const contentEl = streamEl.querySelector('.message-content');
        contentEl.innerHTML = renderMarkdown(streamBuffer) + '<span class="stream-cursor"></span>';
        highlightCode(contentEl);
        if (isNearBottom()) scrollToBottom('instant');
        renderPending = false;
      });
    }
  }

  function finalizeStreamMessage(el) {
    const contentEl = el.querySelector('.message-content');
    contentEl.innerHTML = renderMarkdown(streamBuffer);
    highlightCode(contentEl);
    scrollToBottom();
    const result = streamBuffer;
    streamBuffer = '';
    streamEl = null;
    renderPending = false;
    return result;
  }

  // ── Send ─────────────────────────────────────────────────────
  async function sendMessage() {
    if (AppState.isStreaming) return;

    const text = chatInput.value.trim();
    if (!text || !AppState.activeDocumentId) return;

    chatInput.value = '';
    autoResize();
    updateCharCount();
    setSendEnabled(false);

    const userTime = new Date();
    appendMessage('user', text, userTime);
    AppState.chatHistory.push({ role: 'user', content: text });

    AppState.isStreaming = true;
    abortController = new AbortController();

    showTypingIndicator();

    const aiTime = new Date();
    const historyForRequest = AppState.chatHistory.slice(0, -1);

    await new Promise((r) => setTimeout(r, 80));

    streamEl = startStreamMessage(aiTime);
    streamBuffer = '';

    let finalProvider = null;

    await API.streamChat(
      AppState.activeDocumentId,
      text,
      historyForRequest,
      {
        signal: abortController.signal,
        onChunk(chunk, provider) {
          if (provider) {
            finalProvider = provider;
            updateProviderBadge(provider);
          }
          appendStreamChunk(streamEl, chunk);
        },
        onDone(provider) {
          finalProvider = provider || finalProvider;
        },
        onError(errMsg) {
          removeTypingIndicator();
          if (streamEl) {
            const contentEl = streamEl.querySelector('.message-content');
            contentEl.innerHTML = streamBuffer
              ? renderMarkdown(streamBuffer)
              : `<span style="color:var(--danger)">${escapeHtml(errMsg)}</span>`;
          }
          AppState.chatHistory.push({ role: 'assistant', content: `[Error: ${errMsg}]` });
          Toast.show(errMsg, 'error');
        },
      },
    );

    if (streamEl) {
      const assistantContent = finalizeStreamMessage(streamEl);
      if (assistantContent) {
        AppState.chatHistory.push({ role: 'assistant', content: assistantContent });
      }
    }

    AppState.isStreaming = false;
    abortController = null;
    if (finalProvider) updateProviderBadge(finalProvider);
    setSendEnabled(chatInput.value.trim().length > 0);
  }

  function abortStream() {
    if (abortController) {
      abortController.abort();
      abortController = null;
    }
  }

  // ── Input helpers ────────────────────────────────────────────
  function updateCharCount() {
    const len = chatInput.value.length;
    charCount.textContent = `${len} / 4096`;
    charCount.className = 'char-count';
    if (len > 3800) charCount.classList.add('at-limit');
    else if (len > 3000) charCount.classList.add('near-limit');
    setSendEnabled(len > 0 && !!AppState.activeDocumentId && !AppState.isStreaming);
  }

  function setSendEnabled(enabled) {
    sendBtn.disabled = !enabled;
  }

  function autoResize() {
    chatInput.style.height = 'auto';
    chatInput.style.height = `${Math.min(chatInput.scrollHeight, 200)}px`;
  }

  // ── Provider badge ───────────────────────────────────────────
  function updateProviderBadge(provider) {
    const label = provider === 'openai' ? 'OpenAI'
                : provider === 'gemini' ? 'Gemini'
                : provider || '—';
    providerName.textContent = label;
    providerBadge.classList.remove('provider-openai', 'provider-gemini');
    if (provider === 'openai') providerBadge.classList.add('provider-openai');
    else if (provider === 'gemini') providerBadge.classList.add('provider-gemini');
  }

  // ── Clear ────────────────────────────────────────────────────
  function clearConversation() {
    if (AppState.isStreaming) {
      abortStream();
      AppState.isStreaming = false;
    }
    AppState.chatHistory = [];
    messagesInner.innerHTML = '';
    if (AppState.activeDocumentId) showEmptyState();
    setSendEnabled(chatInput.value.trim().length > 0 && !!AppState.activeDocumentId);
  }

  // ── Events ───────────────────────────────────────────────────
  chatInput.addEventListener('input', () => {
    updateCharCount();
    autoResize();
  });

  chatInput.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      if (!sendBtn.disabled) sendMessage();
    }
  });

  sendBtn.addEventListener('click', sendMessage);
  clearChatBtn.addEventListener('click', clearConversation);

  return {
    clearConversation,
    setSendEnabled,
    updateProviderBadge,
    appendMessage,
    abortStream,
    showEmptyState,
  };
})();
