(() => {
  "use strict";

  const root = document.querySelector("[data-chat-root]");
  if (!root) return;

  const mode = root.dataset.chatMode;
  const isWidget = mode === "widget";
  const panel = document.getElementById("sugar-chat-panel");
  const launcher = root.querySelector("[data-chat-launcher]");
  const status = root.querySelector("[data-chat-status]");
  const consent = root.querySelector("[data-chat-consent]");
  const consentAccept = root.querySelector("[data-consent-accept]");
  const consentCancel = root.querySelector("[data-consent-cancel]");
  const contextToggle = root.querySelector("[data-profile-context]");
  const intro = root.querySelector("[data-chat-intro]");
  const introToggle = root.querySelector("[data-chat-intro-toggle]");
  const suggestions = root.querySelector("[data-chat-suggestions]");
  const loaded = { ai: false, doctor: false };
  const state = {
    activeKind: "ai",
    consentAccepted: false,
    pendingConsentMessage: "",
    busy: false,
  };

  function requestError(message, statusCode) {
    const error = new Error(message);
    error.status = statusCode;
    return error;
  }

  function setStatus(message) {
    status.textContent = message;
  }

  function setAiConversationState(hasMessages) {
    intro.hidden = hasMessages;
    introToggle.hidden = !hasMessages;
    introToggle.setAttribute("aria-expanded", "false");
    introToggle.textContent = "Show safety & privacy info";
    suggestions.hidden = hasMessages;
  }

  function csrfToken() {
    const formToken = root.querySelector("[name=csrfmiddlewaretoken]");
    return formToken ? formToken.value : "";
  }

  async function requestJson(url, options = {}) {
    const headers = { Accept: "application/json", ...(options.headers || {}) };
    if (options.method === "POST") {
      headers["Content-Type"] = "application/json";
      headers["X-CSRFToken"] = csrfToken();
    }
    let response;
    try {
      response = await fetch(url, {
        ...options,
        headers,
        credentials: "same-origin",
        redirect: "follow",
      });
    } catch {
      throw new Error("Could not reach SugarLert. Check your connection and try again.");
    }
    if (response.redirected || response.status === 401) {
      throw requestError("Your session may have expired. Please sign in again.", 401);
    }
    let data = {};
    try {
      data = await response.json();
    } catch {
      if (!response.ok) {
        throw requestError("The request could not be completed. Please try again.", response.status);
      }
    }
    if (!response.ok) {
      if (response.status === 429) {
        throw requestError(data.error || "Chat limit reached. Please try again later.", response.status);
      }
      if (response.status === 500) {
        throw requestError("SugarLert could not complete that request. Please try again.", response.status);
      }
      throw requestError(data.error || "The request could not be completed.", response.status);
    }
    return data;
  }

  function addTextFormatting(container, text) {
    const lines = String(text).split(/\r?\n/);
    let list = null;
    let paragraph = null;
    const finishParagraph = () => {
      paragraph = null;
    };
    lines.forEach((line) => {
      const bullet = line.match(/^\s*[-*]\s+(.+)$/);
      if (bullet) {
        finishParagraph();
        if (!list) {
          list = document.createElement("ul");
          container.appendChild(list);
        }
        const item = document.createElement("li");
        item.textContent = bullet[1];
        list.appendChild(item);
        return;
      }
      list = null;
      if (!line) {
        finishParagraph();
        return;
      }
      if (!paragraph) {
        paragraph = document.createElement("p");
        container.appendChild(paragraph);
      } else {
        paragraph.appendChild(document.createElement("br"));
      }
      paragraph.appendChild(document.createTextNode(line));
    });
  }

  function addMessage(kind, item) {
    const container = root.querySelector(`[data-chat-messages="${kind}"]`);
    const empty = container.querySelector(".sugar-chat__empty");
    if (empty) empty.remove();

    const bubble = document.createElement("article");
    bubble.className = `sugar-chat__message sugar-chat__message--${item.role === "user" ? "user" : "assistant"}`;
    addTextFormatting(bubble, item.content);
    if (item.status) {
      const sent = document.createElement("span");
      sent.className = "sugar-chat__message-status";
      sent.textContent = item.status;
      bubble.appendChild(sent);
    }
    container.appendChild(bubble);
    container.scrollTop = container.scrollHeight;
  }

  function showEmpty(kind) {
    const container = root.querySelector(`[data-chat-messages="${kind}"]`);
    if (container.childElementCount) return;
    const empty = document.createElement("p");
    empty.className = "sugar-chat__empty";
    empty.textContent = kind === "doctor"
      ? "This is only a preview. Messages are saved here, but no doctor is connected and no reply will be sent."
      : "Ask about sugar and nutrition, healthy habits, or how to use SugarLert.";
    container.appendChild(empty);
  }

  async function loadHistory(kind) {
    if (loaded[kind]) return;
    const url = root.dataset[`${kind}History`];
    const data = await requestJson(url);
    data.messages.forEach((item) => addMessage(kind, item));
    showEmpty(kind);
    if (kind === "ai") {
      state.consentAccepted = data.consent_accepted;
      contextToggle.checked = data.use_profile_context;
      setAiConversationState(data.messages.length > 0);
    }
    loaded[kind] = true;
  }

  function showPanel() {
    panel.hidden = false;
    launcher.setAttribute("aria-expanded", "true");
    setStatus("");
    root.querySelector('[data-chat-tab="ai"]').focus();
    Promise.all([loadHistory(state.activeKind), loadPreferences()])
      .catch((error) => setStatus(error.message));
  }

  async function loadPreferences() {
    const data = await requestJson(root.dataset.settings);
    state.consentAccepted = data.consent_accepted;
    contextToggle.checked = data.use_profile_context;
  }

  function hidePanel() {
    panel.hidden = true;
    consent.hidden = true;
    launcher.setAttribute("aria-expanded", "false");
    launcher.focus();
  }

  function switchTab(kind) {
    state.activeKind = kind;
    root.querySelectorAll("[data-chat-tab]").forEach((tab) => {
      const active = tab.dataset.chatTab === kind;
      tab.classList.toggle("is-active", active);
      tab.setAttribute("aria-selected", String(active));
      tab.tabIndex = active ? 0 : -1;
    });
    root.querySelectorAll("[data-chat-panel]").forEach((content) => {
      content.hidden = content.dataset.chatPanel !== kind;
    });
    root.querySelector(`[data-chat-tab="${kind}"]`).focus();
    setStatus("");
    loadHistory(kind).catch((error) => setStatus(error.message));
  }

  function setBusy(kind, busy) {
    state.busy = busy;
    root.querySelectorAll("[data-chat-form] .sugar-chat__send").forEach((button) => {
      button.disabled = busy;
    });
    root.querySelectorAll("[data-chat-form] [name=message]").forEach((input) => {
      input.disabled = busy;
    });
    const indicator = root.querySelector(`[data-chat-typing="${kind}"]`);
    if (indicator) indicator.hidden = !busy;
  }

  async function sendMessage(kind, text) {
    if (state.busy) return;
    setStatus("");
    setBusy(kind, true);
    try {
      const data = await requestJson(root.dataset[`${kind}Send`], {
        method: "POST",
        body: JSON.stringify({ message: text }),
      });
      if (kind === "ai") {
        addMessage(kind, data.user_message);
        addMessage(kind, data.assistant_message);
        setAiConversationState(true);
      } else {
        addMessage(kind, data.message);
      }
      const form = root.querySelector(`[data-chat-form="${kind}"]`);
      form.elements.message.value = "";
      updateCount(kind);
    } catch (error) {
      if (error.status === 428) {
        openConsent(text);
      } else {
        setStatus(error.message);
        if (loaded[kind]) {
          loaded[kind] = false;
          loadHistory(kind).catch((historyError) => setStatus(historyError.message));
        }
      }
    } finally {
      setBusy(kind, false);
    }
  }

  function openConsent(message) {
    state.pendingConsentMessage = message;
    consent.hidden = false;
    consentAccept.focus();
  }

  async function acceptConsent() {
    consentAccept.disabled = true;
    try {
      const data = await requestJson(root.dataset.settingsUpdate, {
        method: "POST",
        body: JSON.stringify({ accept_ai_notice: true }),
      });
      state.consentAccepted = data.consent_accepted;
      const pending = state.pendingConsentMessage;
      state.pendingConsentMessage = "";
      consent.hidden = true;
      root.querySelector('[data-chat-form="ai"] [name="message"]').value = pending;
      await sendMessage("ai", pending);
    } catch (error) {
      setStatus(error.message);
    } finally {
      consentAccept.disabled = false;
    }
  }

  function updateCount(kind) {
    const input = root.querySelector(`[data-chat-form="${kind}"] [name="message"]`);
    root.querySelector(`[data-chat-count="${kind}"]`).textContent = `${input.value.length} / 1000`;
  }

  async function clearHistory(kind) {
    if (!window.confirm("Permanently clear this chat history?")) return;
    setStatus("");
    try {
      await requestJson(root.dataset[`${kind}Clear`], { method: "POST", body: "{}" });
      root.querySelector(`[data-chat-messages="${kind}"]`).replaceChildren();
      loaded[kind] = true;
      showEmpty(kind);
      if (kind === "ai") setAiConversationState(false);
    } catch (error) {
      setStatus(error.message);
    }
  }

  if (isWidget) {
    launcher.addEventListener("click", () => {
      if (panel.hidden) showPanel();
      else hidePanel();
    });
    root.querySelector("[data-chat-close]").addEventListener("click", hidePanel);
  } else {
    Promise.all([loadHistory("ai"), loadPreferences()])
      .catch((error) => setStatus(error.message));
  }
  root.querySelectorAll("[data-chat-tab]").forEach((tab) => {
    tab.addEventListener("click", () => switchTab(tab.dataset.chatTab));
    tab.addEventListener("keydown", (event) => {
      if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
        event.preventDefault();
        switchTab(tab.dataset.chatTab === "ai" ? "doctor" : "ai");
      }
    });
  });
  root.querySelectorAll("[data-chat-form]").forEach((form) => {
    const kind = form.dataset.chatForm;
    form.elements.message.addEventListener("input", () => updateCount(kind));
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      const text = form.elements.message.value.trim();
      if (!text || state.busy) return;
      if (kind === "ai" && !state.consentAccepted) {
        openConsent(text);
      } else {
        sendMessage(kind, text);
      }
    });
  });
  root.querySelectorAll("[data-chat-clear]").forEach((button) => {
    button.addEventListener("click", () => clearHistory(button.dataset.chatClear));
  });
  root.querySelectorAll("[data-chat-suggestions] button").forEach((button) => {
    button.addEventListener("click", () => {
      const input = root.querySelector('[data-chat-form="ai"] [name="message"]');
      input.value = button.textContent;
      updateCount("ai");
      input.focus();
    });
  });
  introToggle.addEventListener("click", () => {
    const expanded = introToggle.getAttribute("aria-expanded") !== "true";
    intro.hidden = !expanded;
    introToggle.setAttribute("aria-expanded", String(expanded));
    introToggle.textContent = expanded
      ? "Hide safety & privacy info"
      : "Show safety & privacy info";
  });
  contextToggle.addEventListener("change", async () => {
    contextToggle.disabled = true;
    setStatus("");
    try {
      await requestJson(root.dataset.settingsUpdate, {
        method: "POST",
        body: JSON.stringify({ use_profile_context: contextToggle.checked }),
      });
    } catch (error) {
      contextToggle.checked = !contextToggle.checked;
      setStatus(error.message);
    } finally {
      contextToggle.disabled = false;
    }
  });
  consentAccept.addEventListener("click", acceptConsent);
  consentCancel.addEventListener("click", () => {
    state.pendingConsentMessage = "";
    consent.hidden = true;
    root.querySelector('[data-chat-form="ai"] [name="message"]').focus();
  });

  document.addEventListener("keydown", (event) => {
    if (panel.hidden) return;
    if (event.key === "Escape") {
      if (!consent.hidden) {
        event.preventDefault();
        consent.hidden = true;
        state.pendingConsentMessage = "";
        root.querySelector('[data-chat-form="ai"] [name="message"]').focus();
      } else if (isWidget) {
        event.preventDefault();
        hidePanel();
      }
      return;
    }
    if (!isWidget && consent.hidden) return;
    if (event.key !== "Tab") return;
    const focusScope = consent.hidden ? panel : consent.querySelector('[role="alertdialog"]');
    const focusable = [...focusScope.querySelectorAll("button:not(:disabled), textarea, input:not(:disabled)")]
      .filter((element) => !element.closest("[hidden]"));
    if (!focusable.length) return;
    const first = focusable[0];
    const last = focusable[focusable.length - 1];
    if (!focusScope.contains(document.activeElement)) {
      event.preventDefault();
      (event.shiftKey ? last : first).focus();
      return;
    }
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  });
})();
