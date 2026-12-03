function getCsrfToken() {
  return document.querySelector('meta[name="csrf-token"]')?.content;
}

async function requestJson(url, payload = {}) {
  const headers = { "Content-Type": "application/json" };
  const csrfToken = getCsrfToken();
  if (csrfToken) headers["X-CSRFToken"] = csrfToken;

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

async function requestText(url) {
  const response = await fetch(url, {
    headers: { Accept: "application/json, text/plain;q=0.9" },
  });
  if (response.status === 401 || (response.redirected && response.url.includes("/login"))) {
    window.location.assign("/login");
    throw new Error("Authentication required.");
  }
  if (!response.ok) {
    const error = new Error(
      response.status === 404 ? "Conversation not found" : "Unable to retrieve conversation."
    );
    error.status = response.status;
    throw error;
  }
  return response.text();
}

export function createFlaskProvider() {
  return {
    kind: "flask",
    sendMessage({ userInput, searchQuery, conversationId }) {
      return requestJson("/", {
        user_input: userInput,
        search_query: searchQuery,
        conversation_id: conversationId,
      });
    },
    startNewConversation(conversationId) {
      return requestJson("/clear_memory", { conversation_id: conversationId });
    },
    getTranscript(conversationId) {
      return requestText(`/view_log?conversation_id=${encodeURIComponent(conversationId)}`);
    },
    archiveConversation(conversationId) {
      return requestJson("/archive_log", { conversation_id: conversationId });
    },
    deleteConversation(conversationId) {
      return requestJson("/delete_log", { conversation_id: conversationId });
    },
    async listArchives() {
      const response = await fetch("/list_archives", {
        headers: { Accept: "application/json" },
      });
      if (response.status === 401 || (response.redirected && response.url.includes("/login"))) {
        window.location.assign("/login");
        throw new Error("Authentication required.");
      }
      if (!response.ok) throw new Error("Unable to retrieve archives.");
      return response.json();
    },
    restoreArchive(conversationId) {
      return requestJson("/unarchive_log", { conversation_id: conversationId });
    },
  };
}
