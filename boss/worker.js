/**
 * Riwaazo Boss — Cloudflare Worker (free plan) Telegram webhook.
 *
 * - Verifies X-Telegram-Bot-Api-Secret-Token against BOSS_WEBHOOK_SECRET.
 * - Replies ONLY to BOSS_CHAT_ID (Chairperson).
 * - Understands plain English / Hindi via Gemini with Groq backup, with a
 *   simple-command keyword fallback and a deterministic approval guard.
 * - Queues long jobs in GitHub Actions (boss.yml), which reports back.
 * - Never prints secrets and never sends anything to prospects.
 */

const SHOW_TERMS = [
  "lead", "leads", "prospect", "prospects", "show", "list",
  "dikha", "dikhao", "batao", "bata", "status",
  "लीड", "लेड", "दिखा", "दिखाओ", "बताओ", "बता", "सूची", "स्थिति",
];
const HELP_TERMS = ["help", "start", "madad", "मदद", "सहायता"];
// Actions that need explicit Chairperson approval must NEVER be queued silently.
const ACTION_TERMS = [
  "send", "email", "message", "dm", "whatsapp", "call", "publish", "post",
  "delete", "remove", "change", "update", "edit", "pay", "spend", "buy",
  "sign", "book", "approve", "quote",
  "भेज", "डिलीट", "हटा", "बदल", "भुगतान", "खर्च",
];
const SIMPLE_COMMANDS = [
  "show leads", "list leads", "leads", "show prospects", "list prospects",
  "लीड दिखाओ", "दिखाओ लीड", "लीड बताओ", "help", "start", "मदद",
];
const VALID_INTENTS = ["show_leads", "help", "approval_required", "unknown"];

const INTENT_SYSTEM =
  "You classify a Telegram message from the Chairperson of Riwaazo Celebrations (Lucknow). " +
  "Respond ONLY with JSON: {\"intent\": \"show_leads\" | \"help\" | \"approval_required\" | \"unknown\"}. " +
  "Rules: ANY request to send, email, message, publish, post, delete, change, pay, spend, sign, book or quote " +
  "is 'approval_required'. ANY request in English, Hindi or Hinglish to see, list or show current leads or prospects " +
  "is 'show_leads'. Greetings or asking what you can do is 'help'. Everything else is 'unknown'. " +
  "Never assume an action was performed.";

export function classifyIntent(text) {
  const low = String(text || "").trim().toLowerCase();
  if (!low) return "empty";
  if (HELP_TERMS.includes(low) || low.startsWith("/")) return "help";
  if (ACTION_TERMS.some((term) => low.includes(term))) return "approval_required";
  if (SHOW_TERMS.some((term) => low.includes(term))) return "show_leads";
  return "unknown";
}

async function callLLMIntent(endpoint, model, apiKey, text, fetchImpl) {
  const resp = await fetchImpl(endpoint, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${apiKey}`,
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      model: model,
      messages: [
        { role: "system", content: INTENT_SYSTEM },
        { role: "user", content: String(text).slice(0, 500) },
      ],
      response_format: { type: "json_object" },
      temperature: 0,
    }),
  });
  if (!resp.ok) throw new Error(`LLM HTTP ${resp.status}`);
  const data = await resp.json();
  const raw = data.choices && data.choices[0] && data.choices[0].message
    ? data.choices[0].message.content : "";
  const parsed = JSON.parse(String(raw));
  return VALID_INTENTS.includes(parsed.intent) ? parsed.intent : null;
}

/** Gemini first, Groq backup, simple-command fallback. Approval guard always wins. */
export async function resolveIntent(text, env, fetchImpl = fetch) {
  const simple = classifyIntent(text);
  if (simple === "approval_required" || simple === "help" || simple === "empty") {
    return { intent: simple, source: "guard" };
  }
  const low = String(text || "").trim().toLowerCase();
  if (SIMPLE_COMMANDS.includes(low)) {
    return { intent: simple, source: "simple" };
  }

  const geminiKey = String(env.GEMINI_API_KEY || "").trim();
  if (geminiKey) {
    try {
      const intent = await callLLMIntent(
        "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
        "gemini-flash-lite-latest",
        geminiKey,
        text,
        fetchImpl
      );
      if (intent) return { intent, source: "gemini" };
    } catch {
      // fall through to Groq
    }
  }

  const groqKey = String(env.GROQ_API_KEY || "").trim();
  if (groqKey) {
    try {
      const intent = await callLLMIntent(
        "https://api.groq.com/openai/v1/chat/completions",
        "llama-3.1-8b-instant",
        groqKey,
        text,
        fetchImpl
      );
      if (intent) return { intent, source: "groq" };
    } catch {
      // fall through to keyword fallback
    }
  }

  return { intent: simple === "show_leads" ? "show_leads" : "unknown", source: "fallback" };
}

async function dispatchShowLeads(env, fetchImpl = fetch) {
  const repo = String(env.BOSS_REPO || "").trim();
  const token = String(env.BOSS_DISPATCH_TOKEN || "").trim();
  if (!repo || !token) return false;
  try {
    const resp = await fetchImpl(
      `https://api.github.com/repos/${repo}/actions/workflows/boss.yml/dispatches`,
      {
        method: "POST",
        headers: {
          Authorization: `Bearer ${token}`,
          Accept: "application/vnd.github+json",
          "Content-Type": "application/json",
          "User-Agent": "riwaazo-boss",
        },
        body: JSON.stringify({ ref: "main", inputs: { job: "show_leads" } }),
      }
    );
    return resp.ok;
  } catch {
    return false;
  }
}

async function sendTelegram(env, text, fetchImpl = fetch) {
  const token = String(env.BOSS_BOT_TOKEN || "").trim();
  const chatId = String(env.BOSS_CHAT_ID || "").trim();
  if (!token || !chatId) return false;
  try {
    const resp = await fetchImpl(`https://api.telegram.org/bot${token}/sendMessage`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        chat_id: chatId,
        text: String(text).slice(0, 4000),
        disable_web_page_preview: true,
      }),
    });
    return resp.ok;
  } catch {
    return false;
  }
}

export async function handleUpdate(update, env, deps = {}) {
  const fetchImpl = deps.fetchImpl || fetch;
  const dispatch = deps.dispatch || (() => dispatchShowLeads(env, fetchImpl));
  const send = deps.send || ((text) => sendTelegram(env, text, fetchImpl));
  const intentFn = deps.resolveIntent || ((text) => resolveIntent(text, env, fetchImpl));

  const msg = update && update.message;
  if (!msg || !msg.chat) return { ignored: true, dispatched: false, reply: "" };
  if (msg.chat.type && msg.chat.type !== "private") return { ignored: true, dispatched: false, reply: "" };
  if (String(msg.chat.id) !== String(env.BOSS_CHAT_ID || "")) {
    return { ignored: true, dispatched: false, reply: "" };
  }

  const text = String(msg.text || "").trim();
  if (!text) return { ignored: true, dispatched: false, reply: "" };

  const decision = await intentFn(text);
  const intent = decision && decision.intent ? decision.intent : "unknown";
  if (intent === "empty") return { ignored: true, dispatched: false, reply: "" };

  let reply;
  let dispatched = false;
  if (intent === "help") {
    reply =
      "👋 Namaste, Chairperson. I am Riwaazo Boss (Stage 1).\n" +
      "Ask in English or Hindi: 'show leads' / 'लीड दिखाओ'.\n" +
      "I read the most recent Lucknow leads (any status) from Google Sheets and report back with sources.\n" +
      "I never message prospects or change records without your approval.";
  } else if (intent === "show_leads") {
    dispatched = await dispatch();
    reply = dispatched
      ? "✅ Queued: reading your most recent Lucknow leads and preparing a summary. I will report back here shortly."
      : "⚠️ Could not queue the job (GitHub Actions dispatch failed or rate-limited). Nothing was sent or changed.";
  } else {
    if (intent === "approval_required") {
      reply =
        "⛔ That involves sending, publishing, spending, signing or changing records, which needs your explicit approval and is not enabled in Stage 1.\n" +
        "What was NOT done: nothing was sent, changed, published or paid for.\n" +
        "What I need from you: confirm the exact action and recipient details, then approve it. " +
        "I can still show you the most recent Lucknow leads with 'show leads'.";
    } else {
      reply =
        "I received your message, but Stage 1 can only show leads (try 'show leads' or 'लीड दिखाओ').\n" +
        "What was NOT done: drafting, searching, status updates, quotes or sending anything to anyone.\n" +
        "What I need from you: approve the next stage you want built, or ask to see leads now.";
    }
  }

  await send(reply);
  return { ignored: false, dispatched, reply, intent };
}

export default {
  async fetch(request, env) {
    if (request.method !== "POST") {
      return new Response("Method Not Allowed", { status: 405 });
    }
    const provided = request.headers.get("X-Telegram-Bot-Api-Secret-Token") || "";
    const expected = String(env.BOSS_WEBHOOK_SECRET || "");
    if (!expected || provided !== expected) {
      return new Response("Unauthorized", { status: 401 });
    }
    let update;
    try {
      update = await request.json();
    } catch {
      return new Response("Bad Request", { status: 400 });
    }
    const outcome = await handleUpdate(update, env);
    return new Response(outcome.ignored ? "Ignored" : "OK", { status: 200 });
  },
};
