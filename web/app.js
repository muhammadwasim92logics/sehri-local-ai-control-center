const STORAGE_KEY = "ollama-chat-history-v1";
const MODEL_KEY = "ollama-chat-model";
const THEME_KEY = "ollama-chat-theme";
const PROVIDER_NAMES = { ollama: "Ollama", lm_studio: "LM Studio" };
const MAX_SAVED_CHATS = 30;

const elements = {
  chatForm: document.querySelector("#chatForm"),
  chatList: document.querySelector("#chatList"),
  closeSidebar: document.querySelector("#closeSidebar"),
  conversation: document.querySelector("#conversation"),
  messageInput: document.querySelector("#messageInput"),
  messages: document.querySelector("#messages"),
  modelSelect: document.querySelector("#modelSelect"),
  providerSelect: document.querySelector("#providerSelect"),
  providerBaseUrl: document.querySelector("#providerBaseUrl"),
  connectionStatus: document.querySelector("#connectionStatus"),
  connectionStatusCopy: document.querySelector(".connection-status-copy"),
  modelDetails: document.querySelector("#modelDetails"),
  modelManager: document.querySelector("#modelManager"),
  openModelManager: document.querySelector("#openModelManager"),
  closeModelManager: document.querySelector("#closeModelManager"),
  refreshModels: document.querySelector("#refreshModels"),
  testConnection: document.querySelector("#testConnection"),
  saveConfiguration: document.querySelector("#saveConfiguration"),
  activeProvider: document.querySelector("#activeProvider"),
  activeModel: document.querySelector("#activeModel"),
  newChat: document.querySelector("#newChat"),
  openSidebar: document.querySelector("#openSidebar"),
  sendButton: document.querySelector("#sendButton"),
  sidebar: document.querySelector("#sidebar"),
  sidebarScrim: document.querySelector("#sidebarScrim"),
  themeColor: document.querySelector('meta[name="theme-color"]'),
  themeToggle: document.querySelector("#themeToggle"),
  toast: document.querySelector("#toast"),
  welcome: document.querySelector("#welcome"),
};

let chats = loadChats();
let activeChatId = chats[0]?.id ?? null;
let activeController = null;
let toastTimer;
let savedSettings = { provider: "ollama", model: "" };
let providerUrls = {
  ollama: "http://127.0.0.1:11434",
  lm_studio: "http://127.0.0.1:1234/v1",
};
let providerStatuses = {};
let providerModels = { ollama: [], lm_studio: [] };

function loadChats() {
  try {
    const saved = JSON.parse(localStorage.getItem(STORAGE_KEY) || "[]");
    if (!Array.isArray(saved)) return [];
    return saved.filter((chat) =>
      chat &&
      typeof chat.id === "string" &&
      typeof chat.title === "string" &&
      Array.isArray(chat.messages) &&
      chat.messages.every((message) =>
        message &&
        ["user", "assistant"].includes(message.role) &&
        typeof message.content === "string"
      )
    ).slice(0, MAX_SAVED_CHATS);
  } catch {
    return [];
  }
}

async function loadReaderDocuments() {
  const projectId = document.querySelector("#readerProjectSelect").value;
  const select = document.querySelector("#readerDocumentSelect");
  select.replaceChildren(new Option("Choose a document…", ""));
  select.disabled = true;
  if (!projectId) return;
  const result = await requestJSON(`/api/projects/${encodeURIComponent(projectId)}/documents`);
  for (const documentInfo of result.documents || []) {
    select.add(new Option(documentInfo.name, documentInfo.id));
  }
  if (result.documents && result.documents.length) select.disabled = false;
  else select.replaceChildren(new Option("No indexed documents", ""));
}

function saveChats() {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(chats));
  } catch {
    showToast("Chat history could not be saved in this browser.");
  }
}

function activeChat() {
  return chats.find((chat) => chat.id === activeChatId) ?? null;
}

function createChat() {
  const chat = {
    id: crypto.randomUUID(),
    title: "New chat",
    messages: [],
    updatedAt: Date.now(),
  };
  chats.unshift(chat);
  chats = chats.slice(0, MAX_SAVED_CHATS);
  activeChatId = chat.id;
  saveChats();
  render();
}

function renderHistory() {
  elements.chatList.replaceChildren();
  if (!chats.length) {
    const empty = document.createElement("div");
    empty.className = "history-empty";
    empty.textContent = "Your recent chats will show up here.";
    elements.chatList.append(empty);
    return;
  }

  for (const chat of chats) {
    const row = document.createElement("div");
    row.className = `history-item${chat.id === activeChatId ? " active" : ""}`;

    const openButton = document.createElement("button");
    openButton.className = "history-item";
    openButton.type = "button";
    openButton.setAttribute("aria-label", `Open chat: ${chat.title}`);
    openButton.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20 11.5a7.5 7.5 0 0 1-7.5 7.5H5l1.8-3.1A7.5 7.5 0 1 1 20 11.5Z"/></svg>';

    const title = document.createElement("span");
    title.className = "history-title";
    title.textContent = chat.title;
    openButton.append(title);
    openButton.addEventListener("click", () => {
      if (activeController) return;
      activeChatId = chat.id;
      render();
      closeSidebar();
    });

    const deleteButton = document.createElement("button");
    deleteButton.className = "delete-chat";
    deleteButton.type = "button";
    deleteButton.setAttribute("aria-label", `Delete chat: ${chat.title}`);
    deleteButton.title = "Delete chat";
    deleteButton.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h16M10 11v6m4-6v6M5 7l1 13h12l1-13M9 7V4h6v3"/></svg>';
    deleteButton.addEventListener("click", (event) => {
      event.stopPropagation();
      chats = chats.filter((item) => item.id !== chat.id);
      if (activeChatId === chat.id) activeChatId = chats[0]?.id ?? null;
      saveChats();
      render();
    });

    row.append(openButton, deleteButton);
    elements.chatList.append(row);
  }
}

function renderMessages() {
  const chat = activeChat();
  elements.messages.replaceChildren();
  elements.welcome.hidden = Boolean(chat?.messages.length);

  for (const message of chat?.messages ?? []) {
    elements.messages.append(createMessageElement(message));
  }
  elements.conversation.scrollTop = elements.conversation.scrollHeight;
}

function render() {
  renderHistory();
  renderMessages();
}

function createMessageElement(message, { pending = false, error = false } = {}) {
  const article = document.createElement("article");
  article.className = `message ${message.role === "user" ? "user-message" : "assistant-message"}`;

  const avatar = document.createElement("div");
  avatar.className = `message-avatar${message.role === "user" ? " user-avatar" : ""}`;
  avatar.setAttribute("aria-hidden", "true");
  avatar.innerHTML = message.role === "user"
    ? '<svg viewBox="0 0 24 24"><path d="M20 20v-1.6a4.4 4.4 0 0 0-4.4-4.4H8.4A4.4 4.4 0 0 0 4 18.4V20m8-10a4 4 0 1 0 0-8 4 4 0 0 0 0 8Z" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.6"/></svg>'
    : '<svg viewBox="0 0 32 32" fill="none"><path d="M16 3.5 27 9.75v12.5L16 28.5 5 22.25V9.75L16 3.5Z" stroke="currentColor" stroke-width="1.5"/><path d="M11 13.2h.01M21 13.2h.01M11.5 18c1.1 1.4 2.6 2.1 4.5 2.1s3.4-.7 4.5-2.1" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg>';

  const body = document.createElement("div");
  body.className = "message-body";
  const author = document.createElement("div");
  author.className = "message-author";
  author.textContent = message.role === "user" ? "You" : "Assistant";

  const content = document.createElement("div");
  content.className = `message-content${error ? " error-text" : ""}`;
  content.textContent = message.content;
  if (pending && !message.content) {
    content.innerHTML = '<span class="typing-dots" aria-label="Thinking"><span></span><span></span><span></span></span>';
  }

  body.append(author, content);
  if (message.role === "assistant" && message.content) {
    const actions = document.createElement("div");
    actions.className = "message-actions";
    const copy = document.createElement("button");
    copy.className = "message-action";
    copy.type = "button";
    copy.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V5a1 1 0 0 0-1-1H5a1 1 0 0 0-1 1v10a1 1 0 0 0 1 1h3"/></svg><span>Copy</span>';
    copy.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(message.content);
        showToast("Copied to clipboard.");
      } catch {
        showToast("Clipboard access is unavailable in this browser.");
      }
    });
    actions.append(copy);
    body.append(actions);
  }

  article.append(avatar, body);
  return article;
}

function addMessage(role, content) {
  const chat = activeChat();
  if (!chat) return;
  const message = { role, content };
  chat.messages.push(message);
  if (role === "user" && chat.title === "New chat") {
    chat.title = content.trim().replace(/\s+/g, " ").slice(0, 36) || "New chat";
  }
  chat.updatedAt = Date.now();
  saveChats();
  render();
  return message;
}

function setBusy(isBusy) {
  elements.sendButton.classList.toggle("is-stop", isBusy);
  elements.sendButton.setAttribute("aria-label", isBusy ? "Stop generating" : "Send message");
  elements.sendButton.title = isBusy ? "Stop generating" : "Send message";
  elements.messageInput.disabled = false;
  elements.modelSelect.disabled = isBusy || providerModels[activeProvider()].length === 0;
  elements.providerSelect.disabled = isBusy;
  elements.providerBaseUrl.disabled = isBusy;
  elements.refreshModels.disabled = isBusy;
  elements.testConnection.disabled = isBusy;
  elements.saveConfiguration.disabled = isBusy;
  elements.newChat.disabled = isBusy;
}

function activeProvider() {
  return elements.providerSelect.value || "ollama";
}

function savedModelFor(provider) {
  try {
    const key = provider === "ollama" ? MODEL_KEY : `${MODEL_KEY}-${provider}`;
    return localStorage.getItem(key) || "";
  } catch {
    return "";
  }
}

function saveModelFor(provider, model) {
  try {
    const key = provider === "ollama" ? MODEL_KEY : `${MODEL_KEY}-${provider}`;
    localStorage.setItem(key, model);
  } catch {
    showToast("Model preference could not be saved in this browser.");
  }
}

function updateActiveModel() {
  const provider = activeProvider();
  elements.modelManager.dataset.provider = provider;
  elements.activeProvider.textContent = PROVIDER_NAMES[provider] || "AI provider";
  elements.activeModel.textContent = elements.modelSelect.value || "Choose a model";
  elements.openModelManager.setAttribute(
    "aria-label",
    `AI model manager. Active provider: ${PROVIDER_NAMES[provider] || provider}. Active model: ${elements.modelSelect.value || "none"}.`,
  );
}

function updateConnectionStatus(provider, result = {}) {
  const status = result.status || "Disconnected";
  const count = Array.isArray(result.models) ? result.models.length : 0;
  const statusClass = status.toLowerCase().replace(/[^a-z]+/g, "-").replace(/^-|-$/g, "");
  elements.connectionStatus.className = `connection-status status-${statusClass}`;
  let detail = result.error || "";
  if (!detail && status === "Connected") detail = `${count} model${count === 1 ? "" : "s"} available`;
  if (!detail && status === "No models available") detail = "Start or load a model in the provider app.";
  if (!detail && status === "Server not running") detail = "The provider is installed but its local API is not responding.";
  if (!detail && status === "Disconnected") detail = "Provider application or local API was not detected.";
  elements.connectionStatusCopy.textContent = `${PROVIDER_NAMES[provider]} · ${status}${detail ? ` — ${detail}` : ""}`;
}

function renderModelDetails(provider) {
  const model = providerModels[provider].find((item) => item.id === elements.modelSelect.value);
  if (!model) {
    elements.modelDetails.textContent = "Model metadata will appear here when available.";
    return;
  }

  const metadata = model.metadata || {};
  const details = [];
  if (metadata.family) details.push(metadata.family);
  if (metadata.parameter_size) details.push(metadata.parameter_size);
  if (metadata.quantization) details.push(metadata.quantization);
  if (Number.isFinite(metadata.size_bytes)) {
    details.push(`${(metadata.size_bytes / 1_000_000_000).toFixed(2)} GB`);
  }
  if (metadata.modified_at) {
    const date = new Date(metadata.modified_at);
    if (!Number.isNaN(date.getTime())) details.push(`Modified ${date.toLocaleDateString()}`);
  }
  if (!details.length && Object.keys(metadata).length) {
    for (const [key, value] of Object.entries(metadata)) {
      if (["string", "number", "boolean"].includes(typeof value)) {
        details.push(`${key.replace(/[_-]/g, " ")}: ${value}`);
      }
    }
  }
  elements.modelDetails.textContent = details.length
    ? details.join(" · ")
    : "The provider does not expose additional metadata for this model.";
}

function renderProviderModels(provider, result) {
  const models = Array.isArray(result.models) ? result.models : [];
  providerStatuses[provider] = result;
  providerModels[provider] = models;
  elements.modelSelect.replaceChildren();

  if (!models.length) {
    const option = document.createElement("option");
    option.value = "";
    option.textContent = result.status === "No models available"
      ? "No models available"
      : `${PROVIDER_NAMES[provider]} unavailable`;
    elements.modelSelect.append(option);
    elements.modelSelect.disabled = true;
  } else {
    for (const model of models) {
      const option = document.createElement("option");
      option.value = model.id;
      option.textContent = model.name && model.name !== model.id
        ? `${model.name} (${model.id})`
        : model.id;
      elements.modelSelect.append(option);
    }
    const configuredModel = savedSettings.provider === provider ? savedSettings.model : "";
    const preferredModel = models.some((item) => item.id === configuredModel)
      ? configuredModel
      : savedModelFor(provider);
    if (models.some((item) => item.id === preferredModel)) {
      elements.modelSelect.value = preferredModel;
    }
    elements.modelSelect.disabled = false;
  }

  updateConnectionStatus(provider, result);
  updateActiveModel();
  renderModelDetails(provider);
}

async function loadProviderModels(provider = activeProvider(), baseUrl = providerUrls[provider]) {
  providerUrls[provider] = baseUrl;
  try {
    const params = new URLSearchParams({ provider, base_url: baseUrl });
    const response = await fetch(`/api/ai/models?${params}`);
    const result = await response.json();
    if (providerUrls[provider] !== baseUrl) return;
    providerStatuses[provider] = result;
    providerModels[provider] = Array.isArray(result.models) ? result.models : [];
    if (provider === activeProvider()) renderProviderModels(provider, result);
    if (provider === activeProvider()) elements.providerBaseUrl.value = baseUrl;
    if (!response.ok && provider === activeProvider()) showToast(result.error || "Could not load models.");
  } catch (error) {
    if (providerUrls[provider] !== baseUrl) return;
    const result = {
      status: "Disconnected",
      connected: false,
      models: [],
      error: error.message || "Could not connect to the local provider.",
    };
    providerStatuses[provider] = result;
    providerModels[provider] = [];
    if (provider === activeProvider()) {
      renderProviderModels(provider, result);
      showToast(result.error);
    }
  }
}

async function loadAIStatus() {
  try {
    const response = await fetch("/api/ai/status");
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || "Could not load local provider status.");
    savedSettings = result.settings || savedSettings;
    providerUrls = { ...providerUrls, ...(savedSettings.base_urls || {}) };
    const provider = PROVIDER_NAMES[savedSettings.provider] ? savedSettings.provider : "ollama";
    elements.providerSelect.value = provider;
    providerStatuses = result.providers || {};
    for (const name of Object.keys(PROVIDER_NAMES)) {
      if (!providerStatuses[name]) {
        providerStatuses[name] = { status: "Disconnected", models: [], error: "Provider status is unavailable." };
      }
    }
    elements.providerBaseUrl.value = providerUrls[provider];
    renderProviderModels(provider, providerStatuses[provider]);
  } catch (error) {
    elements.modelSelect.replaceChildren(new Option("Could not load models", ""));
    elements.modelSelect.disabled = true;
    updateConnectionStatus(activeProvider(), { status: "Disconnected", error: error.message });
    updateActiveModel();
    showToast(error.message || "Could not load local provider status.");
  }
}

function updateProviderUrl() {
  const provider = activeProvider();
  providerUrls[provider] = elements.providerBaseUrl.value.trim();
}

async function testConnection() {
  const provider = activeProvider();
  updateProviderUrl();
  elements.testConnection.disabled = true;
  elements.testConnection.textContent = "Testing…";
  elements.providerSelect.disabled = true;
  elements.providerBaseUrl.disabled = true;
  elements.refreshModels.disabled = true;
  elements.saveConfiguration.disabled = true;
  try {
    const response = await fetch("/api/ai/test", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ provider, base_url: providerUrls[provider] }),
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || "Connection test failed.");
    renderProviderModels(provider, result);
    if (!result.connected) showToast(result.error || `${PROVIDER_NAMES[provider]} is not connected.`);
    else showToast(`${PROVIDER_NAMES[provider]} connection successful.`);
  } catch (error) {
    updateConnectionStatus(provider, { status: "Disconnected", error: error.message });
    showToast(error.message || "Connection test failed.");
  } finally {
    elements.testConnection.disabled = Boolean(activeController);
    elements.providerSelect.disabled = Boolean(activeController);
    elements.providerBaseUrl.disabled = Boolean(activeController);
    elements.refreshModels.disabled = Boolean(activeController);
    elements.saveConfiguration.disabled = Boolean(activeController);
    elements.testConnection.textContent = "Test connection";
  }
}

async function saveConfiguration() {
  const provider = activeProvider();
  updateProviderUrl();
  elements.saveConfiguration.disabled = true;
  elements.saveConfiguration.textContent = "Saving…";
  try {
    const response = await fetch("/api/ai/settings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        provider,
        model: elements.modelSelect.value,
        base_urls: providerUrls,
      }),
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || "Could not save AI configuration.");
    savedSettings = result.settings;
    showToast("AI provider and model configuration saved.");
  } catch (error) {
    showToast(error.message || "Could not save AI configuration.");
  } finally {
    elements.saveConfiguration.disabled = Boolean(activeController);
    elements.saveConfiguration.textContent = "Save configuration";
  }
}

function openModelManager() {
  if (!elements.modelManager.open) elements.modelManager.showModal();
  const provider = activeProvider();
  elements.providerBaseUrl.value = providerUrls[provider] || "";
}

function closeModelManager() {
  if (elements.modelManager.open) elements.modelManager.close();
}

async function sendMessage(text) {
  if (activeController) {
    activeController.abort();
    return;
  }
  const messageText = text.trim();
  if (!messageText || elements.modelSelect.disabled) return;
  const requestProvider = activeProvider();
  if (!activeChat()) createChat();

  addMessage("user", messageText);
  const assistantMessage = addMessage("assistant", "");
  let assistantElement = elements.messages.lastElementChild;
  activeController = new AbortController();
  setBusy(true);

  try {
    const response = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        provider: document.querySelector("#chatMode").value === "auto" ? "auto" : requestProvider,
        model: document.querySelector("#chatMode").value === "auto" ? "auto" : elements.modelSelect.value,
        messages: activeChat().messages.slice(0, -1),
        project_id: document.querySelector("#chatProjectSelect").value || null,
        knowledge_enabled: document.querySelector("#knowledgeEnabled").checked,
      }),
      signal: activeController.signal,
    });

    if (!response.ok) {
      const result = await response.json();
      throw new Error(result.error || `Request failed (${response.status}).`);
    }
    if (!response.body) throw new Error("This browser does not support streamed responses.");

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffered = "";

    while (true) {
      const { value, done } = await reader.read();
      buffered += decoder.decode(value || new Uint8Array(), { stream: !done });
      const lines = buffered.split("\n");
      buffered = lines.pop() || "";

      for (const line of lines) {
        if (!line.trim()) continue;
        const packet = JSON.parse(line);
        if (packet.error) throw new Error(packet.error);
        if (packet.selection) {
          elements.activeProvider.textContent = PROVIDER_NAMES[packet.selection.provider] || packet.selection.provider;
          elements.activeModel.textContent = packet.selection.model;
          showToast(`Auto selected ${packet.selection.model} · ${packet.selection.reason}`);
        }
        if (packet.content) assistantMessage.content += packet.content;
        if (packet.sources) assistantMessage.content += `\n\nSources: ${packet.sources.join(", ")}`;
        assistantElement = updateAssistant(assistantElement, assistantMessage);
        if (packet.done) break;
      }
      if (done) break;
    }
    if (buffered.trim()) {
      const packet = JSON.parse(buffered);
      if (packet.error) throw new Error(packet.error);
      if (packet.selection) {
        elements.activeProvider.textContent = PROVIDER_NAMES[packet.selection.provider] || packet.selection.provider;
        elements.activeModel.textContent = packet.selection.model;
        showToast(`Auto selected ${packet.selection.model} · ${packet.selection.reason}`);
      }
      if (packet.content) assistantMessage.content += packet.content;
      if (packet.sources) assistantMessage.content += `\n\nSources: ${packet.sources.join(", ")}`;
      assistantElement = updateAssistant(assistantElement, assistantMessage);
    }
  } catch (error) {
    if (error.name !== "AbortError") {
      assistantMessage.content = assistantMessage.content
        ? `${assistantMessage.content}\n\nSorry, the response stopped: ${error.message}`
        : `I couldn't get a response from ${PROVIDER_NAMES[requestProvider]}. ${error.message}`;
      assistantElement = updateAssistant(assistantElement, assistantMessage, true);
    }
  } finally {
    activeController = null;
    setBusy(false);
    saveChats();
    elements.messageInput.focus();
  }
}

function updateAssistant(element, message, error = false) {
  const replacement = createMessageElement(message, { error });
  element.replaceWith(replacement);
  elements.conversation.scrollTop = elements.conversation.scrollHeight;
  return replacement;
}

function showToast(message) {
  elements.toast.textContent = message;
  elements.toast.classList.add("visible");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => elements.toast.classList.remove("visible"), 3000);
}

function applyTheme(theme) {
  const isLight = theme === "light";
  const nextTheme = isLight ? "dark" : "light";
  document.documentElement.dataset.theme = theme;
  elements.themeToggle.setAttribute("aria-checked", String(isLight));
  elements.themeToggle.title = `Switch to ${nextTheme} theme`;
  elements.themeColor.content = isLight ? "#f7f6fb" : "#101117";
}

function loadTheme() {
  let theme = "dark";
  try {
    const savedTheme = localStorage.getItem(THEME_KEY);
    if (savedTheme === "light" || savedTheme === "dark") theme = savedTheme;
  } catch {
    showToast("Theme preference could not be loaded in this browser.");
  }
  applyTheme(theme);
}

function toggleTheme() {
  const theme = document.documentElement.dataset.theme === "light" ? "dark" : "light";
  applyTheme(theme);
  try {
    localStorage.setItem(THEME_KEY, theme);
  } catch {
    showToast("Theme preference could not be saved in this browser.");
  }
}

function openSidebar() {
  elements.sidebar.classList.add("open");
  elements.sidebarScrim.classList.add("visible");
}

function closeSidebar() {
  elements.sidebar.classList.remove("open");
  elements.sidebarScrim.classList.remove("visible");
}

function resizeInput() {
  elements.messageInput.style.height = "auto";
  elements.messageInput.style.height = `${Math.min(elements.messageInput.scrollHeight, 160)}px`;
}

const workspace = {
  view: "chat",
  selectedProject: "",
  projects: [],
  arenaResults: [],
};

async function requestJSON(url, options = {}) {
  const response = await fetch(url, options);
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || `Request failed (${response.status}).`);
  return result;
}

function jsonOptions(method, payload) {
  return {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  };
}

function makeElement(tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined) element.textContent = text;
  return element;
}

function formatTime(seconds) {
  if (!seconds) return "Just now";
  return new Date(seconds * 1000).toLocaleString();
}

function formatBytes(bytes) {
  if (!Number.isFinite(bytes)) return "Unavailable";
  const units = ["B", "KB", "MB", "GB", "TB"];
  let value = bytes;
  let unit = 0;
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024;
    unit += 1;
  }
  return `${value.toFixed(unit > 1 ? 1 : 0)} ${units[unit]}`;
}

function renderStats(target, values) {
  target.replaceChildren();
  for (const [label, value] of values) {
    const card = makeElement("div", "stat-card");
    card.append(makeElement("span", "", label), makeElement("strong", "", String(value)));
    target.append(card);
  }
}

function renderActivity(target, items, compact = false) {
  target.replaceChildren();
  if (!items.length) {
    target.append(makeElement("div", "empty-state", "Activity will appear here as you use the workspace."));
    return;
  }
  for (const item of items) {
    const row = makeElement("div", "activity-item");
    const details = makeElement("div");
    details.append(
      makeElement("strong", "", item.detail),
      makeElement("small", "", `${item.kind} · ${formatTime(item.created_at)}`),
    );
    row.append(details);
    if (!compact && item.project_id) row.append(makeElement("small", "", "Project"));
    target.append(row);
  }
}

function renderResources(target, resources) {
  target.replaceChildren();
  const entries = [
    ["RAM used", `${formatBytes(resources.ram_used_bytes)} / ${formatBytes(resources.ram_total_bytes)}`],
    ["RAM load", resources.ram_load_percent === null ? "Unavailable" : `${resources.ram_load_percent}%`],
  ];
  if (resources.cpu_percent !== null && resources.cpu_percent !== undefined) {
    entries.push(["CPU", `${resources.cpu_percent}%`]);
  }
  for (const [label, value] of entries) {
    const pill = makeElement("div", "resource-pill");
    pill.append(makeElement("span", "subtle-text", `${label}  `), makeElement("strong", "", value));
    target.append(pill);
  }
}

function renderProviderCards(target, providers) {
  target.replaceChildren();
  for (const name of Object.keys(PROVIDER_NAMES)) {
    const status = providers[name] || {};
    const card = makeElement("div", "provider-card");
    const details = makeElement("div");
    details.append(
      makeElement("strong", "", PROVIDER_NAMES[name]),
      makeElement("small", "", `${(status.models || []).length} available model${(status.models || []).length === 1 ? "" : "s"}`),
    );
    const state = makeElement("span", `provider-state${status.connected ? " online" : ""}`, status.status || "Disconnected");
    card.append(details, state);
    target.append(card);
  }
}

async function loadDashboard() {
  const [dashboard, resources] = await Promise.all([
    requestJSON("/api/dashboard"),
    requestJSON("/api/resources"),
  ]);
  const summary = dashboard.summary;
  renderStats(document.querySelector("#dashboardStats"), [
    ["Projects", summary.projects],
    ["Knowledge files", summary.documents],
    ["Requests · 24h", summary.requests_today],
    ["Recent actions", summary.activity],
  ]);
  renderProviderCards(document.querySelector("#dashboardProviders"), dashboard.providers || {});
  renderActivity(document.querySelector("#dashboardActivity"), dashboard.recent_activity || [], true);
  renderResources(document.querySelector("#dashboardResources"), resources.resources);
}

function fillProjectSelect(select, emptyLabel, selectedId = "") {
  select.replaceChildren(new Option(emptyLabel, ""));
  for (const project of workspace.projects) {
    select.add(new Option(project.name, project.id));
  }
  select.value = workspace.projects.some((project) => project.id === selectedId) ? selectedId : "";
}

function updateProjectSelectors() {
  fillProjectSelect(document.querySelector("#chatProjectSelect"), "No project", workspace.selectedProject);
  fillProjectSelect(document.querySelector("#knowledgeProjectSelect"), "Choose a project…", workspace.selectedProject);
  fillProjectSelect(document.querySelector("#searchProjectSelect"), "Choose a project…", workspace.selectedProject);
  fillProjectSelect(document.querySelector("#readerProjectSelect"), "Choose a project…", workspace.selectedProject);
}

function renderProjects() {
  const list = document.querySelector("#projectList");
  list.replaceChildren();
  if (!workspace.projects.length) {
    list.append(makeElement("div", "empty-state", "No projects yet. Create one to keep related work together."));
    document.querySelector("#projectDetail").hidden = true;
    return;
  }
  for (const project of workspace.projects) {
    const row = makeElement("button", `project-row${project.id === workspace.selectedProject ? " selected" : ""}`);
    row.type = "button";
    const details = makeElement("div");
    details.append(
      makeElement("strong", "", project.name),
      makeElement("small", "", `${project.document_count} knowledge file${project.document_count === 1 ? "" : "s"} · Updated ${formatTime(project.updated_at)}`),
    );
    row.append(details);
    row.addEventListener("click", () => selectProject(project.id));
    list.append(row);
  }
}

async function loadProjects() {
  const result = await requestJSON("/api/projects");
  workspace.projects = result.projects || [];
  if (!workspace.projects.some((project) => project.id === workspace.selectedProject)) {
    workspace.selectedProject = "";
    document.querySelector("#projectDetail").hidden = true;
  }
  renderProjects();
  updateProjectSelectors();
}

async function selectProject(projectId) {
  workspace.selectedProject = projectId;
  renderProjects();
  updateProjectSelectors();
  const [projectResult, memoryResult] = await Promise.all([
    requestJSON(`/api/projects/${encodeURIComponent(projectId)}`),
    requestJSON(`/api/projects/${encodeURIComponent(projectId)}/memory`),
  ]);
  const project = projectResult.project;
  document.querySelector("#projectDetail").hidden = false;
  document.querySelector("#projectDetailTitle").textContent = project.name;
  document.querySelector("#projectEditDescription").value = project.description || "";
  document.querySelector("#projectEditInstructions").value = project.instructions || "";
  document.querySelector("#projectProvider").value = project.provider;
  document.querySelector("#projectModel").value = project.model;
  document.querySelector("#projectMemory").value = memoryResult.memory;
}

async function saveProject() {
  if (!workspace.selectedProject) return;
  const projectId = workspace.selectedProject;
  const update = {
    description: document.querySelector("#projectEditDescription").value,
    instructions: document.querySelector("#projectEditInstructions").value,
    provider: document.querySelector("#projectProvider").value,
    model: document.querySelector("#projectModel").value.trim(),
  };
  await requestJSON(`/api/projects/${encodeURIComponent(projectId)}`, jsonOptions("PATCH", update));
  await requestJSON(`/api/projects/${encodeURIComponent(projectId)}/memory`, jsonOptions("POST", {
    content: document.querySelector("#projectMemory").value,
  }));
  await loadProjects();
  await selectProject(projectId);
  showToast("Project settings and memory saved.");
}

async function loadDocuments() {
  const projectId = document.querySelector("#knowledgeProjectSelect").value;
  const list = document.querySelector("#documentList");
  list.replaceChildren();
  if (!projectId) {
    list.append(makeElement("div", "empty-state", "Choose a project to view its indexed files."));
    return;
  }
  const result = await requestJSON(`/api/projects/${encodeURIComponent(projectId)}/documents`);
  if (!result.documents.length) {
    list.append(makeElement("div", "empty-state", "No documents have been added to this project."));
    return;
  }
  for (const documentInfo of result.documents) {
    const row = makeElement("div", "document-row");
    const details = makeElement("div");
    details.append(
      makeElement("strong", "", documentInfo.name),
      makeElement("small", "", `${documentInfo.characters.toLocaleString()} characters · ${formatTime(documentInfo.created_at)}`),
    );
    const remove = makeElement("button", "document-delete", "Remove");
    remove.type = "button";
    remove.addEventListener("click", async () => {
      if (!window.confirm(`Remove "${documentInfo.name}" from this local knowledge base?`)) return;
      try {
        await requestJSON(`/api/documents/${encodeURIComponent(documentInfo.id)}`, { method: "DELETE" });
        await loadDocuments();
        await loadProjects();
        showToast("Document removed.");
      } catch (error) {
        showToast(error.message);
      }
    });
    row.append(details, remove);
    list.append(row);
  }
}

function showResult(target, value) {
  target.hidden = false;
  target.textContent = typeof value === "string" ? value : JSON.stringify(value, null, 2);
}

async function uploadDocuments(files) {
  const projectId = document.querySelector("#knowledgeProjectSelect").value;
  if (!projectId) throw new Error("Choose a project before adding documents.");
  for (const file of files) {
    if (file.size > 5_000_000) throw new Error(`${file.name} is larger than the 5 MB limit.`);
    const dataUrl = await new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result).split(",")[1] || "");
      reader.onerror = () => reject(new Error(`Could not read ${file.name}.`));
      reader.readAsDataURL(file);
    });
    await requestJSON(`/api/projects/${encodeURIComponent(projectId)}/documents`, jsonOptions("POST", {
      name: file.name,
      data: dataUrl,
    }));
  }
  await loadDocuments();
  await loadProjects();
  showToast(`${files.length} document${files.length === 1 ? "" : "s"} added to local knowledge.`);
}

async function runTool(name, argumentsValue, projectId = null) {
  return requestJSON("/api/tools/run", jsonOptions("POST", {
    tool: name,
    arguments: argumentsValue,
    project_id: projectId,
  }));
}

async function loadActivity() {
  const result = await requestJSON("/api/activity");
  renderActivity(document.querySelector("#activityList"), result.activity || []);
}

async function loadMetrics() {
  const [result, resources] = await Promise.all([
    requestJSON("/api/metrics"),
    requestJSON("/api/resources"),
  ]);
  const totals = result.metrics.totals;
  renderStats(document.querySelector("#performanceStats"), [
    ["Recorded requests", totals.requests],
    ["Successful", totals.successes],
    ["Errors", totals.errors],
    ["Average latency", `${Math.round(totals.average_elapsed_ms)} ms`],
  ]);
  const list = document.querySelector("#metricsList");
  list.replaceChildren();
  if (!result.metrics.models.length) {
    list.append(makeElement("div", "empty-state", "No model requests have been measured yet."));
  } else {
    for (const item of result.metrics.models) {
      const row = makeElement("div", "metric-row");
      row.append(
        makeElement("span", "", `${PROVIDER_NAMES[item.provider] || item.provider} · ${item.model}`),
        makeElement("span", "", `${item.requests} requests · ${item.average_elapsed_ms} ms avg · ${item.errors} errors`),
      );
      list.append(row);
    }
  }
  renderResources(document.querySelector("#performanceResources"), resources.resources);
  workspace.arenaResults = result.arena || [];
  renderArenaHistory();
}

function renderArenaHistory() {
  const target = document.querySelector("#arenaHistory");
  if (!target) return;
  target.replaceChildren();
  const rated = workspace.arenaResults.filter((item) => item.winner);
  if (!rated.length) {
    target.append(makeElement("div", "empty-state", "Rated comparisons will appear here."));
    return;
  }
  for (const item of rated) {
    const winner = item.winner === "tie" ? "Tie" : `Model ${item.winner.toUpperCase()} won`;
    const row = makeElement("div", "activity-item");
    row.append(makeElement("strong", "", `${winner} · ${item.model_a} vs ${item.model_b}`));
    target.append(row);
  }
}

async function populateArenaModels(provider, select) {
  select.replaceChildren(new Option("Loading…", ""));
  try {
    const params = new URLSearchParams({ provider });
    const result = await requestJSON(`/api/ai/models?${params}`);
    select.replaceChildren();
    for (const model of result.models || []) select.add(new Option(model.name || model.id, model.id));
    if (!result.models || !result.models.length) select.add(new Option("No models available", ""));
  } catch (error) {
    select.replaceChildren(new Option("Provider unavailable", ""));
    select.title = error.message;
  }
}

function renderArenaCards(result) {
  const target = document.querySelector("#arenaResults");
  target.replaceChildren();
  for (const suffix of ["a", "b"]) {
    const card = makeElement("article", "arena-card");
    const model = result[`model_${suffix}`];
    const provider = result[`provider_${suffix}`];
    card.append(
      makeElement("h2", "", `Model ${suffix.toUpperCase()} · ${PROVIDER_NAMES[provider] || provider}`),
      makeElement("small", "", `${model} · ${result[`elapsed_${suffix}_ms`]} ms`),
      makeElement("div", "arena-response", result[`response_${suffix}`]),
    );
    const votes = makeElement("div", "arena-votes");
    for (const [winner, label] of [["a", "A is better"], ["tie", "Tie"], ["b", "B is better"]]) {
      const button = makeElement("button", "", label);
      button.type = "button";
      button.addEventListener("click", async () => {
        try {
          await requestJSON("/api/arena/rate", jsonOptions("POST", { id: result.id, winner }));
          showToast("Arena rating saved.");
          await loadMetrics();
        } catch (error) {
          showToast(error.message);
        }
      });
      votes.append(button);
    }
    card.append(votes);
    target.append(card);
  }
}

async function runArena() {
  const button = document.querySelector("#runArena");
  const prompt = document.querySelector("#arenaPrompt").value.trim();
  if (!prompt) {
    showToast("Enter a prompt to compare models.");
    return;
  }
  button.disabled = true;
  button.textContent = "Comparing…";
  try {
    const result = await requestJSON("/api/arena", jsonOptions("POST", {
      prompt,
      provider_a: document.querySelector("#arenaProviderA").value,
      model_a: document.querySelector("#arenaModelA").value,
      provider_b: document.querySelector("#arenaProviderB").value,
      model_b: document.querySelector("#arenaModelB").value,
    }));
    renderArenaCards(result.result);
    showToast("Both local models have responded.");
  } catch (error) {
    showToast(error.message);
  } finally {
    button.disabled = false;
    button.textContent = "Compare models";
  }
}

async function loadWorkspaceView(view) {
  try {
    if (view === "dashboard") await loadDashboard();
    if (["projects", "knowledge", "agents"].includes(view)) {
      await loadProjects();
      if (view === "projects" && workspace.selectedProject) await selectProject(workspace.selectedProject);
      if (view === "knowledge") await loadDocuments();
      if (view === "agents") await loadActivity();
    }
    if (view === "arena") {
      await Promise.all([
        populateArenaModels(document.querySelector("#arenaProviderA").value, document.querySelector("#arenaModelA")),
        populateArenaModels(document.querySelector("#arenaProviderB").value, document.querySelector("#arenaModelB")),
      ]);
    }
    if (view === "performance") await loadMetrics();
  } catch (error) {
    showToast(error.message || `Could not load ${view}.`);
  }
}

function switchView(view) {
  const validViews = ["chat", "dashboard", "projects", "knowledge", "agents", "arena", "performance", "settings"];
  if (!validViews.includes(view)) return;
  workspace.view = view;
  const isChat = view === "chat";
  elements.conversation.hidden = !isChat;
  document.querySelector(".composer-wrap").hidden = !isChat;
  document.querySelector("#controlCenter").hidden = isChat;
  document.querySelectorAll(".workspace-page").forEach((page) => {
    page.hidden = page.dataset.page !== view;
  });
  document.querySelectorAll(".workspace-nav-item").forEach((item) => {
    const active = item.dataset.view === view;
    item.classList.toggle("active", active);
    item.setAttribute("aria-current", active ? "page" : "false");
  });
  closeSidebar();
  if (!isChat) loadWorkspaceView(view);
}

document.querySelectorAll(".workspace-nav-item").forEach((button) => {
  button.addEventListener("click", () => switchView(button.dataset.view));
});
document.querySelectorAll("[data-view-link]").forEach((button) => {
  button.addEventListener("click", () => switchView(button.dataset.viewLink));
});
document.querySelectorAll("[data-open-manager]").forEach((button) => {
  button.addEventListener("click", openModelManager);
});
document.querySelector("#projectForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  try {
    const result = await requestJSON("/api/projects", jsonOptions("POST", {
      name: document.querySelector("#projectName").value,
      description: document.querySelector("#projectDescription").value,
      instructions: document.querySelector("#projectInstructions").value,
    }));
    form.reset();
    await loadProjects();
    await selectProject(result.project.id);
    showToast("Project created.");
  } catch (error) {
    showToast(error.message);
  }
});
document.querySelector("#refreshProjects").addEventListener("click", () => loadProjects().catch((error) => showToast(error.message)));
document.querySelector("#saveProjectSettings").addEventListener("click", () => saveProject().catch((error) => showToast(error.message)));
document.querySelector("#deleteProject").addEventListener("click", async () => {
  const project = workspace.projects.find((item) => item.id === workspace.selectedProject);
  if (!project || !window.confirm(`Delete "${project.name}" and its local documents?`)) return;
  try {
    await requestJSON(`/api/projects/${encodeURIComponent(project.id)}`, { method: "DELETE" });
    workspace.selectedProject = "";
    await loadProjects();
    showToast("Project deleted.");
  } catch (error) {
    showToast(error.message);
  }
});
document.querySelector("#chatProjectSelect").addEventListener("change", (event) => {
  workspace.selectedProject = event.currentTarget.value;
});
document.querySelector("#knowledgeProjectSelect").addEventListener("change", loadDocuments);
document.querySelector("#refreshDocuments").addEventListener("click", () => loadDocuments().catch((error) => showToast(error.message)));
document.querySelector("#documentUpload").addEventListener("change", async (event) => {
  const input = event.currentTarget;
  try {
    if (input.files.length) await uploadDocuments(Array.from(input.files));
  } catch (error) {
    showToast(error.message);
  } finally {
    input.value = "";
  }
});
document.querySelector("#calculatorForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    const result = await runTool("calculator", { expression: document.querySelector("#calculatorExpression").value });
    showResult(document.querySelector("#calculatorResult"), result.result.result);
    await loadActivity();
  } catch (error) {
    showResult(document.querySelector("#calculatorResult"), error.message);
  }
});
document.querySelector("#searchForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const target = document.querySelector("#searchResults");
  try {
    const result = await runTool(
      "document_search",
      { query: document.querySelector("#searchQuery").value },
      document.querySelector("#searchProjectSelect").value || null,
    );
    target.replaceChildren();
    if (!result.result.results.length) {
      target.append(makeElement("div", "empty-state", "No matching document passages found."));
    }
    for (const match of result.result.results) {
      const item = makeElement("div", "activity-item");
      item.append(makeElement("strong", "", match.source), makeElement("small", "", match.text));
      target.append(item);
    }
    await loadActivity();
  } catch (error) {
    target.replaceChildren(makeElement("div", "empty-state", error.message));
  }
});
document.querySelector("#readerProjectSelect").addEventListener("change", () => loadReaderDocuments().catch((error) => showToast(error.message)));
document.querySelector("#fileReadForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    const result = await runTool(
      "file_reader",
      { document_id: document.querySelector("#readerDocumentSelect").value },
      document.querySelector("#readerProjectSelect").value || null,
    );
    showResult(document.querySelector("#fileReaderResult"), `${result.result.name}\n\n${result.result.content}`);
    await loadActivity();
  } catch (error) {
    showResult(document.querySelector("#fileReaderResult"), error.message);
  }
});
document.querySelector("#refreshActivity").addEventListener("click", () => loadActivity().catch((error) => showToast(error.message)));
document.querySelector("#arenaProviderA").addEventListener("change", (event) => populateArenaModels(event.currentTarget.value, document.querySelector("#arenaModelA")));
document.querySelector("#arenaProviderB").addEventListener("change", (event) => populateArenaModels(event.currentTarget.value, document.querySelector("#arenaModelB")));
document.querySelector("#runArena").addEventListener("click", runArena);
document.querySelector("#refreshMetrics").addEventListener("click", () => loadMetrics().catch((error) => showToast(error.message)));

elements.chatForm.addEventListener("submit", (event) => {
  event.preventDefault();
  if (activeController) {
    activeController.abort();
    return;
  }
  const text = elements.messageInput.value;
  elements.messageInput.value = "";
  resizeInput();
  sendMessage(text);
});

elements.messageInput.addEventListener("input", resizeInput);
elements.messageInput.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    elements.chatForm.requestSubmit();
  }
});
elements.sendButton.addEventListener("click", () => {
  if (activeController) activeController.abort();
});
elements.newChat.addEventListener("click", () => {
  if (activeController) return;
  createChat();
  closeSidebar();
  elements.messageInput.focus();
});
elements.modelSelect.addEventListener("change", () => {
  saveModelFor(activeProvider(), elements.modelSelect.value);
  updateActiveModel();
  renderModelDetails(activeProvider());
});
elements.providerSelect.addEventListener("change", () => {
  const provider = activeProvider();
  elements.providerBaseUrl.value = providerUrls[provider] || "";
  elements.modelSelect.replaceChildren(new Option("Loading models…", ""));
  elements.modelSelect.disabled = true;
  elements.connectionStatus.className = "connection-status status-checking";
  elements.connectionStatusCopy.textContent = `Checking ${PROVIDER_NAMES[provider]} connection…`;
  loadProviderModels(provider, providerUrls[provider]);
});
elements.providerBaseUrl.addEventListener("input", updateProviderUrl);
elements.openModelManager.addEventListener("click", openModelManager);
elements.closeModelManager.addEventListener("click", closeModelManager);
elements.modelManager.addEventListener("click", (event) => {
  if (event.target === elements.modelManager) closeModelManager();
});
elements.refreshModels.addEventListener("click", () => {
  updateProviderUrl();
  loadProviderModels(activeProvider(), providerUrls[activeProvider()]);
});
elements.testConnection.addEventListener("click", testConnection);
elements.saveConfiguration.addEventListener("click", saveConfiguration);
elements.openSidebar.addEventListener("click", openSidebar);
elements.closeSidebar.addEventListener("click", closeSidebar);
elements.sidebarScrim.addEventListener("click", closeSidebar);
elements.themeToggle.addEventListener("click", toggleTheme);
document.querySelectorAll(".suggestion").forEach((button) => {
  button.addEventListener("click", () => {
    elements.messageInput.value = button.dataset.prompt || "";
    resizeInput();
    elements.chatForm.requestSubmit();
  });
});
document.addEventListener("keydown", (event) => {
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
    event.preventDefault();
    if (activeController) return;
    createChat();
    elements.messageInput.focus();
  }
  if (event.key === "Escape") closeSidebar();
});

loadProjects().catch((error) => showToast(`Could not load projects: ${error.message}`));
loadTheme();
render();
loadAIStatus();
