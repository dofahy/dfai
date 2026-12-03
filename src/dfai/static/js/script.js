const textarea = document.getElementById("input");

// Conversation IDs are scoped to the signed-in user. This prevents a second
// account in the same browser from reusing another account's conversation ID.
const CONVERSATION_KEY = `dfai_conversation_id:${document.body.dataset.userId || "default"}`;

function getConversationId() {
  const value = localStorage.getItem(CONVERSATION_KEY);
  if (!value) {
    return null;
  }

  const conversationId = Number(value);
  if (!Number.isSafeInteger(conversationId) || conversationId <= 0) {
    localStorage.removeItem(CONVERSATION_KEY);
    return null;
  }

  return conversationId;
}

function setConversationId(id) {
  if (id === null || id === undefined) {
    localStorage.removeItem(CONVERSATION_KEY);
  } else {
    localStorage.setItem(CONVERSATION_KEY, String(id));
  }
}

function getCsrfToken() {
  return document.querySelector('meta[name="csrf-token"]')?.content;
}

async function postJson(url, payload = {}) {
  const csrfToken = getCsrfToken();
  const headers = {
    "Content-Type": "application/json",
  };

  if (csrfToken) {
    headers["X-CSRFToken"] = csrfToken;
  }

  const response = await fetch(url, {
    method: "POST",
    headers,
    body: JSON.stringify(payload),
  });

  const contentType = response.headers.get("content-type") || "";
  const data = contentType.includes("application/json")
    ? await response.json()
    : {};

  if (response.status === 401) {
    window.location.assign("/login");
    throw new Error(data.error || "Authentication required.");
  }

  if (!response.ok) {
    const error = new Error(data.error || "Request failed.");
    error.status = response.status;
    throw error;
  }

  return data;
}

function clearConversationDisplay() {
  document.getElementById("output").textContent = "";
  document.querySelector(".chat-output pre").textContent = "";
}

// Expand the message field as text is entered.
textarea.addEventListener("input", () => {
  textarea.style.height = "auto";
  textarea.style.height = `${Math.max(154, textarea.scrollHeight)}px`;
});

// Send a chat message.
async function sendMessage() {
  const userInput = textarea.value;
  const searchQuery = document.getElementById("search_query").value;

  if (!userInput.trim() && !searchQuery.trim()) {
    textarea.focus();
    return;
  }

  textarea.value = "";
  textarea.style.height = "";
  document.getElementById("search_query").value = "";

  const payload = {
    user_input: userInput,
    search_query: searchQuery,
    conversation_id: getConversationId(),
  };

  const output = document.getElementById("output");
  output.textContent = "Processing request...";

  try {
    let data;
    try {
      data = await postJson("/", payload);
    } catch (error) {
      // A stale localStorage ID can remain after a database reset, restore or
      // account switch. Discard it and retry once as a new conversation.
      if (error.status !== 404 || error.message !== "Conversation not found") {
        throw error;
      }
      setConversationId(null);
      data = await postJson("/", { ...payload, conversation_id: null });
    }

    setConversationId(data.conversation_id);
    output.textContent = data.response;

    if (data.chat_output) {
      document.querySelector(".chat-output pre").textContent =
        data.chat_output;
    }

    window.scrollTo({ top: 0, behavior: "smooth" });
  } catch (error) {
    console.error("Chat error:", error);
    output.textContent = `Error: ${error.message}`;
  }
}

// Enter submits; Shift+Enter inserts a newline.
textarea.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    sendMessage();
  }
});

document.getElementById("send_button").addEventListener("click", sendMessage);

// Start a new conversation.
document.getElementById("clearMemoryButton").addEventListener(
  "click",
  async () => {
    try {
      const data = await postJson("/clear_memory", {
        conversation_id: getConversationId(),
      });

      setConversationId(data.conversation_id);
      clearConversationDisplay();
      alert(data.message);
    } catch (error) {
      console.error("Error clearing conversation:", error);
      alert(error.message);
    }
  }
);

// Theme preference. The Matrix-inspired dark theme is the default.
const themeToggle = document.getElementById("dark-mode-toggle");
const savedTheme = localStorage.getItem("darkMode");
const darkThemeEnabled = savedTheme !== "disabled";

themeToggle.checked = darkThemeEnabled;
document.body.classList.toggle("light-mode", !darkThemeEnabled);

themeToggle.addEventListener("change", () => {
  const enabled = themeToggle.checked;
  document.body.classList.toggle("light-mode", !enabled);
  localStorage.setItem("darkMode", enabled ? "enabled" : "disabled");
});

// Conversation history side panel.
const viewLogButton = document.getElementById("view-log-button");
const logDrawer = document.getElementById("log-drawer");
const logBackdrop = document.getElementById("log-backdrop");
const logContent = document.getElementById("log-content");
const appShell = document.getElementById("app-shell");
const drawerCloseButtons = document.querySelectorAll(".close-log-button");

function openLogDrawer() {
  logDrawer.inert = false;
  logDrawer.setAttribute("aria-hidden", "false");
  logDrawer.classList.add("is-open");
  viewLogButton.setAttribute("aria-expanded", "true");
  logBackdrop.classList.add("is-visible");
  logBackdrop.setAttribute("aria-hidden", "false");
  document.body.classList.add("drawer-open");
  appShell.inert = true;
  drawerCloseButtons[0].focus();
}

function closeLogDrawer() {
  if (!logDrawer.classList.contains("is-open")) {
    return;
  }

  logDrawer.classList.remove("is-open");
  viewLogButton.setAttribute("aria-expanded", "false");
  logDrawer.setAttribute("aria-hidden", "true");
  logDrawer.inert = true;
  logBackdrop.classList.remove("is-visible");
  logBackdrop.setAttribute("aria-hidden", "true");
  document.body.classList.remove("drawer-open");
  appShell.inert = false;
  viewLogButton.focus({ preventScroll: true });
}

viewLogButton.addEventListener("click", async () => {
  openLogDrawer();
  logContent.textContent = "Retrieving conversation...";

  const conversationId = getConversationId();
  if (!conversationId) {
    logContent.textContent = "No current conversation.";
    return;
  }

  try {
    const response = await fetch(
      `/view_log?conversation_id=${encodeURIComponent(conversationId)}`,
      { headers: { Accept: "application/json, text/plain;q=0.9" } }
    );

    if (response.status === 401 || (response.redirected && response.url.includes("/login"))) {
      window.location.assign("/login");
      return;
    }

    if (!response.ok) {
      throw new Error("Unable to retrieve conversation.");
    }

    logContent.textContent = await response.text();
  } catch (error) {
    console.error("Error retrieving conversation:", error);
    logContent.textContent = `Unable to retrieve conversation.\n\n${error.message}`;
  }
});

drawerCloseButtons.forEach((button) => {
  button.addEventListener("click", closeLogDrawer);
});

logBackdrop.addEventListener("click", closeLogDrawer);

// Archive the current conversation.
document.querySelectorAll(".archive-log-button").forEach((button) => {
  button.addEventListener("click", async () => {
    try {
      const data = await postJson("/archive_log", {
        conversation_id: getConversationId(),
      });

      setConversationId(data.conversation_id);
      clearConversationDisplay();
      closeLogDrawer();
      alert(data.message);
    } catch (error) {
      console.error("Error archiving conversation:", error);
      alert(error.message);
    }
  });
});

// Delete the current conversation.
document.querySelectorAll(".delete-log-button").forEach((button) => {
  button.addEventListener("click", async () => {
    const confirmed = confirm(
      "Permanently delete this conversation and all its messages?"
    );

    if (!confirmed) {
      return;
    }

    try {
      const data = await postJson("/delete_log", {
        conversation_id: getConversationId(),
      });

      setConversationId(data.conversation_id);
      clearConversationDisplay();
      closeLogDrawer();
      alert(data.message);
    } catch (error) {
      console.error("Error deleting conversation:", error);
      alert(error.message);
    }
  });
});

// Archive picker dialog.
const archivesModal = document.getElementById("archives-modal");
const archivesBackdrop = document.getElementById("archives-backdrop");
const archiveList = document.getElementById("archive-list");
const archiveCount = document.getElementById("archive-file-count");

function openArchivesModal() {
  archivesModal.style.display = "flex";
  archivesModal.setAttribute("aria-hidden", "false");
  archivesBackdrop.style.display = "block";
  archivesBackdrop.setAttribute("aria-hidden", "false");
  if (logDrawer.classList.contains("is-open")) {
    logDrawer.inert = true;
  }
  const closeButton = archivesModal.querySelector(".close-archives-button");
  closeButton.focus();
}

function closeArchivesModal() {
  archivesModal.style.display = "none";
  archivesModal.setAttribute("aria-hidden", "true");
  archivesBackdrop.style.display = "none";
  archivesBackdrop.setAttribute("aria-hidden", "true");
  const archivesButton = document.querySelector(".archives-log-button");
  if (logDrawer.classList.contains("is-open")) {
    logDrawer.inert = false;
    archivesButton.focus();
  }
}

document.querySelectorAll(".archives-log-button").forEach((button) => {
  button.addEventListener("click", async () => {
    try {
      const response = await fetch("/list_archives", {
        headers: { Accept: "application/json" },
      });

      if (response.status === 401 || (response.redirected && response.url.includes("/login"))) {
        window.location.assign("/login");
        return;
      }

      if (!response.ok) {
        throw new Error("Unable to retrieve archives.");
      }

      const archives = await response.json();
      archiveList.replaceChildren();
      archiveCount.textContent = `Select an archive to restore. Total archives: ${archives.length}`;

      if (archives.length === 0) {
        const noItem = document.createElement("li");
        noItem.className = "archive-empty";
        noItem.textContent = "No archives found.";
        archiveList.appendChild(noItem);
      } else {
        archives.forEach((archive) => {
          const item = document.createElement("li");
          const restoreButton = document.createElement("button");
          const title = document.createElement("span");
          const date = document.createElement("span");

          restoreButton.type = "button";
          restoreButton.className = "archive-item";
          title.textContent = `${archive.title} (#${archive.id})`;
          date.className = "archive-item__date";
          date.textContent = archive.archived_at || "ARCHIVED";
          restoreButton.append(title, date);

          restoreButton.addEventListener("click", async () => {
            try {
              const data = await postJson("/unarchive_log", {
                conversation_id: archive.id,
              });

              setConversationId(data.conversation_id);
              closeArchivesModal();
              closeLogDrawer();
              alert(data.message);
            } catch (error) {
              console.error("Error restoring conversation:", error);
              alert(error.message);
            }
          });

          item.appendChild(restoreButton);
          archiveList.appendChild(item);
        });
      }

      openArchivesModal();
    } catch (error) {
      console.error("Error fetching archives:", error);
      alert(error.message);
    }
  });
});

document.querySelectorAll(".close-archives-button").forEach((button) => {
  button.addEventListener("click", closeArchivesModal);
});

archivesBackdrop.addEventListener("click", closeArchivesModal);

document.addEventListener("keydown", (event) => {
  if (event.key !== "Escape") {
    return;
  }

  if (archivesModal.style.display === "flex") {
    closeArchivesModal();
    return;
  }

  closeLogDrawer();
});
