import test from "node:test";
import assert from "node:assert/strict";
import worker, { handleUpdate, resolveIntent } from "./worker.js";

const ENV = {
  BOSS_WEBHOOK_SECRET: "test-secret-value",
  BOSS_CHAT_ID: "777",
  BOSS_BOT_TOKEN: "test-token-value",
  BOSS_DISPATCH_TOKEN: "test-gh-token",
  BOSS_REPO: "anshriwaazo/Riwaazo",
  GEMINI_API_KEY: "test-gemini-key",
  GROQ_API_KEY: "test-groq-key",
};

const update = (text, chatId = "777", type = "private") => ({
  update_id: 1,
  message: { text, chat: { id: chatId, type } },
});

const llmReply = (intent) => ({
  ok: true,
  json: async () => ({ choices: [{ message: { content: JSON.stringify({ intent }) } }] }),
});

test("rejects invalid webhook secret with 401 and sends nothing", async () => {
  const sent = [];
  const req = new Request("https://boss.example/webhook", {
    method: "POST",
    headers: { "X-Telegram-Bot-Api-Secret-Token": "wrong" },
    body: JSON.stringify(update("show leads")),
  });
  const res = await worker.fetch(req, ENV, {
    send: (t) => { sent.push(t); return Promise.resolve(true); },
  });
  assert.equal(res.status, 401);
  assert.equal(sent.length, 0);
});

test("ignores chat IDs other than the Chairperson", async () => {
  const sent = [];
  const req = new Request("https://boss.example/webhook", {
    method: "POST",
    headers: { "X-Telegram-Bot-Api-Secret-Token": ENV.BOSS_WEBHOOK_SECRET },
    body: JSON.stringify(update("show leads", "999")),
  });
  const res = await worker.fetch(req, ENV, {
    send: (t) => { sent.push(t); return Promise.resolve(true); },
  });
  assert.equal(res.status, 200);
  assert.equal(sent.length, 0);
});

test("ignores group chats even with matching ID", async () => {
  const sent = [];
  const out = await handleUpdate(update("show leads", "777", "group"), ENV, {
    send: (t) => { sent.push(t); return Promise.resolve(true); },
  });
  assert.equal(out.ignored, true);
  assert.equal(sent.length, 0);
});

test("show leads in English queues one GitHub job and confirms to Chairperson", async () => {
  const sent = [];
  let dispatches = 0;
  const out = await handleUpdate(update("show leads"), ENV, {
    dispatch: async () => { dispatches++; return true; },
    send: (t) => { sent.push(t); return Promise.resolve(true); },
  });
  assert.equal(out.dispatched, true);
  assert.equal(dispatches, 1);
  assert.match(sent[0], /Queued/);
  assert.match(sent[0], /most recent/);
  for (const value of Object.values(ENV)) assert.ok(!sent[0].includes(value));
});

test("show leads in Hindi queues one job", async () => {
  const sent = [];
  const out = await handleUpdate(update("लीड दिखाओ"), ENV, {
    dispatch: async () => true,
    send: (t) => { sent.push(t); return Promise.resolve(true); },
  });
  assert.equal(out.dispatched, true);
  assert.match(sent[0], /Queued/);
});

test("Gemini understands varied Hindi/Hinglish wording", async () => {
  const calls = [];
  const fakeFetch = async (url, opts) => {
    calls.push({ url, body: JSON.parse(opts.body) });
    return llmReply("show_leads");
  };
  const decision = await resolveIntent("abhi ke sabhi lucknow prospects list kar do", ENV, fakeFetch);
  assert.deepEqual(decision, { intent: "show_leads", source: "gemini" });
  assert.equal(calls.length, 1);
  assert.match(calls[0].url, /generativelanguage\.googleapis\.com/);
  assert.match(calls[0].body.model, /gemini-flash-lite-latest/);
});

test("Groq backs up Gemini when Gemini fails", async () => {
  const urls = [];
  const fakeFetch = async (url) => {
    urls.push(url);
    if (url.includes("generativelanguage")) return { ok: false, status: 429 };
    return llmReply("show_leads");
  };
  const decision = await resolveIntent("mujhe leads dikhani hai", ENV, fakeFetch);
  assert.deepEqual(decision, { intent: "show_leads", source: "groq" });
  assert.equal(urls.length, 2);
  assert.match(urls[1], /api\.groq\.com/);
});

test("simple-command fallback works when no LLM keys are set", async () => {
  const noKeys = { ...ENV, GEMINI_API_KEY: "", GROQ_API_KEY: "" };
  assert.deepEqual(await resolveIntent("show leads", noKeys, async () => { throw new Error("no network"); }),
    { intent: "show_leads", source: "simple" });
  assert.deepEqual(await resolveIntent("किसी भी तरह के लीड बताओ", noKeys, async () => { throw new Error("no network"); }),
    { intent: "show_leads", source: "fallback" });
});

test("approval guard overrides LLM on outbound/change requests", async () => {
  const decision = await resolveIntent("sab prospects ko email bhej do", ENV, async () => llmReply("show_leads"));
  assert.deepEqual(decision, { intent: "approval_required", source: "guard" });
});

test("dispatch failure is reported honestly", async () => {
  const sent = [];
  const out = await handleUpdate(update("show leads"), ENV, {
    dispatch: async () => false,
    send: (t) => { sent.push(t); return Promise.resolve(true); },
  });
  assert.equal(out.dispatched, false);
  assert.match(sent[0], /Could not queue/);
  assert.match(sent[0], /Nothing was sent or changed/);
});

test("unknown intent is never a dead end", async () => {
  const sent = [];
  const out = await handleUpdate(update("send emails to all prospects"), ENV, {
    dispatch: async () => { throw new Error("must not dispatch"); },
    send: (t) => { sent.push(t); return Promise.resolve(true); },
  });
  assert.equal(out.dispatched, false);
  assert.match(sent[0], /What was NOT done/);
  assert.match(sent[0], /What I need from you/);
});

test("real dispatch helper targets boss.yml with BOSS_DISPATCH_TOKEN", async () => {
  const calls = [];
  const fakeFetch = async (url, opts) => {
    calls.push({ url, opts });
    return { ok: true };
  };
  const out = await handleUpdate(update("show leads"), ENV, { fetchImpl: fakeFetch, send: async () => true });
  assert.equal(out.dispatched, true);
  assert.equal(calls.length, 1);
  assert.equal(calls[0].url, "https://api.github.com/repos/anshriwaazo/Riwaazo/actions/workflows/boss.yml/dispatches");
  assert.equal(JSON.parse(calls[0].opts.body).inputs.job, "show_leads");
  assert.equal(calls[0].opts.headers.Authorization, `Bearer ${ENV.BOSS_DISPATCH_TOKEN}`);
  assert.ok(!JSON.stringify(calls[0].opts.body).includes(ENV.BOSS_CHAT_ID));
});

test("non-POST returns 405", async () => {
  const res = await worker.fetch(new Request("https://boss.example/webhook"), ENV, { send: async () => true });
  assert.equal(res.status, 405);
});
