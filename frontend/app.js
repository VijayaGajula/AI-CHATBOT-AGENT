/* ─────────────────────────────────────────────────────────────────────────────
   CoreBot Chatbot Logic (app.js)
   Handles State, DOM Interactions, REST APIs, and custom Markdown rendering
   ───────────────────────────────────────────────────────────────────────────── */

// --- API Configuration ---
const API_BASE = window.location.origin.includes('localhost:5000') 
  ? '/api' 
  : 'http://localhost:5000/api';

// --- State Store ---
const state = {
  currentSessionId: null,
  sessions: [],
  isLoading: false,
  isConnected: false,
  healthCheckInterval: null,
  attachedFiles: []   // [{ filename, full_content, size_bytes }, ...]
};

// --- DOM Cache ---
const DOM = {
  app: document.getElementById('app'),
  sidebar: document.getElementById('sidebar'),
  sidebarToggle: document.getElementById('sidebarToggle'),
  newChatBtn: document.getElementById('newChatBtn'),
  sessionSearch: document.getElementById('sessionSearch'),
  searchClearBtn: document.getElementById('searchClearBtn'),
  sessionsList: document.getElementById('sessionsList'),
  exportBtn: document.getElementById('exportBtn'),
  statusDot: document.getElementById('statusDot'),
  statusText: document.getElementById('statusText'),
  chatTitle: document.getElementById('chatTitle'),
  chatSubtitle: document.getElementById('chatSubtitle'),
  modelBadge: document.querySelector('.model-badge'),
  clearChatBtn: document.getElementById('clearChatBtn'),
  messagesContainer: document.getElementById('messagesContainer'),
  welcomeScreen: document.getElementById('welcomeScreen'),
  messageInput: document.getElementById('messageInput'),
  sendBtn: document.getElementById('sendBtn'),
  charCount: document.getElementById('charCount'),
  toastContainer: document.getElementById('toastContainer'),
  attachBtn: document.getElementById('attachBtn'),
  fileInput: document.getElementById('fileInput'),
  folderBtn: document.getElementById('folderBtn'),
  folderInput: document.getElementById('folderInput'),
  attachedFilesEl: document.getElementById('attachedFiles')
};

// ─── Initialization ──────────────────────────────────────────────────────────

document.addEventListener('DOMContentLoaded', () => {
  initApp();
});

function initApp() {
  // Bind Event Listeners
  DOM.newChatBtn.addEventListener('click', startNewChat);
  DOM.sendBtn.addEventListener('click', handleSend);
  DOM.messageInput.addEventListener('input', handleInputResize);
  DOM.messageInput.addEventListener('keydown', handleKeyDown);
  DOM.exportBtn.addEventListener('click', handleExport);
  DOM.sessionSearch.addEventListener('input', handleSessionSearch);
  DOM.clearChatBtn.addEventListener('click', handleClearCurrentChat);

  // Search clear button
  if (DOM.searchClearBtn) {
    DOM.searchClearBtn.addEventListener('click', () => {
      DOM.sessionSearch.value = '';
      DOM.searchClearBtn.style.display = 'none';
      renderSessionsList('');
      DOM.sessionSearch.focus();
    });
  }

  // File upload
  DOM.attachBtn.addEventListener('click', () => DOM.fileInput.click());
  DOM.fileInput.addEventListener('change', handleFileSelected);

  // Folder upload
  if (DOM.folderBtn) DOM.folderBtn.addEventListener('click', () => DOM.folderInput.click());
  if (DOM.folderInput) DOM.folderInput.addEventListener('change', handleFolderSelected);
  
  if (DOM.sidebarToggle) {
    DOM.sidebarToggle.addEventListener('click', toggleMobileSidebar);
  }

  // Suggestion Cards click handler
  document.querySelectorAll('.suggestion-card').forEach(card => {
    card.addEventListener('click', () => {
      const suggestion = card.getAttribute('data-suggestion');
      if (suggestion) {
        DOM.messageInput.value = suggestion;
        handleInputResize();
        handleSend();
      }
    });
  });

  // Start connection status monitoring
  checkHealth();
  state.healthCheckInterval = setInterval(checkHealth, 10000);

  // Initial load
  loadSessions();
}

// ─── Connection & API Health ────────────────────────────────────────────────

async function checkHealth() {
  try {
    const res = await fetch(`${API_BASE}/health`);
    if (res.ok) {
      setConnectionStatus(true);
    } else {
      setConnectionStatus(false);
    }
  } catch (err) {
    setConnectionStatus(false);
  }
}

function setConnectionStatus(connected) {
  state.isConnected = connected;
  if (connected) {
    DOM.statusDot.classList.add('connected');
    DOM.statusText.textContent = 'Connected';
    if (DOM.modelBadge) DOM.modelBadge.classList.remove('offline');
  } else {
    DOM.statusDot.classList.remove('connected');
    DOM.statusText.textContent = 'Offline';
    if (DOM.modelBadge) DOM.modelBadge.classList.add('offline');
  }
}

// ─── Session Management ──────────────────────────────────────────────────────

async function loadSessions() {
  try {
    const res = await fetch(`${API_BASE}/sessions`);
    if (!res.ok) throw new Error('Failed to load sessions');
    state.sessions = await res.json();
    renderSessionsList();
  } catch (err) {
    console.error('Error loading sessions:', err);
    showToast('Failed to load session history', 'error');
  }
}

function renderSessionsList(filterQuery = '') {
  DOM.sessionsList.innerHTML = '';
  
  const filtered = state.sessions.filter(s => {
    const query = filterQuery.toLowerCase();
    const idMatch = s.session_id.toLowerCase().includes(query);
    const msgMatch = s.first_message && s.first_message.toLowerCase().includes(query);
    return idMatch || msgMatch;
  });

  if (filtered.length === 0) {
    DOM.sessionsList.innerHTML = `
      <div class="no-sessions-msg">
        No chats found.<br>Start messaging to create a new session.
      </div>
    `;
    return;
  }

  filtered.forEach(session => {
    const isActive = session.session_id === state.currentSessionId;
    const date = new Date(session.last_active);
    const dateStr = date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) + ' ' + date.toLocaleDateString([], { month: 'short', day: 'numeric' });
    
    // Create card item
    const item = document.createElement('div');
    item.className = `session-item ${isActive ? 'active' : ''}`;
    item.setAttribute('role', 'listitem');
    item.setAttribute('data-id', session.session_id);
    
    // Session Details
    const details = document.createElement('div');
    details.className = 'session-details';
    
    const title = document.createElement('div');
    title.className = 'session-title';
    title.textContent = session.first_message || `Session ${session.session_id.substring(0, 8)}`;
    
    const meta = document.createElement('div');
    meta.className = 'session-meta';
    
    const count = document.createElement('span');
    count.className = 'session-msg-count';
    count.textContent = `${session.message_count} msg`;
    
    const time = document.createElement('span');
    time.textContent = dateStr;
    
    meta.appendChild(count);
    meta.appendChild(time);
    details.appendChild(title);
    details.appendChild(meta);
    item.appendChild(details);
    
    // Delete Button
    const delBtn = document.createElement('button');
    delBtn.className = 'session-delete-btn';
    delBtn.setAttribute('title', 'Delete conversation');
    delBtn.setAttribute('aria-label', 'Delete conversation');
    delBtn.innerHTML = `
      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <polyline points="3 6 5 6 21 6"></polyline>
        <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"></path>
      </svg>
    `;
    delBtn.addEventListener('click', (e) => {
      e.stopPropagation();
      deleteSession(session.session_id);
    });
    
    item.appendChild(delBtn);
    
    // Main item select click
    item.addEventListener('click', () => {
      if (state.currentSessionId !== session.session_id) {
        loadSessionHistory(session.session_id);
      }
    });
    
    DOM.sessionsList.appendChild(item);
  });
}

function handleSessionSearch(e) {
  const val = e.target.value;
  if (DOM.searchClearBtn) {
    DOM.searchClearBtn.style.display = val.length ? 'flex' : 'none';
  }
  renderSessionsList(val);
}

function startNewChat() {
  state.currentSessionId = null;
  DOM.chatTitle.textContent = 'New Conversation';
  DOM.chatSubtitle.textContent = 'CoreBot AI · Gemini 3.1 Flash Lite';
  
  // Clear messages container and show welcome
  DOM.messagesContainer.innerHTML = '';
  DOM.messagesContainer.appendChild(DOM.welcomeScreen);
  DOM.welcomeScreen.style.display = 'flex';
  
  // Render sidebar active states
  document.querySelectorAll('.session-item').forEach(item => {
    item.classList.remove('active');
  });

  DOM.messageInput.value = '';
  handleInputResize();
  
  closeMobileSidebar();
}

async function loadSessionHistory(sessionId) {
  state.currentSessionId = sessionId;
  DOM.chatTitle.textContent = `Session ${sessionId.substring(0, 8)}`;
  DOM.chatSubtitle.textContent = 'CoreBot AI · Loading history…';
  
  // Update sidebar active class
  document.querySelectorAll('.session-item').forEach(item => {
    if (item.getAttribute('data-id') === sessionId) {
      item.classList.add('active');
    } else {
      item.classList.remove('active');
    }
  });

  try {
    const res = await fetch(`${API_BASE}/conversations?session_id=${sessionId}`);
    if (!res.ok) throw new Error('Failed to load session details');
    const conversations = await res.json();
    
    // Clear and hide welcome
    DOM.messagesContainer.innerHTML = '';
    DOM.welcomeScreen.style.display = 'none';
    
    // Render each conversation entry
    conversations.forEach(entry => {
      appendMessageUI('user', entry.user_message);
      appendMessageUI('bot', entry.bot_response);
    });
    
    if (conversations.length > 0) {
      DOM.chatTitle.textContent = conversations[0].user_message;
    }
    
    DOM.chatSubtitle.textContent = 'CoreBot AI · Gemini 3.1 Flash Lite';
    scrollToBottom();
  } catch (err) {
    console.error('Error loading session history:', err);
    showToast('Failed to load conversation history', 'error');
    DOM.chatSubtitle.textContent = 'CoreBot AI · Load Error';
  }
  
  closeMobileSidebar();
}

async function deleteSession(sessionId) {
  if (!confirm('Are you sure you want to delete this conversation? This action cannot be undone.')) {
    return;
  }
  
  try {
    const res = await fetch(`${API_BASE}/conversations/${sessionId}`, {
      method: 'DELETE'
    });
    if (!res.ok) throw new Error('Failed to delete session');
    showToast('Conversation deleted', 'success');
    
    // If deleted session was active, start a new chat
    if (state.currentSessionId === sessionId) {
      startNewChat();
    }
    
    loadSessions();
  } catch (err) {
    console.error('Error deleting session:', err);
    showToast('Failed to delete session', 'error');
  }
}

async function handleClearCurrentChat() {
  if (!state.currentSessionId) {
    // Current is empty, just reset fields
    startNewChat();
    return;
  }
  await deleteSession(state.currentSessionId);
}

// ─── Message Flow ───────────────────────────────────────────────────────────

async function handleSend() {
  const text = DOM.messageInput.value.trim();
  const hasFiles = state.attachedFiles.length > 0;

  if (!text && !hasFiles || state.isLoading) return;
  
  // Check backend status
  if (!state.isConnected) {
    showToast('Backend is offline. Please start your python server.', 'error');
    return;
  }

  state.isLoading = true;
  DOM.sendBtn.disabled = true;
  DOM.messageInput.disabled = true;
  
  // Build display text shown in the bubble
  const fileLabel = hasFiles
    ? (state.attachedFiles.length === 1
        ? `📎 ${state.attachedFiles[0].filename}`
        : `📁 ${state.attachedFiles.length} files attached`)
    : null;
  const displayText = text || fileLabel;

  // Build the full message context sent to Gemini
  let fullMessage = text;
  if (hasFiles) {
    const fileBlocks = state.attachedFiles.map(f =>
      `[File: ${f.filename} (${formatBytes(f.size_bytes)})]
${f.full_content}`
    ).join('\n\n---\n\n');
    fullMessage = text
      ? `${fileBlocks}\n\n---\n\nUser message: ${text}`
      : fileBlocks;
  }

  // Hide welcome screen
  DOM.welcomeScreen.style.display = 'none';
  
  // Show user message in UI
  appendMessageUI('user', displayText, hasFiles ? [...state.attachedFiles] : null);
  scrollToBottom();
  
  // Clear input and file attachments
  DOM.messageInput.value = '';
  handleInputResize();
  clearAllAttachedFiles();
  
  // Show typing indicator
  const typingIndicator = appendTypingIndicator();
  scrollToBottom();
  
  try {
    const res = await fetch(`${API_BASE}/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        message: fullMessage,
        session_id: state.currentSessionId,
        metadata: { client: 'web-frontend' }
      })
    });
    
    const data = await res.json();
    
    // Remove typing bubble
    typingIndicator.remove();
    
    if (!res.ok) {
      const errorMsg = data.error || 'Server error';
      throw new Error(errorMsg);
    }
    
    // Set session ID if it was newly created
    if (!state.currentSessionId) {
      state.currentSessionId = data.session_id;
      DOM.chatTitle.textContent = displayText;
    }
    
    // Render bot response
    appendMessageUI('bot', data.bot_response);
    scrollToBottom();
    
    // Refresh sessions list in sidebar
    await loadSessions();
  } catch (err) {
    typingIndicator.remove();
    console.error('Chat error:', err);
    
    // Render error message bubble in chat log
    appendMessageUI('bot', `⚠️ **Error**: ${err.message}`);
    showToast(`Error: ${err.message}`, 'error');
    scrollToBottom();
  } finally {
    state.isLoading = false;
    DOM.sendBtn.disabled = false;
    DOM.messageInput.disabled = false;
    DOM.messageInput.focus();
  }
}

// ─── DOM UI Helpers ──────────────────────────────────────────────────────────

function appendMessageUI(sender, text, fileAttachments = null) {
  const row = document.createElement('div');
  row.className = `message-row ${sender}`;
  
  const bubble = document.createElement('div');
  bubble.className = 'message-bubble';

  // If there are attached file chips, show them above the text
  if (fileAttachments && sender === 'user') {
    const files = Array.isArray(fileAttachments) ? fileAttachments : [fileAttachments];
    files.forEach(f => {
      const chip = document.createElement('div');
      chip.className = 'file-chip file-chip-sent';
      chip.innerHTML = `
        <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
          <path d="M21.44 11.05l-9.19 9.19a6 6 0 0 1-8.49-8.49l9.19-9.19a4 4 0 0 1 5.66 5.66l-9.2 9.19a2 2 0 0 1-2.83-2.83l8.49-8.48"/>
        </svg>
        <span>${escapeHtml(f.filename)}</span>
        <span class="file-chip-size">${formatBytes(f.size_bytes)}</span>
      `;
      bubble.appendChild(chip);
    });
  }
  
  if (sender === 'bot') {
    bubble.innerHTML = renderMarkdown(text);
  } else {
    if (text && (!fileAttachments || (text !== `📎 ${fileAttachments?.filename}` && text !== `📁 ${fileAttachments?.length} files attached`))) {
      const textNode = document.createElement('div');
      textNode.textContent = text;
      textNode.style.whiteSpace = 'pre-wrap';
      bubble.appendChild(textNode);
    } else if (!fileAttachments) {
      bubble.textContent = text;
      bubble.style.whiteSpace = 'pre-wrap';
    }
  }
  
  row.appendChild(bubble);
  DOM.messagesContainer.appendChild(row);
  return row;
}

function appendTypingIndicator() {
  const row = document.createElement('div');
  row.className = 'message-row bot';
  
  const bubble = document.createElement('div');
  bubble.className = 'message-bubble typing-bubble';
  bubble.innerHTML = `
    <span class="typing-dot"></span>
    <span class="typing-dot"></span>
    <span class="typing-dot"></span>
  `;
  
  row.appendChild(bubble);
  DOM.messagesContainer.appendChild(row);
  return row;
}

function scrollToBottom() {
  DOM.messagesContainer.scrollTop = DOM.messagesContainer.scrollHeight;
}

function handleInputResize() {
  const textarea = DOM.messageInput;
  textarea.style.height = 'auto';
  // Shrink or expand textarea dynamically based on scrollHeight
  textarea.style.height = `${textarea.scrollHeight - 4}px`;
  
  // Character Count
  const len = textarea.value.length;
  DOM.charCount.textContent = `${len} / 4000`;
  
  if (len > 3800) {
    DOM.charCount.style.color = '#ef4444';
  } else {
    DOM.charCount.style.color = 'var(--text-muted)';
  }
}

function handleKeyDown(e) {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault();
    handleSend();
  }
}

// ─── Export Logs ─────────────────────────────────────────────────────────────

function handleExport() {
  window.open(`${API_BASE}/conversations/export`, '_blank');
}

// ─── File Upload ─────────────────────────────────────────────────────────────

const ALLOWED_EXTS = new Set([
  'txt','md','csv','json','xml','yaml','yml',
  'py','js','ts','html','css','java','c','cpp',
  'h','go','rs','rb','php','sh','sql','pdf','log'
]);

function isAllowedFile(name) {
  const ext = name.includes('.') ? name.split('.').pop().toLowerCase() : '';
  return ALLOWED_EXTS.has(ext);
}

async function handleFileSelected(e) {
  const file = e.target.files[0];
  if (!file) return;
  DOM.fileInput.value = '';

  if (!state.isConnected) {
    showToast('Backend is offline — cannot upload files.', 'error');
    return;
  }

  // Show uploading chip
  showProgressChip(`Uploading ${file.name}…`);

  const formData = new FormData();
  formData.append('file', file);

  try {
    const res = await fetch(`${API_BASE}/upload`, { method: 'POST', body: formData });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || 'Upload failed');

    state.attachedFiles.push({
      filename:     data.filename,
      full_content: data.full_content,
      size_bytes:   data.size_bytes
    });

    renderAllChips();
    showToast(`📎 "${data.filename}" attached`, 'success');
    DOM.messageInput.focus();
  } catch (err) {
    console.error('Upload error:', err);
    showToast(`Upload failed: ${err.message}`, 'error');
    renderAllChips();
  }
}

async function handleFolderSelected(e) {
  const allFiles = Array.from(e.target.files || []);
  DOM.folderInput.value = '';

  if (!state.isConnected) {
    showToast('Backend is offline — cannot upload folder.', 'error');
    return;
  }

  const files = allFiles.filter(f => isAllowedFile(f.name));
  const skipped = allFiles.length - files.length;

  if (files.length === 0) {
    showToast('No supported files found in the selected folder.', 'error');
    return;
  }

  let done = 0;
  let failed = 0;

  for (const file of files) {
    showProgressChip(`Uploading ${done + 1} / ${files.length} — ${file.name}…`);

    const formData = new FormData();
    formData.append('file', file);

    try {
      const res = await fetch(`${API_BASE}/upload`, { method: 'POST', body: formData });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || 'Upload failed');

      state.attachedFiles.push({
        filename:     data.filename,
        full_content: data.full_content,
        size_bytes:   data.size_bytes
      });
      done++;
    } catch (err) {
      console.error(`Failed: ${file.name}`, err);
      failed++;
    }
  }

  renderAllChips();

  const msg = failed === 0
    ? `📁 ${done} file${done !== 1 ? 's' : ''} from folder attached${skipped ? ` (${skipped} skipped)` : ''}`
    : `📁 ${done} uploaded, ${failed} failed${skipped ? `, ${skipped} skipped` : ''}`;
  showToast(msg, failed === 0 ? 'success' : 'info');
  DOM.messageInput.focus();
}

function showProgressChip(label) {
  DOM.attachedFilesEl.innerHTML = '';
  // keep existing chips then add the spinner one
  renderAllChips(false);
  const chip = document.createElement('div');
  chip.className = 'file-chip uploading';
  chip.id = 'progressChip';
  chip.innerHTML = `<span class="chip-spinner"></span><span>${escapeHtml(label)}</span>`;
  DOM.attachedFilesEl.appendChild(chip);
}

function renderAllChips(clearProgress = true) {
  DOM.attachedFilesEl.innerHTML = '';
  state.attachedFiles.forEach((f, idx) => {
    const chip = document.createElement('div');
    chip.className = 'file-chip';
    chip.innerHTML = `
      <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <path d="M21.44 11.05l-9.19 9.19a6 6 0 0 1-8.49-8.49l9.19-9.19a4 4 0 0 1 5.66 5.66l-9.2 9.19a2 2 0 0 1-2.83-2.83l8.49-8.48"/>
      </svg>
      <span>${escapeHtml(f.filename)}</span>
      <span class="file-chip-size">${formatBytes(f.size_bytes)}</span>
      <button class="chip-remove" data-idx="${idx}" title="Remove" aria-label="Remove ${escapeHtml(f.filename)}">
        <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round">
          <line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/>
        </svg>
      </button>
    `;
    chip.querySelector('.chip-remove').addEventListener('click', () => removeAttachedFile(idx));
    DOM.attachedFilesEl.appendChild(chip);
  });
}

function removeAttachedFile(idx) {
  state.attachedFiles.splice(idx, 1);
  renderAllChips();
}

function clearAllAttachedFiles() {
  state.attachedFiles = [];
  DOM.attachedFilesEl.innerHTML = '';
}

function formatBytes(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

// ─── Mobile Sidebar Control ──────────────────────────────────────────────────

function toggleMobileSidebar() {
  const isOpen = DOM.app.classList.toggle('sidebar-open');
  DOM.sidebarToggle.setAttribute('aria-expanded', isOpen);
  
  if (isOpen) {
    // Tap on main overlay closes sidebar
    const overlayHandler = (e) => {
      if (!DOM.sidebar.contains(e.target) && !DOM.sidebarToggle.contains(e.target)) {
        DOM.app.classList.remove('sidebar-open');
        DOM.sidebarToggle.setAttribute('aria-expanded', 'false');
        document.removeEventListener('click', overlayHandler);
      }
    };
    // Defer adding listener to avoid instant fire
    setTimeout(() => document.addEventListener('click', overlayHandler), 50);
  }
}

function closeMobileSidebar() {
  DOM.app.classList.remove('sidebar-open');
  if (DOM.sidebarToggle) {
    DOM.sidebarToggle.setAttribute('aria-expanded', 'false');
  }
}

// ─── Toast Notifications ─────────────────────────────────────────────────────

function showToast(message, type = 'info') {
  const toast = document.createElement('div');
  toast.className = `toast ${type}`;
  
  const content = document.createElement('div');
  content.className = 'toast-content';
  content.textContent = message;
  
  const closeBtn = document.createElement('button');
  closeBtn.className = 'toast-close';
  closeBtn.innerHTML = `
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
      <line x1="18" y1="6" x2="6" y2="18"></line>
      <line x1="6" y1="6" x2="18" y2="18"></line>
    </svg>
  `;
  
  closeBtn.addEventListener('click', () => {
    toast.style.animation = 'toast-out 0.2s cubic-bezier(0.16, 1, 0.3, 1) forwards';
    setTimeout(() => toast.remove(), 250);
  });
  
  toast.appendChild(content);
  toast.appendChild(closeBtn);
  DOM.toastContainer.appendChild(toast);
  
  // Auto-remove toast after 4s
  setTimeout(() => {
    if (toast.parentNode) {
      toast.style.animation = 'toast-out 0.2s cubic-bezier(0.16, 1, 0.3, 1) forwards';
      setTimeout(() => toast.remove(), 250);
    }
  }, 4000);
}

// ─── Safe Markdown Renderer ─────────────────────────────────────────────────

function escapeHtml(text) {
  return text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#039;');
}

function renderMarkdown(md) {
  if (!md) return '';
  
  let html = escapeHtml(md);
  
  // 1. Code blocks: ```language\n[code]\n```
  html = html.replace(/```([\w-]*)\n([\s\S]*?)\n```/g, (match, lang, code) => {
    const languageStr = lang ? ` data-lang="${lang}"` : '';
    return `<pre><code${languageStr}>${code}</code></pre>`;
  });
  
  // 2. Inline Code: `code`
  html = html.replace(/`([^`\n]+)`/g, '<code>$1</code>');
  
  // 3. Bold: **text**
  html = html.replace(/\*\*([\s\S]+?)\*\*/g, '<strong>$1</strong>');
  
  // 4. Italic: *text*
  html = html.replace(/\*([\s\S]+?)\*/g, '<em>$1</em>');
  
  // 5. Unordered List Items: - item
  html = html.replace(/^(?:&nbsp;|\s)*-\s+(.+)$/gm, '<li>$1</li>');
  // Wrap list items in <ul>. We look for consecutive <li> tags
  html = html.replace(/(<li>[\s\S]+?<\/li>)+/g, '<ul>$&</ul>');
  
  // 6. Paragraphs and line breaks:
  // Convert double newlines to paragraphs
  const paragraphs = html.split(/\n\n+/);
  html = paragraphs.map(p => {
    // Avoid wrapping already styled structural blocks (pre, ul, li) in <p>
    if (p.trim().startsWith('<pre') || p.trim().startsWith('<ul') || p.trim().startsWith('<li')) {
      return p;
    }
    return `<p>${p.replace(/\n/g, '<br>')}</p>`;
  }).join('');
  
  return html;
}
