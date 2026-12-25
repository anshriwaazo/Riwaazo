import test from "node:test";
import assert from "node:assert/strict";
import worker, { handleUpdate } from "./worker.js";

const ENV = {
  BOSS_WEBHOOK_SECRET: "test-secret-value",
  BOSS_CHAT_ID: "777",
  BOSS_BOT_TOKEN: "test-token-value",
  GITHUB_REPO: "anshriwaazo/Riwaazo",
  GITHUB_TOKEN: "test-gh-token",
};

const update = (text, chatId = "777", type = "private") => ({
  update_id: 1,
  message: { text, chat: { id: chatId, type } },
});

const noopFetch = async () => ({ ok: true });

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

test("real dispatch helper targets boss.yml with bearer token", async () => {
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
  assert.equal(calls[0].opts.headers.Authorization, `Bearer ${ENV.GITHUB_TOKEN}`);
  assert.ok(!JSON.stringify(calls[0].opts.body).includes(ENV.BOSS_CHAT_ID));
});

test("non-POST returns 405", async () => {
  const res = await worker.fetch(new Request("https://boss.example/webhook"), ENV, { send: noopFetch });
  assert.equal(res.status, 405);
});
