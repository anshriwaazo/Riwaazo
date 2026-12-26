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

test("leads bot show leads dispatches and includes contact status in report flow", async () => {
  const sent = [];
  let dispatched = null;
  const out = await handleUpdate(update("show leads"), { ...ENV, LEADS_BOT_TOKEN: "leads-token", LEADS_WEBHOOK_SECRET: "leads-secret" }, {
    bot: "leads",
    dispatch: async (p) => { dispatched = p; return true; },
    send: (t) => { sent.push(t); return Promise.resolve(true); },
  });
  assert.equal(out.bot, "leads");
  assert.equal(out.dispatched, true);
  assert.equal(dispatched.job, "show_leads");
  assert.match(sent[0], /Queued/);
});

test("leads bot re-research asks for explicit YES confirmation before dispatch", async () => {
  const sent = [];
  let dispatches = 0;
  const out = await handleUpdate(update("re-research Kogta Financial"), { ...ENV, LEADS_BOT_TOKEN: "leads-token" }, {
    bot: "leads",
    dispatch: async () => { dispatches++; return true; },
    send: (t) => { sent.push(t); return Promise.resolve(true); },
  });
  assert.equal(out.dispatched, false);
  assert.equal(dispatches, 0);
  assert.match(sent[0], /YES RESEARCH Kogta Financial/);
  assert.match(sent[0], /nothing was changed/i);
});

test("leads bot YES RESEARCH dispatches in-place research job", async () => {
  const sent = [];
  let dispatched = null;
  const out = await handleUpdate(update("YES RESEARCH Kogta Financial"), { ...ENV, LEADS_BOT_TOKEN: "leads-token" }, {
    bot: "leads",
    dispatch: async (p) => { dispatched = p; return true; },
    send: (t) => { sent.push(t); return Promise.resolve(true); },
  });
  assert.equal(out.dispatched, true);
  assert.deepEqual(dispatched, { job: "research_company", company: "Kogta Financial", bot: "leads" });
  assert.match(sent[0], /existing Sheet row in place/);
});

test("leads bot drafts outreach without sending to prospects", async () => {
  const sent = [];
  let dispatches = 0;
  const out = await handleUpdate(update("draft outreach for Kogta Financial about Lucknow office event"), { ...ENV, LEADS_BOT_TOKEN: "leads-token" }, {
    bot: "leads",
    dispatch: async () => { dispatches++; return true; },
    send: (t) => { sent.push(t); return Promise.resolve(true); },
    generateDraft: async () => ({ draft: "Hi [Name], congrats on Kogta's Lucknow growth. Riwaazo can handle your team event with single-contract GST execution in Lucknow. Shall we connect?", source: "test" }),
  });
  assert.equal(out.dispatched, false);
  assert.equal(dispatches, 0);
  assert.match(sent[0], /Draft \(not sent to anyone\)/);
  assert.match(sent[0], /single-contract GST execution/);
});

test("boss bot accepts business task and reports plan honestly", async () => {
  const sent = [];
  let dispatches = 0;
  const out = await handleUpdate(update("plan next week's Lucknow corporate marketing"), ENV, {
    bot: "boss",
    dispatch: async () => { dispatches++; return true; },
    send: (t) => { sent.push(t); return Promise.resolve(true); },
    planTask: async () => ({
      summary: "Plan a Lucknow-only corporate marketing week.",
      steps: ["Review recent leads", "Draft outreach batch"],
      can_do_now: ["show leads", "draft outreach"],
      needs_approval: ["sending messages", "publishing posts"],
      missing: ["target count"],
    }),
  });
  assert.equal(out.dispatched, false);
  assert.equal(dispatches, 0);
  assert.match(sent[0], /task received/);
  assert.match(sent[0], /Needs your approval/);
  assert.match(sent[0], /What was NOT done/);
});

test("social bot is safe placeholder", async () => {
  const sent = [];
  const out = await handleUpdate(update("post on instagram"), { ...ENV, SOCIAL_BOT_TOKEN: "social-token" }, {
    bot: "social",
    send: (t) => { sent.push(t); return Promise.resolve(true); },
  });
  assert.equal(out.dispatched, false);
  assert.match(sent[0], /Stage 3 not enabled/);
});

test("leads bot ignores non-chairperson chat", async () => {
  const sent = [];
  const out = await handleUpdate(update("show leads", "999"), { ...ENV, LEADS_BOT_TOKEN: "leads-token" }, {
    bot: "leads",
    send: (t) => { sent.push(t); return Promise.resolve(true); },
  });
  assert.equal(out.ignored, true);
  assert.equal(sent.length, 0);
});
