const STORAGE_KEY = "dfai_demo_store_v1";
const EMPTY_STORE = { version: 1, conversations: [], archives: [] };
let responseLibraryPromise;

function readStore() {
  try {
    const parsed = JSON.parse(localStorage.getItem(STORAGE_KEY) || "null");
    if (
      parsed?.version === 1 &&
      Array.isArray(parsed.conversations) &&
      Array.isArray(parsed.archives)
    ) {
      return parsed;
    }
  } catch (error) {
    console.warn("Unable to read local demo conversations.", error);
  }
  return structuredClone(EMPTY_STORE);
}

function writeStore(store) {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(store));
  } catch (error) {
    console.error("Unable to save local demo conversations.", error);
    throw new Error("Browser storage is unavailable. Check your browser's site-data settings.");
  }
}

function newId() {
  if (globalThis.crypto?.randomUUID) return globalThis.crypto.randomUUID();
  return `demo-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

function createConversation() {
  const now = new Date().toISOString();
  return { id: newId(), createdAt: now, updatedAt: now, messages: [] };
}

function findConversation(store, id) {
  return store.conversations.find((conversation) => conversation.id === String(id));
}

function transcriptFor(conversation) {
  if (!conversation || conversation.messages.length === 0) {
    return "No messages in this conversation yet.";
  }
  return conversation.messages
    .map((message) => `${message.role === "user" ? "YOU" : "dfai"}:\n${message.content}`)
    .join("\n\n");
}

async function loadResponses() {
  if (!responseLibraryPromise) {
    const responseUrl = new URL("../../data/responses.json", import.meta.url);
    responseLibraryPromise = fetch(responseUrl).then(async (response) => {
      if (!response.ok) throw new Error("Unable to load demonstration responses.");
      const data = await response.json();
      if (!Array.isArray(data)) throw new Error("Invalid demonstration response data.");
      return data;
    });
  }
  return responseLibraryPromise;
}

async function generateResponse(userInput, conversation) {
  let library;
  try {
    library = await loadResponses();
  } catch (error) {
    console.error(error);
    return "The built-in response library could not be loaded. Refresh the page and try again.";
  }

  const normalised = userInput.toLocaleLowerCase();
  const match = library.find((entry) =>
    entry.keywords?.some((keyword) => {
      const term = keyword.toLocaleLowerCase();
      if (term.includes(" ")) return normalised.includes(term);
      return normalised.split(/[^a-z0-9]+/u).includes(term);
    })
  );
  const selected = match || {
    response:
      "This static preview uses a small library of built-in responses rather than a live language model. Try asking about security, authentication, Ollama, OCI, application architecture, conversation history or administration.\n\nYour message has been saved in this browser's local demonstration history.",
  };

  const exchangeCount = conversation.messages.filter((message) => message.role === "user").length;
  if (exchangeCount > 1) {
    return `${selected.response}\n\n[Local preview · exchange ${exchangeCount} in this conversation]`;
  }
  return selected.response;
}

export function createDemoProvider() {
  return {
    kind: "demo",

    async sendMessage({ userInput, searchQuery, conversationId }) {
      const store = readStore();
      let conversation = conversationId ? findConversation(store, conversationId) : null;
      if (conversationId && !conversation) {
        const error = new Error("Conversation not found");
        error.status = 404;
        throw error;
      }
      if (!conversation) {
        conversation = createConversation();
        store.conversations.push(conversation);
      }

      const message = String(userInput || "").trim();
      if (!message) throw new Error("Enter a message to continue.");
      conversation.messages.push({ role: "user", content: message, createdAt: new Date().toISOString() });
      const response = await generateResponse(message, conversation);
      const combinedResponse = searchQuery
        ? `${response}\n\nWeb context is unavailable in the static demonstration.`
        : response;
      conversation.messages.push({ role: "assistant", content: combinedResponse, createdAt: new Date().toISOString() });
      conversation.updatedAt = new Date().toISOString();
      writeStore(store);

      return {
        conversation_id: conversation.id,
        response: combinedResponse,
        chat_output: transcriptFor(conversation),
      };
    },

    async startNewConversation(conversationId) {
      const store = readStore();
      const existing = conversationId ? findConversation(store, conversationId) : null;
      if (existing?.messages.length) {
        store.conversations = store.conversations.filter((item) => item.id !== existing.id);
        existing.archivedAt = new Date().toISOString();
        store.archives.push(existing);
      } else if (existing) {
        store.conversations = store.conversations.filter((item) => item.id !== existing.id);
      }
      const conversation = createConversation();
      store.conversations.push(conversation);
      writeStore(store);
      return {
        conversation_id: conversation.id,
        message: "New local demonstration conversation started.",
      };
    },

    async getTranscript(conversationId) {
      const store = readStore();
      const conversation = findConversation(store, conversationId);
      if (!conversation) {
        const error = new Error("Conversation not found");
        error.status = 404;
        throw error;
      }
      return transcriptFor(conversation);
    },

    async archiveConversation(conversationId) {
      return this.startNewConversation(conversationId);
    },

    async deleteConversation(conversationId) {
      const store = readStore();
      store.conversations = store.conversations.filter((item) => item.id !== String(conversationId));
      const conversation = createConversation();
      store.conversations.push(conversation);
      writeStore(store);
      return {
        conversation_id: conversation.id,
        message: "Local demonstration conversation deleted.",
      };
    },

    async listArchives() {
      const store = readStore();
      return [...store.archives]
        .sort((left, right) => String(right.archivedAt).localeCompare(String(left.archivedAt)))
        .map((conversation) => ({
          id: conversation.id,
          title: conversation.messages.find((message) => message.role === "user")?.content.slice(0, 58) || "Archived conversation",
          archived_at: new Date(conversation.archivedAt).toLocaleString(),
        }));
    },

    async restoreArchive(conversationId) {
      const store = readStore();
      const index = store.archives.findIndex((item) => item.id === String(conversationId));
      if (index < 0) throw new Error("Archived conversation not found.");
      const [conversation] = store.archives.splice(index, 1);
      delete conversation.archivedAt;
      conversation.updatedAt = new Date().toISOString();
      store.conversations.push(conversation);
      writeStore(store);
      return {
        conversation_id: conversation.id,
        message: "Local demonstration conversation restored.",
      };
    },
  };
}
