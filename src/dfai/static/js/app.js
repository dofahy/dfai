import { initialiseHistory } from "./history.js";
import { initialiseTheme } from "./theme.js";

const isDemo = document.body.dataset.provider === "demo";
const providerModule = isDemo
  ? await import("./providers/demo-provider.js")
  : await import("./providers/flask-provider.js");
const provider = isDemo
  ? providerModule.createDemoProvider()
  : providerModule.createFlaskProvider();
const textarea = document.getElementById("input");
const searchInput = document.getElementById("search_query");
const sendButton = document.getElementById("send_button");
const output = document.getElementById("output");
const transcript = document.querySelector(".chat-output pre");
const conversationKey = `dfai_conversation_id:${document.body.dataset.userId || "default"}`;

function getConversationId() {
  const value = localStorage.getItem(conversationKey);
  if (!value) return null;
  if (provider.kind === "demo") return value;

  const numericId = Number(value);
  if (!Number.isSafeInteger(numericId) || numericId <= 0) {
    localStorage.removeItem(conversationKey);
    return null;
  }
  return numericId;
}

function setConversationId(id) {
  if (id === null || id === undefined || id === "") {
    localStorage.removeItem(conversationKey);
  } else {
    localStorage.setItem(conversationKey, String(id));
  }
}

function clearConversationDisplay() {
  output.textContent = "";
  transcript.textContent = "No messages in this conversation yet.";
}

async function refreshTranscript() {
  const conversationId = getConversationId();
  if (!conversationId) {
    transcript.textContent = "No messages in this conversation yet.";
    return;
  }
  transcript.textContent = await provider.getTranscript(conversationId);
}

textarea.addEventListener("input", () => {
  textarea.style.height = "auto";
  textarea.style.height = `${Math.max(154, textarea.scrollHeight)}px`;
});

async function sendMessage() {
  const userInput = textarea.value;
  const searchQuery = searchInput.value;
  if (!userInput.trim() && !searchQuery.trim()) {
    textarea.focus();
    return;
  }

  textarea.value = "";
  textarea.style.height = "";
  if (!searchInput.disabled) searchInput.value = "";
  sendButton.disabled = true;
  output.textContent = "Processing request...";

  const payload = {
    userInput,
    searchQuery,
    conversationId: getConversationId(),
  };

  try {
    let data;
    try {
      data = await provider.sendMessage(payload);
    } catch (error) {
      // A stale local conversation identifier can survive a database reset.
      if (error.status !== 404 || error.message !== "Conversation not found") throw error;
      setConversationId(null);
      data = await provider.sendMessage({ ...payload, conversationId: null });
    }

    setConversationId(data.conversation_id);
    output.textContent = data.response;
    transcript.textContent = data.chat_output || await provider.getTranscript(data.conversation_id);
    window.scrollTo({ top: 0, behavior: "smooth" });
  } catch (error) {
    console.error("Chat error:", error);
    output.textContent = `Error: ${error.message}`;
  } finally {
    sendButton.disabled = false;
  }
}

textarea.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    sendMessage();
  }
});

sendButton.addEventListener("click", sendMessage);

document.getElementById("clearMemoryButton").addEventListener("click", async () => {
  try {
    const data = await provider.startNewConversation(getConversationId());
    setConversationId(data.conversation_id);
    clearConversationDisplay();
    window.alert(data.message);
  } catch (error) {
    console.error("Error starting conversation:", error);
    window.alert(error.message);
  }
});

initialiseTheme();
initialiseHistory({
  provider,
  getConversationId,
  setConversationId,
  clearConversationDisplay,
  refreshTranscript,
});

// Restore the active local conversation when the visitor returns to the demo.
const savedConversationId = getConversationId();
if (savedConversationId) {
  refreshTranscript().catch((error) => {
    if (error.status === 404) setConversationId(null);
    else console.warn("Unable to restore the current conversation.", error);
  });
}
