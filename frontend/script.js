const STORAGE_KEY = "documind.chats";
const SIDEBAR_KEY = "documind.sidebar";
const TOKEN_STORAGE = "documind.token";
const USER_STORAGE = "documind.user";
const ADMIN_KEY_STORAGE = "documind.adminKey";
const API_BASE = "http://127.0.0.1:8000";
const GROUP_ORDER = ["Today", "Yesterday", "Previous 7 Days", "Older"];

// Redirect immediately if user is not logged in
if (!localStorage.getItem(TOKEN_STORAGE)) {
  window.location.replace("login.html");
}

function authHeaders(extra = {}) {
  return {
    "Content-Type": "application/json",
    Authorization: `Bearer ${localStorage.getItem(TOKEN_STORAGE) || ""}`,
    ...extra
  };
}

function logoutUser() {
  localStorage.removeItem(TOKEN_STORAGE);
  localStorage.removeItem(USER_STORAGE);
  window.location.replace("login.html");
}

const state = {
  conversations: [],
  activeId: null,
  renamingId: null
};

const sidebar = document.getElementById("sidebar");
const sidebarToggle = document.getElementById("sidebar-toggle");
const sidebarToggleLabel = document.getElementById("sidebar-toggle-label");
const backdrop = document.getElementById("backdrop");
const newChatBtn = document.getElementById("new-chat");
const searchInput = document.getElementById("search");
const historyEl = document.getElementById("history");
const settingsBtn = document.getElementById("settings-btn");
const settingsDialog = document.getElementById("settings-dialog");
const clearChatsBtn = document.getElementById("clear-chats");
const closeSettingsBtn = document.getElementById("close-settings");
const confirmDialog = document.getElementById("confirm-dialog");
const confirmTitle = document.getElementById("confirm-title");
const confirmText = document.getElementById("confirm-text");
const confirmOk = document.getElementById("confirm-ok");
const confirmCancel = document.getElementById("confirm-cancel");
const convMenu = document.getElementById("conv-menu");
const topbarTitle = document.getElementById("topbar-title");
const welcome = document.getElementById("welcome");
const thread = document.getElementById("thread");
const messagesEl = document.getElementById("messages");
const composer = document.getElementById("composer");
const messageInput = document.getElementById("message-input");
const sendBtn = document.getElementById("send-btn");
const adminOpen = document.getElementById("admin-open");
const adminModal = document.getElementById("admin-modal");
const adminClose = document.getElementById("admin-close");
const adminUnlockForm = document.getElementById("admin-unlock-form");
const adminKeyInput = document.getElementById("admin-key");
const adminAuthError = document.getElementById("admin-auth-error");
const adminContent = document.getElementById("admin-content");
const adminDocuments = document.getElementById("admin-documents");
const adminUploadForm = document.getElementById("admin-upload-form");
const adminFile = document.getElementById("admin-file");
const adminLock = document.getElementById("admin-lock");
const adminStatus = document.getElementById("admin-status");
const adminBusy = document.getElementById("admin-busy");

let confirmResolver = null;

function icon(name) {
  const paths = {
    plus: '<path d="M12 5v14M5 12h14"/>',
    search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
    panel: '<rect width="18" height="18" x="3" y="3" rx="2"/><path d="M9 3v18"/>',
    more: '<circle cx="5" cy="12" r="1" fill="currentColor" stroke="none"/><circle cx="12" cy="12" r="1" fill="currentColor" stroke="none"/><circle cx="19" cy="12" r="1" fill="currentColor" stroke="none"/>',
    settings: '<path d="M21 4H14M10 4H3M21 12H12M8 12H3M21 20h-5M12 20H3M14 2v4M8 10v4M16 18v4"/>',
    send: '<path d="M12 19V5M5 12l7-7 7 7"/>',
    copy: '<rect width="14" height="14" x="8" y="8" rx="2"/><path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2"/>',
    check: '<path d="M20 6 9 17l-5-5"/>',
    pencil: '<path d="M12 20h9"/><path d="M16.5 3.5a2.12 2.12 0 0 1 3 3L7 19l-4 1 1-4Z"/>',
    trash: '<path d="M3 6h18"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6"/><path d="M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>',
    lock: '<rect x="4" y="10" width="16" height="11" rx="2"/><path d="M8 10V7a4 4 0 1 1 8 0v3"/>',
    logout: '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><polyline points="16 17 21 12 16 7"/><line x1="21" y1="12" x2="9" y2="12"/>'
  };

  return `<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${paths[name] || ""}</svg>`;
}

function injectIcons() {
  document.querySelectorAll("[data-icon]").forEach((slot) => {
    slot.innerHTML = icon(slot.dataset.icon);
  });
}

function renderUserProfile() {
  try {
    const user = JSON.parse(localStorage.getItem(USER_STORAGE) || "null");
    if (!user) return;
    const name = (user.name || "User").trim();
    const avatarEl = document.getElementById("profile-avatar");
    const nameEl = document.getElementById("profile-name");
    const emailEl = document.getElementById("profile-email");
    if (avatarEl) avatarEl.textContent = name.charAt(0).toUpperCase() || "U";
    if (nameEl) nameEl.textContent = name;
    if (emailEl && user.email) emailEl.textContent = user.email;
  } catch (error) {
    /* Ignore malformed profile data */
  }
}

function uid() {
  if (window.crypto && crypto.randomUUID) return crypto.randomUUID();
  return `${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

function escapeHtml(value) {
  return String(value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function normalizeConversation(conversation) {
  if (!conversation || typeof conversation.id !== "string" || !Array.isArray(conversation.messages)) {
    return null;
  }

  const messages = conversation.messages
    .filter((message) => message && (message.role === "user" || message.role === "assistant") && typeof message.content === "string" && typeof message.id === "string")
    .map((message) => ({
      id: message.id,
      role: message.role,
      content: message.pending ? "The response was interrupted. Please send your question again." : message.content,
      sources: Array.isArray(message.sources) ? message.sources : [],
      createdAt: Number(message.createdAt) || Date.now(),
      pending: false
    }));

  if (!messages.length) return null;

  return {
    id: conversation.id,
    title: typeof conversation.title === "string" && conversation.title.trim() ? conversation.title : "New chat",
    createdAt: Number(conversation.createdAt) || Date.now(),
    updatedAt: Number(conversation.updatedAt) || Number(conversation.createdAt) || Date.now(),
    messages
  };
}

async function fetchUserConversations() {
  try {
    const res = await fetch(`${API_BASE}/conversations`, { headers: authHeaders() });
    if (res.status === 401) {
      logoutUser();
      return;
    }
    if (!res.ok) throw new Error("Failed to load conversations.");
    const data = await res.json();
    state.conversations = (data.conversations || []).map(normalizeConversation).filter(Boolean);
    render();
  } catch (error) {
    console.error("Could not load user conversations:", error);
  }
}

function isMobile() {
  return window.matchMedia("(max-width: 800px)").matches;
}

function defaultSidebarOpen() {
  if (isMobile()) return false;
  const saved = localStorage.getItem(SIDEBAR_KEY);
  return saved === null || saved === "1";
}

function setSidebar(open, persistPreference = true) {
  state.sidebarOpen = open;
  document.documentElement.classList.toggle("sidebar-collapsed", !open);
  sidebar.inert = !open;
  sidebarToggle.setAttribute("aria-expanded", String(open));
  sidebarToggleLabel.textContent = open ? "Hide sidebar" : "Show sidebar";
  if (persistPreference && !isMobile()) {
    localStorage.setItem(SIDEBAR_KEY, open ? "1" : "0");
  }
  if (!open) closeMenu();
}

function getActive() {
  return state.conversations.find((conversation) => conversation.id === state.activeId) || null;
}

function findConversation(id) {
  return state.conversations.find((conversation) => conversation.id === id) || null;
}

function findMessage(id) {
  for (const conversation of state.conversations) {
    const message = conversation.messages.find((item) => item.id === id);
    if (message) return message;
  }
  return null;
}

function activeIsPending() {
  const conversation = getActive();
  return Boolean(conversation && conversation.messages.some((message) => message.pending));
}

function makeTitle(query) {
  const clean = query.replace(/\s+/g, " ").trim();
  if (clean.length <= 42) return clean;
  return `${clean.slice(0, 42).trimEnd()}…`;
}

function startOfDay(timestamp) {
  const date = new Date(timestamp);
  date.setHours(0, 0, 0, 0);
  return date.getTime();
}

function historyBucket(timestamp) {
  const diffDays = Math.round((startOfDay(Date.now()) - startOfDay(timestamp)) / 86400000);
  if (diffDays <= 0) return "Today";
  if (diffDays === 1) return "Yesterday";
  if (diffDays <= 7) return "Previous 7 Days";
  return "Older";
}

function groupConversations(conversations) {
  const buckets = Object.fromEntries(GROUP_ORDER.map((name) => [name, []]));
  [...conversations]
    .sort((a, b) => b.updatedAt - a.updatedAt)
    .forEach((conversation) => {
      buckets[historyBucket(conversation.updatedAt)].push(conversation);
    });

  return GROUP_ORDER
    .filter((name) => buckets[name].length)
    .map((name) => ({ name, items: buckets[name] }));
}

function renderMarkdown(source) {
  const fences = [];
  let text = escapeHtml(source).replace(/\r\n/g, "\n");

  text = text.replace(/```[^\n]*\n?([\s\S]*?)```/g, (_, code) => {
    const html = `<pre><code>${code.replace(/^\n|\n$/g, "")}</code></pre>`;
    const token = `\u0000${fences.length}\u0000`;
    fences.push(html);
    return `\n${token}\n`;
  });

  text = text.replace(/`([^`\n]+)`/g, "<code>$1</code>");
  text = text.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  text = text.replace(/\*([^*\n]+)\*/g, "<em>$1</em>");

  const parts = [];
  let listType = "";
  let listItems = [];

  function flushList() {
    if (!listItems.length) return;
    const tag = listType === "ol" ? "ol" : "ul";
    parts.push(`<${tag}>${listItems.map((item) => `<li>${item}</li>`).join("")}</${tag}>`);
    listItems = [];
    listType = "";
  }

  text.split("\n").forEach((line) => {
    const block = line.match(/^\u0000(\d+)\u0000$/);
    if (block) {
      flushList();
      parts.push(fences[Number(block[1])]);
      return;
    }

    const heading = line.match(/^(#{1,3})\s+(.+)$/);
    if (heading) {
      flushList();
      const level = heading[1].length + 1;
      parts.push(`<h${level}>${heading[2]}</h${level}>`);
      return;
    }

    const bullet = line.match(/^\s*[-*]\s+(.+)$/);
    if (bullet) {
      if (listType && listType !== "ul") flushList();
      listType = "ul";
      listItems.push(bullet[1]);
      return;
    }

    const numbered = line.match(/^\s*\d+\.\s+(.+)$/);
    if (numbered) {
      if (listType && listType !== "ol") flushList();
      listType = "ol";
      listItems.push(numbered[1]);
      return;
    }

    flushList();
    if (line.trim()) parts.push(`<p>${line}</p>`);
  });

  flushList();
  return parts.join("");
}

function renderHistoryItem(conversation) {
  const active = conversation.id === state.activeId ? " is-active" : "";
  const current = conversation.id === state.activeId ? ' aria-current="true"' : "";
  const title = state.renamingId === conversation.id
    ? `<input class="rename-input" data-id="${escapeHtml(conversation.id)}" value="${escapeHtml(conversation.title)}" maxlength="80" aria-label="Conversation title">`
    : `<button class="history-select" type="button" title="${escapeHtml(conversation.title)}"${current}>${escapeHtml(conversation.title)}</button>`;

  return `<div class="history-item${active}" data-id="${escapeHtml(conversation.id)}" role="listitem">
    ${title}
    <button class="icon-btn more-btn" type="button" data-action="menu" aria-label="Options for ${escapeHtml(conversation.title)}" aria-haspopup="menu" aria-expanded="false">${icon("more")}</button>
  </div>`;
}

function renderHistory() {
  closeMenu();
  const query = searchInput.value.trim().toLowerCase();
  const visible = state.conversations.filter((conversation) => conversation.title.toLowerCase().includes(query));

  if (!visible.length) {
    historyEl.innerHTML = `<p class="history-empty">${query ? "No conversations found." : "No conversations yet."}</p>`;
    return;
  }

  historyEl.innerHTML = groupConversations(visible).map((group) => `
    <section class="history-group">
      <h2>${group.name}</h2>
      <div role="list">${group.items.map(renderHistoryItem).join("")}</div>
    </section>
  `).join("");
}

function renderSources(sources) {
  if (!Array.isArray(sources) || !sources.length) return "";
  const badges = sources.map((src) => {
    const title = escapeHtml(src.document_title || "Document");
    const page = src.page_number !== null && src.page_number !== undefined ? ` (p. ${escapeHtml(src.page_number)})` : "";
    return `<span class="source-badge" style="display:inline-block;font-size:0.75rem;padding:2px 8px;margin:4px 4px 0 0;border-radius:6px;background:rgba(255,255,255,0.08);color:#cbd5e1;">${title}${page}</span>`;
  }).join("");
  return `<div class="message-sources" style="margin-top:8px;">${badges}</div>`;
}

function renderMessage(message) {
  if (message.role === "user") {
    return `<article class="message user"><div class="message-body"><div class="message-content">${escapeHtml(message.content)}</div></div></article>`;
  }

  const body = message.pending
    ? `<div class="typing" role="status"><span></span><span></span><span></span><span class="sr-only">DocuMind is writing</span></div>`
    : `<div class="message-content">${renderMarkdown(message.content)}</div>${renderSources(message.sources)}<button class="copy-btn" type="button" data-action="copy" data-message-id="${escapeHtml(message.id)}">${icon("copy")}<span class="copy-label">Copy</span></button>`;

  return `<article class="message assistant"><img class="avatar" src="assets/logo.svg" alt="" width="28" height="28"><div class="message-body">${body}</div></article>`;
}

function renderThread() {
  const conversation = getActive();
  const showMessages = Boolean(conversation && conversation.messages.length);
  welcome.hidden = showMessages;
  messagesEl.hidden = !showMessages;

  if (!showMessages) {
    messagesEl.innerHTML = "";
    return;
  }

  messagesEl.innerHTML = conversation.messages.map(renderMessage).join("");
  thread.scrollTop = thread.scrollHeight;
}

function renderTopbar() {
  const conversation = getActive();
  topbarTitle.textContent = conversation ? conversation.title : "";
  document.title = conversation ? `${conversation.title} - DocuMind AI` : "DocuMind AI";
}

function syncSendButton() {
  sendBtn.disabled = messageInput.value.trim() === "" || activeIsPending();
}

function render() {
  renderHistory();
  renderThread();
  renderTopbar();
  syncSendButton();
}

function resizeInput() {
  messageInput.style.height = "auto";
  messageInput.style.height = `${Math.min(messageInput.scrollHeight, 160)}px`;
}

function closeMenu() {
  if (!convMenu) return;
  convMenu.hidden = true;
  delete convMenu.dataset.id;
  document.querySelectorAll(".more-btn[aria-expanded='true']").forEach((button) => {
    button.setAttribute("aria-expanded", "false");
  });
  document.querySelectorAll(".is-menu-open").forEach((item) => item.classList.remove("is-menu-open"));
}

function toggleMenu(button) {
  const item = button.closest(".history-item");
  const id = item.dataset.id;
  if (!convMenu.hidden && convMenu.dataset.id === id) {
    closeMenu();
    return;
  }

  closeMenu();
  convMenu.hidden = false;
  convMenu.dataset.id = id;
  item.classList.add("is-menu-open");
  button.setAttribute("aria-expanded", "true");

  const rect = button.getBoundingClientRect();
  const menuHeight = 92;
  const top = rect.bottom + menuHeight > window.innerHeight ? rect.top - menuHeight - 4 : rect.bottom + 4;
  convMenu.style.top = `${Math.max(8, top)}px`;
  convMenu.style.left = `${Math.max(8, Math.min(rect.right - 168, window.innerWidth - 176))}px`;
}

function selectConversation(id) {
  if (state.renamingId === id) return;
  state.activeId = id;
  render();
  if (isMobile()) setSidebar(false);
}

function startNewChat() {
  state.activeId = null;
  state.renamingId = null;
  closeMenu();
  render();
  messageInput.focus();
  if (isMobile()) setSidebar(false);
}

function startRename(id) {
  closeMenu();
  state.renamingId = id;
  renderHistory();
  const input = historyEl.querySelector(".rename-input");
  if (!input) return;
  input.focus();
  input.select();
}

async function saveRename(id, value) {
  if (state.renamingId !== id) return;
  const conversation = findConversation(id);
  const title = value.trim().replace(/\s+/g, " ").slice(0, 80);
  state.renamingId = null;

  if (conversation && title && title !== conversation.title) {
    conversation.title = title;
    try {
      const res = await fetch(`${API_BASE}/conversations/${encodeURIComponent(id)}`, {
        method: "PATCH",
        headers: authHeaders(),
        body: JSON.stringify({ title })
      });
      if (res.status === 401) return logoutUser();
    } catch (error) {
      console.error("Failed to rename conversation on server:", error);
    }
  }

  renderHistory();
  renderTopbar();
}

function askConfirm({ title, text, okLabel }) {
  confirmTitle.textContent = title;
  confirmText.textContent = text;
  confirmOk.textContent = okLabel;
  confirmDialog.showModal();
  return new Promise((resolve) => {
    confirmResolver = resolve;
  });
}

async function deleteConversation(id) {
  closeMenu();
  const conversation = findConversation(id);
  if (!conversation) return;

  const confirmed = await askConfirm({
    title: "Delete conversation?",
    text: `"${conversation.title}" will be permanently deleted.`,
    okLabel: "Delete"
  });
  if (!confirmed) return;

  try {
    const res = await fetch(`${API_BASE}/conversations/${encodeURIComponent(id)}`, {
      method: "DELETE",
      headers: authHeaders()
    });
    if (res.status === 401) return logoutUser();
  } catch (error) {
    console.error("Failed to delete conversation on server:", error);
  }

  state.conversations = state.conversations.filter((item) => item.id !== id);
  if (state.activeId === id) state.activeId = null;
  if (state.renamingId === id) state.renamingId = null;
  render();
}

async function clearConversations() {
  settingsDialog.close();
  if (!state.conversations.length) return;

  const confirmed = await askConfirm({
    title: "Clear all chats?",
    text: "This removes every saved conversation from your account.",
    okLabel: "Clear all"
  });
  if (!confirmed) return;

  try {
    const res = await fetch(`${API_BASE}/conversations`, {
      method: "DELETE",
      headers: authHeaders()
    });
    if (res.status === 401) return logoutUser();
  } catch (error) {
    console.error("Failed to clear conversations on server:", error);
  }

  state.conversations = [];
  state.activeId = null;
  state.renamingId = null;
  render();
}

async function getAssistantReply(query, conversationId, history = []) {
  const response = await fetch(`${API_BASE}/chat`, {
    method: "POST",
    headers: authHeaders(),
    body: JSON.stringify({
      question: query,
      top_k: 5,
      conversation_id: conversationId,
      history
    })
  });

  if (response.status === 401) {
    logoutUser();
    throw new Error("Session expired. Please log in again.");
  }

  if (!response.ok) {
    const errorData = await response.json().catch(() => ({}));
    throw new Error(errorData.detail || "Failed to get response from FastAPI.");
  }

  return await response.json();
}

async function sendMessage(query) {
  let conversation = getActive();
  const isNewConversation = !conversation;

  if (!conversation) {
    conversation = {
      id: uid(),
      title: makeTitle(query),
      createdAt: Date.now(),
      updatedAt: Date.now(),
      messages: []
    };
    state.conversations.unshift(conversation);
    state.activeId = conversation.id;
  }

  const history = conversation.messages
    .filter((msg) => !msg.pending && msg.content.trim() !== "")
    .slice(-8)
    .map((msg) => ({
      role: msg.role,
      content: msg.content
    }));

  const tempConversationId = conversation.id;
  const pendingId = uid();

  conversation.messages.push(
    { id: uid(), role: "user", content: query, sources: [], createdAt: Date.now(), pending: false },
    { id: pendingId, role: "assistant", content: "", sources: [], createdAt: Date.now(), pending: true }
  );
  conversation.updatedAt = Date.now();
  render();

  let answer = "Something went wrong while preparing a response. Please try again.";
  let sources = [];
  let serverConversationId = isNewConversation ? null : tempConversationId;

  try {
    const data = await getAssistantReply(query, serverConversationId, history);
    answer = data.answer;
    sources = data.sources || [];
    if (data.conversation_id) {
      serverConversationId = data.conversation_id;
    }
  } catch (error) {
    console.error("Chat API Error:", error);
    answer = error.message || "Something went wrong. Please try again.";
  }

  const current = findConversation(tempConversationId);
  if (!current) return;

  if (serverConversationId && current.id !== serverConversationId) {
    current.id = serverConversationId;
    if (state.activeId === tempConversationId) {
      state.activeId = serverConversationId;
    }
  }

  const pending = current.messages.find((message) => message.id === pendingId);
  if (pending) {
    pending.content = answer;
    pending.sources = sources;
    pending.pending = false;
  }
  current.updatedAt = Date.now();
  render();
}

function submitQuery(text) {
  const query = text.trim();
  if (!query || activeIsPending()) return;
  messageInput.value = "";
  resizeInput();
  syncSendButton();
  sendMessage(query);
}

async function copyText(text) {
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(text);
      return;
    }
  } catch (error) {
    /* Try the fallback below. */
  }

  const area = document.createElement("textarea");
  area.value = text;
  area.setAttribute("readonly", "");
  area.style.position = "fixed";
  area.style.left = "-9999px";
  document.body.appendChild(area);
  area.select();
  const copied = document.execCommand("copy");
  area.remove();
  if (!copied) throw new Error("Copy failed");
}

function setAdminView(unlocked) {
  adminUnlockForm.hidden = unlocked;
  adminContent.hidden = !unlocked;
  adminAuthError.hidden = true;
}

function adminHeaders() {
  return { "X-Admin-Key": sessionStorage.getItem(ADMIN_KEY_STORAGE) || "" };
}

async function openAdmin() {
  adminStatus.hidden = true;
  adminModal.showModal();
  const key = sessionStorage.getItem(ADMIN_KEY_STORAGE);
  setAdminView(Boolean(key));
  if (key) {
    try { await refreshAdminDocuments(); }
    catch (error) { sessionStorage.removeItem(ADMIN_KEY_STORAGE); setAdminView(false); adminAuthError.textContent = error.message; adminAuthError.hidden = false; }
  } else adminKeyInput.focus();
}

async function unlockAdmin(event) {
  event.preventDefault();
  const key = adminKeyInput.value;
  adminAuthError.hidden = true;
  try {
    const response = await fetch(`${API_BASE}/admin/documents`, { headers: { "X-Admin-Key": key } });
    if (response.status === 403) { adminAuthError.textContent = "Invalid admin key"; adminAuthError.hidden = false; return; }
    if (!response.ok) throw new Error("Could not load documents. Check that the API is running.");
    sessionStorage.setItem(ADMIN_KEY_STORAGE, key);
    setAdminView(true);
    renderAdminDocuments((await response.json()).documents || []);
  } catch (error) { adminAuthError.textContent = error.message || "Could not connect to the API."; adminAuthError.hidden = false; }
}

async function refreshAdminDocuments() {
  const response = await fetch(`${API_BASE}/admin/documents`, { headers: adminHeaders() });
  if (response.status === 403) throw new Error("Invalid admin key");
  if (!response.ok) throw new Error("Could not load documents.");
  renderAdminDocuments((await response.json()).documents || []);
}

function renderAdminDocuments(files) {
  adminDocuments.innerHTML = files.length ? files.map((filename) => `<li><span>${escapeHtml(filename)}</span><button class="btn btn-danger-text" type="button" data-delete-file="${escapeHtml(filename)}">Delete</button></li>`).join("") : '<li class="admin-empty">No PDF or DOCX documents yet.</li>';
}

function setAdminBusy(busy) {
  adminBusy.hidden = !busy;
  adminStatus.hidden = busy;
  adminModal.querySelectorAll("button, input").forEach((control) => { control.disabled = busy; });
}

function showAdminStatus(message, success) {
  adminStatus.textContent = message;
  adminStatus.className = `admin-status ${success ? "is-success" : "is-error"}`;
  adminStatus.hidden = false;
}

async function uploadAdminDocument(event) {
  event.preventDefault();
  const file = adminFile.files[0];
  if (!file) return;
  setAdminBusy(true);
  try {
    const body = new FormData(); body.append("file", file);
    const response = await fetch(`${API_BASE}/admin/documents`, { method: "POST", headers: adminHeaders(), body });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.detail || "Upload failed.");
    adminUploadForm.reset();
    await refreshAdminDocuments();
    showAdminStatus(`${data.filename} indexed successfully (${data.chunks_added} chunks).`, true);
  } catch (error) { showAdminStatus(error.message, false); }
  finally { setAdminBusy(false); }
}

async function deleteAdminDocument(event) {
  const button = event.target.closest("[data-delete-file]");
  if (!button) return;
  const filename = button.dataset.deleteFile;
  if (!window.confirm(`Delete ${filename} and its indexed vectors?`)) return;
  setAdminBusy(true);
  try {
    const response = await fetch(`${API_BASE}/admin/documents/${encodeURIComponent(filename)}`, { method: "DELETE", headers: adminHeaders() });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.detail || "Delete failed.");
    await refreshAdminDocuments();
    showAdminStatus(`${data.filename} deleted.`, true);
  } catch (error) { showAdminStatus(error.message, false); }
  finally { setAdminBusy(false); }
}

function bindEvents() {
  document.getElementById("logout-btn")?.addEventListener("click", logoutUser);
  adminOpen.addEventListener("click", openAdmin);
  adminClose.addEventListener("click", () => adminModal.close());
  adminUnlockForm.addEventListener("submit", unlockAdmin);
  adminUploadForm.addEventListener("submit", uploadAdminDocument);
  adminLock.addEventListener("click", () => {
    sessionStorage.removeItem(ADMIN_KEY_STORAGE);
    adminModal.close();
    setAdminView(false);
  });
  adminDocuments.addEventListener("click", deleteAdminDocument);
  sidebarToggle.addEventListener("click", () => setSidebar(!state.sidebarOpen));
  backdrop.addEventListener("click", () => setSidebar(false));
  newChatBtn.addEventListener("click", startNewChat);

  searchInput.addEventListener("input", renderHistory);
  searchInput.addEventListener("keydown", (event) => {
    if (event.key !== "Escape") return;
    searchInput.value = "";
    renderHistory();
  });

  historyEl.addEventListener("click", (event) => {
    const menuBtn = event.target.closest("[data-action='menu']");
    if (menuBtn) {
      event.stopPropagation();
      toggleMenu(menuBtn);
      return;
    }
    const selectBtn = event.target.closest(".history-select");
    if (!selectBtn) return;
    selectConversation(selectBtn.closest(".history-item").dataset.id);
  });

  historyEl.addEventListener("keydown", (event) => {
    const input = event.target.closest(".rename-input");
    if (!input) return;
    if (event.key === "Enter") {
      event.preventDefault();
      saveRename(input.dataset.id, input.value);
    } else if (event.key === "Escape") {
      event.preventDefault();
      state.renamingId = null;
      renderHistory();
    }
  });

  historyEl.addEventListener("focusout", (event) => {
    const input = event.target.closest(".rename-input");
    if (!input) return;
    const id = input.dataset.id;
    const value = input.value;
    setTimeout(() => saveRename(id, value), 0);
  });

  historyEl.addEventListener("scroll", closeMenu, true);

  convMenu.addEventListener("click", (event) => {
    const action = event.target.closest("[data-action]");
    if (!action) return;
    const id = convMenu.dataset.id;
    if (action.dataset.action === "rename") startRename(id);
    if (action.dataset.action === "delete") deleteConversation(id);
  });

  document.addEventListener("click", (event) => {
    if (convMenu.hidden || event.target.closest("#conv-menu")) return;
    closeMenu();
  });

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") closeMenu();
  });

  welcome.addEventListener("click", (event) => {
    const card = event.target.closest("[data-prompt]");
    if (card) submitQuery(card.dataset.prompt);
  });

  composer.addEventListener("submit", (event) => {
    event.preventDefault();
    submitQuery(messageInput.value);
  });

  messageInput.addEventListener("input", () => {
    resizeInput();
    syncSendButton();
  });

  messageInput.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
      event.preventDefault();
      submitQuery(messageInput.value);
    }
  });

  messagesEl.addEventListener("click", async (event) => {
    const button = event.target.closest("[data-action='copy']");
    if (!button) return;
    const message = findMessage(button.dataset.messageId);
    if (!message || message.pending) return;

    try {
      await copyText(message.content);
      button.innerHTML = `${icon("check")}<span class="copy-label">Copied</span>`;
    } catch (error) {
      const label = button.querySelector(".copy-label");
      if (label) label.textContent = "Copy failed";
    }

    setTimeout(() => {
      if (!button.isConnected) return;
      button.innerHTML = `${icon("copy")}<span class="copy-label">Copy</span>`;
    }, 1500);
  });

  settingsBtn.addEventListener("click", () => {
    clearChatsBtn.disabled = state.conversations.length === 0;
    settingsDialog.showModal();
  });
  closeSettingsBtn.addEventListener("click", () => settingsDialog.close());
  clearChatsBtn.addEventListener("click", clearConversations);

  confirmOk.addEventListener("click", () => confirmDialog.close("ok"));
  confirmCancel.addEventListener("click", () => confirmDialog.close("cancel"));
  confirmDialog.addEventListener("close", () => {
    if (!confirmResolver) return;
    const resolve = confirmResolver;
    confirmResolver = null;
    resolve(confirmDialog.returnValue === "ok");
  });

  let wasMobile = isMobile();
  window.addEventListener("resize", () => {
    const mobile = isMobile();
    if (mobile !== wasMobile) {
      wasMobile = mobile;
      setSidebar(mobile ? false : localStorage.getItem(SIDEBAR_KEY) !== "0", false);
    }
    closeMenu();
  });
}

renderUserProfile();
injectIcons();
bindEvents();
setSidebar(defaultSidebarOpen(), false);
render();
fetchUserConversations();
resizeInput();
if (!isMobile()) messageInput.focus();