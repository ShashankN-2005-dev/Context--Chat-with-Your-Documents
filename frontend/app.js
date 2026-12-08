const $ = (id) => document.getElementById(id);
const MAX_MB = 15;
const ALLOWED = [".pdf", ".docx", ".txt", ".png", ".jpg", ".jpeg"];

const state = {
  queue: [],        // { file, status: 'pending'|'working'|'done'|'error', error }
  uploading: false,
  asking: false,
  docCount: 0,
  unlocked: false,  // question page opens only after an upload in this visit
  view: "upload",
  chatId: null,     // current saved chat (null = a new chat)
  chats: [],
};

/* ---------- helpers ---------- */
function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
function formatAnswer(text) {
  return escapeHtml(text)
    .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
    .replace(/\s*\[\d{1,2}(?:,\s*\d{1,2})*\]/g, "");
}
async function api(path, options = {}) {
  let response;
  try { response = await fetch(path, options); }
  catch { throw new Error("Can't reach the server. Make sure it's still running."); }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.detail || "Something went wrong.");
  return data;
}
let toastTimer;
function toast(message) {
  const el = $("toast");
  el.textContent = message;
  el.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove("show"), 2800);
}

/* ---------- views ---------- */
function showView(name) {
  if (name === "ask" && (!state.unlocked || state.docCount === 0)) name = "upload";
  state.view = name;
  $("view-upload").classList.toggle("hidden", name !== "upload");
  $("view-ask").classList.toggle("hidden", name !== "ask");
  $("nav-upload").classList.toggle("active", name === "upload");
  $("nav-ask").classList.toggle("active", name === "ask");

  if (name === "upload") {
    $("page-title").textContent = "Upload documents";
    $("page-sub").textContent = "Add the files you want to ask about.";
    $("open-upload").classList.add("hidden");
  } else {
    $("page-title").textContent = "Ask a question";
    $("page-sub").textContent = "Answers are based only on your documents.";
    $("open-upload").classList.remove("hidden");
    setTimeout(() => $("question-input").focus(), 60);
  }
  refreshUploadActions();
}
function refreshCounts() {
  $("doc-count").textContent = state.docCount;
  $("nav-ask").disabled = !state.unlocked || state.docCount === 0;
  $("ask-doc-summary").textContent = `${state.docCount} document${state.docCount === 1 ? "" : "s"} ready`;
}
function refreshUploadActions() {
  const waiting = state.queue.some(i => i.status === "pending" || i.status === "error");
  $("process-files").disabled = !waiting || state.uploading;
  $("process-files").textContent = state.uploading ? "Processing…" : "Process documents";
  $("skip-to-ask").classList.toggle("hidden", !state.unlocked || state.docCount === 0 || state.uploading);
}
function showTab(name) {
  ["library", "chats"].forEach(t => {
    $(`tab-${t}`).classList.toggle("active", t === name);
    $(`panel-${t}`).classList.toggle("hidden", t !== name);
  });
}

/* ---------- library ---------- */
async function loadDocuments() {
  try {
    const data = await api("/api/documents");
    state.docCount = data.documents.length;
    refreshCounts();
    $("document-list").innerHTML = state.docCount
      ? data.documents.map(doc => `
        <div class="doc-row">
          <span class="doc-icon">▤</span>
          <span class="doc-name" title="${escapeHtml(doc.filename)}">${escapeHtml(doc.filename)}</span>
          <button class="delete-doc" data-id="${doc.id}" title="Delete document" aria-label="Delete ${escapeHtml(doc.filename)}">×</button>
        </div>`).join("")
      : '<div class="empty-library">Uploaded documents appear here.</div>';
  } catch (err) {
    $("document-list").innerHTML = `<div class="empty-library">${escapeHtml(err.message)}</div>`;
  }
  refreshUploadActions();
}

/* ---------- saved chats ---------- */
async function loadChats() {
  try {
    const data = await api("/api/chats");
    state.chats = data.chats;
  } catch { state.chats = []; }
  $("chat-count").textContent = state.chats.length;
  $("chat-list").innerHTML = state.chats.length
    ? state.chats.map(c => `
      <div class="chat-row ${c.id === state.chatId ? "active" : ""}" data-chat="${c.id}">
        <span class="doc-name" title="${escapeHtml(c.title)}">${escapeHtml(c.title)}</span>
        <button class="delete-doc" data-delete-chat="${c.id}" title="Delete chat" aria-label="Delete chat">×</button>
      </div>`).join("")
    : '<div class="empty-library">Your saved chats appear here.</div>';
}
function resetThread() {
  $("messages").innerHTML = "";
  $("ask-empty").classList.remove("hidden");
  $("clear-chat").classList.add("hidden");
}
function newChat() {
  state.chatId = null;
  resetThread();
  loadChats();
  showView("ask");
}
async function openChat(id) {
  if (state.docCount === 0) { toast("Upload a document first."); return; }
  try {
    const chat = await api(`/api/chats/${id}`);
    state.unlocked = true; refreshCounts();
    state.chatId = chat.id;
    resetThread();
    startChatUi();
    for (const m of chat.messages) {
      const el = document.createElement("div");
      el.className = `message ${m.role}`;
      el.style.animation = "none";
      el.innerHTML = `<div class="message-label">${m.role === "user" ? "You" : "Context AI"}</div>
        <div class="bubble">${m.role === "user" ? escapeHtml(m.content) : formatAnswer(m.content)}</div>`;
      $("messages").appendChild(el);
    }
    showView("ask");
    loadChats();
    const t = $("thread");
    t.scrollTo({ top: t.scrollHeight, behavior: "instant" });
  } catch (err) { toast(err.message); }
}

/* ---------- upload ---------- */
function addFiles(fileList) {
  const notes = [];
  for (const file of fileList) {
    const ext = "." + file.name.split(".").pop().toLowerCase();
    if (!ALLOWED.includes(ext)) { notes.push(`${file.name} isn't a supported file type.`); continue; }
    if (file.size > MAX_MB * 1024 * 1024) { notes.push(`${file.name} is larger than ${MAX_MB} MB.`); continue; }
    if (!state.queue.some(i => i.file.name === file.name && i.file.size === file.size)) {
      state.queue.push({ file, status: "pending", error: "" });
    }
  }
  $("upload-status").textContent = notes.join(" ");
  renderQueue();
}
function renderQueue() {
  $("upload-queue").innerHTML = state.queue.map((item, i) => {
    const size = (item.file.size / 1024 / 1024).toFixed(2);
    const icon = { pending: "▤", working: "", done: "✓", error: "!" }[item.status];
    const right = item.status === "pending" && !state.uploading
      ? `<button class="q-remove" data-remove="${i}">Remove</button>`
      : item.status === "error" ? `<span class="q-msg">${escapeHtml(item.error)}</span>` : "";
    const note = item.status === "working" ? " · reading the file, scanned pages take longer" : "";
    return `
      <div class="queue-item ${item.status}">
        <span class="q-icon">${item.status === "working" ? '<i class="spinner"></i>' : icon}</span>
        <div class="q-body"><div class="q-name">${escapeHtml(item.file.name)}</div><div class="q-meta">${size} MB${note}</div>
          <div class="q-bar"><i></i></div></div>
        ${right}
      </div>`;
  }).join("");
  refreshUploadActions();
}
async function processFiles() {
  if (state.uploading) return;
  const todo = state.queue.filter(i => i.status === "pending" || i.status === "error");
  if (!todo.length) return;
  state.uploading = true;
  $("upload-status").textContent = "";
  let ok = 0;
  for (const item of todo) {
    item.status = "working"; item.error = ""; renderQueue();
    const form = new FormData(); form.append("file", item.file);
    try {
      await api("/api/upload", { method: "POST", body: form });
      item.status = "done"; ok++;
    } catch (err) {
      item.status = "error"; item.error = err.message;
    }
    renderQueue();
  }
  state.uploading = false;
  await loadDocuments();
  if (ok > 0) {
    state.unlocked = true; refreshCounts();
    toast(`${ok} document${ok === 1 ? "" : "s"} ready. Ask your first question.`);
    await new Promise(r => setTimeout(r, 700));
    state.queue = state.queue.filter(i => i.status === "error");
    renderQueue();
    newChat();
  } else {
    $("upload-status").textContent = "Nothing was processed. Check the message on the file and try again.";
  }
}

/* ---------- chat ---------- */
function nearBottom() {
  const t = $("thread");
  return t.scrollHeight - t.scrollTop - t.clientHeight < 140;
}
function scrollThread(instant = false) {
  const t = $("thread");
  t.scrollTo({ top: t.scrollHeight, behavior: instant ? "instant" : "smooth" });
}
function startChatUi() {
  $("ask-empty").classList.add("hidden");
  $("clear-chat").classList.remove("hidden");
}
function addUserMessage(text) {
  startChatUi();
  const el = document.createElement("div");
  el.className = "message user";
  el.innerHTML = `<div class="message-label">You</div><div class="bubble">${escapeHtml(text)}</div>`;
  $("messages").appendChild(el);
  scrollThread();
}
function addTyping() {
  const el = document.createElement("div");
  el.className = "message assistant";
  el.innerHTML = '<div class="message-label">Context AI</div><div class="bubble typing" aria-label="Thinking"><i></i><i></i><i></i><span>Thinking…</span></div>';
  $("messages").appendChild(el);
  scrollThread();
  return el;
}
function showBubble(el, text, isError = false) {
  el.classList.toggle("error", isError);
  el.innerHTML = '<div class="message-label">Context AI</div><div class="bubble"></div>';
  const bubble = el.querySelector(".bubble");
  bubble.textContent = text;
  return bubble;
}
async function askQuestion(question) {
  const q = (question || "").trim();
  if (!q || state.asking) return;
  if (!state.unlocked || state.docCount === 0) { showView("upload"); return; }
  state.asking = true;
  const input = $("question-input");
  input.value = ""; autosize(); updateSend();
  addUserMessage(q);
  const pending = addTyping();
  let bubble = null, text = "", streamError = "";

  try {
    let resp;
    try {
      resp = await fetch("/api/ask", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: q, top_k: 4, chat_id: state.chatId }),
      });
    } catch { throw new Error("Can't reach the server. Make sure it's still running."); }
    if (!resp.ok) {
      const data = await resp.json().catch(() => ({}));
      throw new Error(data.detail || "Something went wrong.");
    }

    const reader = resp.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      let nl;
      while ((nl = buffer.indexOf("\n")) >= 0) {
        const line = buffer.slice(0, nl).trim();
        buffer = buffer.slice(nl + 1);
        if (!line) continue;
        let ev;
        try { ev = JSON.parse(line); } catch { continue; }
        if (ev.chat_id) state.chatId = ev.chat_id;
        if (ev.t) {
          if (!bubble) { bubble = showBubble(pending, ""); bubble.classList.add("streaming"); }
          const stick = nearBottom();
          text += ev.t;
          bubble.textContent = text;
          if (stick) scrollThread(true);
        }
        if (ev.error) streamError = ev.error;
      }
    }
    if (bubble) { bubble.classList.remove("streaming"); bubble.innerHTML = formatAnswer(text); }
    if (streamError) {
      if (bubble) pending.insertAdjacentHTML("beforeend", `<div class="stream-error">${escapeHtml(streamError)}</div>`);
      else showBubble(pending, `I couldn't complete that request. ${streamError}`, true);
    } else if (!bubble) {
      showBubble(pending, "I didn't get an answer back. Please try again.", true);
    }
    scrollThread();
    loadChats();
  } catch (err) {
    if (bubble) bubble.classList.remove("streaming");
    showBubble(pending, `I couldn't complete that request. ${err.message}`, true);
  } finally {
    state.asking = false; updateSend(); input.focus();
  }
}
function autosize() {
  const t = $("question-input");
  t.style.height = "auto";
  t.style.height = Math.min(t.scrollHeight, 140) + "px";
}
function updateSend() {
  $("send-btn").disabled = state.asking || !$("question-input").value.trim();
}

/* ---------- events ---------- */
$("nav-upload").addEventListener("click", () => showView("upload"));
$("nav-ask").addEventListener("click", () => showView("ask"));
$("open-upload").addEventListener("click", () => showView("upload"));
$("skip-to-ask").addEventListener("click", () => showView("ask"));
$("tab-library").addEventListener("click", () => showTab("library"));
$("tab-chats").addEventListener("click", () => showTab("chats"));
$("new-chat-side").addEventListener("click", () => {
  if (!state.unlocked) { toast("Upload a document to start a chat."); return; }
  newChat();
});
$("clear-chat").addEventListener("click", newChat);

$("file-input").addEventListener("change", e => { addFiles(e.target.files); e.target.value = ""; });
const zone = $("drop-zone");
["dragenter", "dragover"].forEach(ev => zone.addEventListener(ev, e => { e.preventDefault(); zone.classList.add("dragover"); }));
["dragleave", "drop"].forEach(ev => zone.addEventListener(ev, e => { e.preventDefault(); zone.classList.remove("dragover"); }));
zone.addEventListener("drop", e => addFiles(e.dataTransfer.files));
$("process-files").addEventListener("click", processFiles);
$("upload-queue").addEventListener("click", e => {
  const btn = e.target.closest("[data-remove]");
  if (!btn) return;
  state.queue.splice(Number(btn.dataset.remove), 1);
  renderQueue();
});

const input = $("question-input");
input.addEventListener("input", () => { autosize(); updateSend(); });
input.addEventListener("keydown", e => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); askQuestion(input.value); }
});
$("send-btn").addEventListener("click", () => askQuestion(input.value));
$("composer").addEventListener("click", () => input.focus());
document.querySelectorAll(".suggestion").forEach(btn =>
  btn.addEventListener("click", () => askQuestion(btn.dataset.question)));

$("document-list").addEventListener("click", async e => {
  const btn = e.target.closest("[data-id]");
  if (!btn) return;
  if (!confirm("Delete this document and its indexed text?")) return;
  try {
    await api(`/api/documents/${btn.dataset.id}`, { method: "DELETE" });
    await loadDocuments();
    if (state.docCount === 0) { state.unlocked = false; refreshCounts(); showView("upload"); }
  } catch (err) { toast(err.message); }
});
$("chat-list").addEventListener("click", async e => {
  const del = e.target.closest("[data-delete-chat]");
  if (del) {
    e.stopPropagation();
    if (!confirm("Delete this chat?")) return;
    try {
      await api(`/api/chats/${del.dataset.deleteChat}`, { method: "DELETE" });
      if (state.chatId === del.dataset.deleteChat) { state.chatId = null; resetThread(); }
      await loadChats();
    } catch (err) { toast(err.message); }
    return;
  }
  const row = e.target.closest("[data-chat]");
  if (row) openChat(row.dataset.chat);
});

/* ---------- start ---------- */
(async function init() {
  await Promise.all([loadDocuments(), loadChats()]);
  showView("upload");
})();
