/**
 * Application state — single source of truth.
 * All modules read from and write to this object.
 */
window.AppState = {
  /** @type {string|null} Currently selected document ID */
  activeDocumentId: null,

  /** @type {Map<string, object>} documentId → document object */
  documents: new Map(),

  /** @type {Array<{role: 'user'|'assistant', content: string, time: Date}>} */
  chatHistory: [],

  /** Whether the AI is currently generating a response */
  isStreaming: false,

  /** Active polling intervals: documentId → intervalId */
  pollingIntervals: new Map(),
};

/**
 * Simple event bus for cross-module communication.
 */
window.EventBus = {
  _listeners: {},

  on(event, fn) {
    if (!this._listeners[event]) this._listeners[event] = [];
    this._listeners[event].push(fn);
  },

  off(event, fn) {
    if (!this._listeners[event]) return;
    this._listeners[event] = this._listeners[event].filter((f) => f !== fn);
  },

  emit(event, data) {
    (this._listeners[event] || []).forEach((fn) => fn(data));
  },
};
