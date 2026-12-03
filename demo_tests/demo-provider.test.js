import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import { createDemoProvider } from "../src/dfai/static/js/providers/demo-provider.js";

const responseData = JSON.parse(
  await readFile(new URL("../src/dfai/demo/responses.json", import.meta.url), "utf8")
);

class MemoryStorage {
  #items = new Map();
  getItem(key) { return this.#items.get(key) ?? null; }
  setItem(key, value) { this.#items.set(key, String(value)); }
  removeItem(key) { this.#items.delete(key); }
  clear() { this.#items.clear(); }
}

globalThis.localStorage = new MemoryStorage();
globalThis.fetch = async () => new Response(JSON.stringify(responseData), {
  status: 200,
  headers: { "Content-Type": "application/json" },
});

test("demo provider sends contextual canned replies and stores transcripts locally", async () => {
  localStorage.clear();
  const provider = createDemoProvider();
  const started = await provider.startNewConversation(null);
  const result = await provider.sendMessage({
    userInput: "Which inference providers does dfai support?",
    searchQuery: "",
    conversationId: started.conversation_id,
  });

  assert.match(result.response, /Ollama/);
  assert.match(result.response, /Oracle Cloud Infrastructure/);
  assert.equal(result.conversation_id, started.conversation_id);
  assert.match(result.chat_output, /YOU:\nWhich inference providers/);
  assert.match(await provider.getTranscript(started.conversation_id), /dfai:\n/);
  assert.ok(localStorage.getItem("dfai_demo_store_v1"));
});

test("demo provider archives, lists and restores a conversation", async () => {
  localStorage.clear();
  const provider = createDemoProvider();
  const started = await provider.startNewConversation(null);
  await provider.sendMessage({
    userInput: "Explain authentication security",
    searchQuery: "",
    conversationId: started.conversation_id,
  });

  const next = await provider.archiveConversation(started.conversation_id);
  assert.notEqual(next.conversation_id, started.conversation_id);
  const archives = await provider.listArchives();
  assert.equal(archives.length, 1);
  assert.match(archives[0].title, /Explain authentication/);

  const restored = await provider.restoreArchive(started.conversation_id);
  assert.equal(restored.conversation_id, started.conversation_id);
  assert.match(await provider.getTranscript(restored.conversation_id), /Explain authentication/);
  assert.equal((await provider.listArchives()).length, 0);
});

test("demo provider deletes the active conversation and replaces it", async () => {
  localStorage.clear();
  const provider = createDemoProvider();
  const started = await provider.startNewConversation(null);
  await provider.sendMessage({
    userInput: "Tell me about local browser history",
    searchQuery: "",
    conversationId: started.conversation_id,
  });

  const replacement = await provider.deleteConversation(started.conversation_id);
  assert.notEqual(replacement.conversation_id, started.conversation_id);
  await assert.rejects(
    provider.getTranscript(started.conversation_id),
    { message: "Conversation not found" }
  );
  assert.equal(await provider.getTranscript(replacement.conversation_id), "No messages in this conversation yet.");
});
