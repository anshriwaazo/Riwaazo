/**
 * Riwaazo Boss / Leads / Social — Cloudflare Worker (free plan) Telegram webhooks.
 *
 * Routes (same worker):
 *   /boss   -> BOSS (SCOUT_BOT_TOKEN)
 *   /leads  -> LEADS (TELEGRAM_BOT_TOKEN)
 *   /social -> SOCIAL (RESEARCHER_BOT_TOKEN) [Stage 3 placeholder]
 * Backward compat: / or unknown path uses BOSS config.
 *
 * Safety: verifies per-bot webhook secret, replies ONLY to Chairperson chat,
 * never messages prospects, never changes records/publishes/spends without explicit
 * approval confirmation, never prints secrets.
 */

const SHOW_TERMS = [
  "lead", "leads", "prospect", "prospects", "show", "list",
  "dikha", "dikhao", "batao", "bata", "status",
  "लीड", "लीड्स", "दिखा", "दिखाओ", "बताओ",
  "show leads",
  "show leads",
  "\u001f���?�\u001f�", "\u001f���؅\u001f�", "\u001f݅\u001f��\u001f-�\u001f_", "\u001f݅\u001f��\u001f-�\u001f_�\u001f\"", "\u001f��\u001f\u000f�\u001f_�\u001f\"", "\u001f��\u001f\u000f�\u001f_", "\u001f,��,�\u001fs��?", "\u001f,��?�\u001f��\u001f��\u001f\u000f�\u001f�",
];
const HELP_TERMS = ["help", "start", "madad", "मदद"];
const ACTION_TERMS = [
  "send", "email", "message bhej", "dm bhej", "whatsapp", "call", "publish", "post",
  "delete", "remove", "change", "update", "edit", "pay", "spend", "buy",
  "sign", "book", "approve", "quote",
  "भेजो", "भेज दो", "हटा", "बदल", "खरीद", "पेमेंट",
];
const DRAFT_TERMS = ["draft", "refine", "rewrite", "opener", "outreach", "likho", "likh do", "message likho", "dm likho", "email likho", "improve", "polish"];
const RESEARCH_TERMS = ["re-research", "reresearch", "research again", "research", "dobara research", "phir se research", "update lead", "refresh lead"];
const SIMPLE_COMMANDS = new Set([
  "show leads", "list leads", "leads", "show prospects", "list prospects",
  "लीड दिखाओ", "लीड्स दिखाओ", "help", "start", "मदद",
]);
const VALID_INTENTS = ["show_leads", "help", "approval_required", "draft_outreach", "research_request", "research_confirm", "task", "unknown"];

const INTENT_SYSTEM =
  "You classify a Telegram message from the Chairperson of Riwaazo Celebrations (Lucknow). " +
  "Respond ONLY with JSON: {\"intent\": \"show_leads\"|\"help\"|\"approval_required\"|\"draft_outreach\"|\"research_request\"|\"research_confirm\"|\"task\"|\"unknown\", \"company\":\"\"}. " +
  "Rules: " +
  "show_leads = ask to see/list/show recent leads or prospects. " +
  "draft_outreach = ask to draft/refine/write/improve an outreach message/opener/DM/email text (not to send it). " +
  "research_request = ask to re-research/refresh/update a specific company lead (changing records) but no explicit YES confirmation. " +
  "research_confirm = message explicitly confirms re-research with YES and includes company name (e.g. 'YES RESEARCH Kogta Financial'). " +
  "approval_required = asks to send/publish/post/delete/pay/spend/sign/book/approve/quote or to change records without explicit YES RESEARCH confirmation. " +
  "help = greeting or what can you do. " +
  "task = any other business/operations/marketing/sales/planning task request for Riwaazo. " +
  "unknown = unclear. " +
  "Extract company name only when clearly named. Never assume an action was performed.";

function norm(text) {
  return String(text || "").trim().toLowerCase().replace(/\s+/g, " ");
}

export function classifyIntent(text) {
  const low = norm(text);
  if (!low) return "empty";
  if (HELP_TERMS.includes(low) || low.startsWith("/")) return "help";
  if (/^yes\s+research\s+.+/i.test(String(text || "").trim())) return "research_confirm";
  const asksDraft = DRAFT_TERMS.some((t) => low.includes(t));
  const asksResearch = RESEARCH_TERMS.some((t) => low.includes(t));
  const asksAction = ACTION_TERMS.some((t) => low.includes(t));
  if (asksResearch && !low.startsWith("yes research")) return "research_request";
  if (asksAction && !asksDraft) return "approval_required";
  if (SHOW_TERMS.some((t) => low.includes(t)) && !asksDraft) return "show_leads";
  if (asksDraft) return "draft_outreach";
  return "unknown";
}

async function callLLMJSON(endpoint, model, apiKey, system, user, fetchImpl) {
  const resp = await fetchImpl(endpoint, {
    method: "POST",
    headers: { Authorization: `Bearer ${apiKey}`, "Content-Type": "application/json" },
    body: JSON.stringify({
      model,
      messages: [{ role: "system", content: system }, { role: "user", content: String(user).slice(0, 2000) }],
      response_format: { type: "json_object" },
      temperature: 0,
    }),
  });
  if (!resp.ok) throw new Error(`LLM HTTP ${resp.status}`);
  const data = await resp.json();
  const raw = data.choices && data.choices[0] && data.choices[0].message ? data.choices[0].message.content : "";
  return JSON.parse(String(raw || "{}"));
}

async function llmClassify(text, env, fetchImpl) {
  const geminiKey = String(env.GEMINI_API_KEY || "").trim();
  if (geminiKey) {
    try {
      const p = await callLLMJSON("https://generativelanguage.googleapis.com/v1beta/openai/chat/completions", "gemini-flash-lite-latest", geminiKey, INTENT_SYSTEM, text, fetchImpl);
      if (VALID_INTENTS.includes(p.intent)) return { intent: p.intent, company: String(p.company || "").trim(), source: "gemini" };
    } catch {}
  }
  const groqKey = String(env.GROQ_API_KEY || "").trim();
  if (groqKey) {
    try {
      const p = await callLLMJSON("https://api.groq.com/openai/v1/chat/completions", "llama-3.1-8b-instant", groqKey, INTENT_SYSTEM, text, fetchImpl);
      if (VALID_INTENTS.includes(p.intent)) return { intent: p.intent, company: String(p.company || "").trim(), source: "groq" };
    } catch {}
  }
  return null;
}

export async function resolveIntent(text, env, fetchImpl = fetch) {
  const simple = classifyIntent(text);
  if (simple === "approval_required" || simple === "help" || simple === "empty" || simple === "research_confirm") {
    return { intent: simple, source: "guard" };
  }
  if (SIMPLE_COMMANDS.has(norm(text))) return { intent: simple === "show_leads" ? "show_leads" : simple, source: "simple" };
  const llm = await llmClassify(text, env, fetchImpl);
  if (llm) {
    // Guard cannot be overridden for actiony requests.
    if (simple === "research_request") return { intent: "research_request", source: llm.source };
    if (simple === "approval_required") return { intent: "approval_required", source: "guard" };
    return { intent: llm.intent, source: llm.source };
  }
  if (simple === "show_leads") return { intent: "show_leads", source: "fallback" };
  if (simple === "draft_outreach") return { intent: "draft_outreach", source: "fallback" };
  if (simple === "research_request") return { intent: "research_request", source: "fallback" };
  return { intent: "unknown", source: "fallback" };
}

export function extractCompany(text) {
  const raw = String(text || "").trim();
  const m = raw.match(/^yes\s+research\s+(.+)$/i);
  if (m) return m[1].trim().slice(0, 120);
  const m2 = raw.match(/(?:re-?research|research again|dobara research|phir se research|update lead|refresh lead)\s+(?:for|on|company)?\s*[:\-]?\s*(.+)$/i);
  if (m2) return m2[1].trim().slice(0, 120);
  return "";
}

function botConfig(bot, env) {
  const chatId = String(env.BOSS_CHAT_ID || env.TELEGRAM_CHAT_ID || "").trim();
  if (bot === "leads") {
    return {
      bot,
      label: "Riwaazo Leads",
      token: String(env.LEADS_BOT_TOKEN || env.TELEGRAM_BOT_TOKEN || "").trim(),
      secret: String(env.LEADS_WEBHOOK_SECRET || "").trim(),
      chatId,
    };
  }
  if (bot === "social") {
    return {
      bot,
      label: "Riwaazo Social",
      token: String(env.SOCIAL_BOT_TOKEN || env.RESEARCHER_BOT_TOKEN || "").trim(),
      secret: String(env.SOCIAL_WEBHOOK_SECRET || "").trim(),
      chatId,
    };
  }
  return {
    bot: "boss",
    label: "Riwaazo Boss",
    token: String(env.BOSS_BOT_TOKEN || env.SCOUT_BOT_TOKEN || "").trim(),
    secret: String(env.BOSS_WEBHOOK_SECRET || "").trim(),
    chatId,
  };
}

export function routeBot(pathname, env, providedSecret) {
  const p = String(pathname || "/").toLowerCase();
  if (p.startsWith("/leads")) return "leads";
  if (p.startsWith("/social")) return "social";
  if (p.startsWith("/boss")) return "boss";
  // Backward compat: try secret match.
  const candidates = ["boss", "leads", "social"];
  for (const b of candidates) {
    const cfg = botConfig(b, env);
    if (providedSecret && cfg.secret && providedSecret === cfg.secret) return b;
  }
  return "boss";
}

async function dispatchBossJob(env, payload, fetchImpl = fetch) {
  const repo = String(env.BOSS_REPO || "").trim();
  const token = String(env.BOSS_DISPATCH_TOKEN || "").trim();
  if (!repo || !token) return { ok: false, reason: "missing_repo_or_dispatch_token" };
  try {
    const resp = await fetchImpl(`https://api.github.com/repos/${repo}/actions/workflows/boss.yml/dispatches`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}`, Accept: "application/vnd.github+json", "Content-Type": "application/json", "User-Agent": "riwaazo-boss" },
      body: JSON.stringify({ ref: String(env.BOSS_REF || "main"), inputs: payload }),
    });
    return { ok: resp.ok, reason: resp.ok ? "queued" : `http_${resp.status}` };
  } catch (e) {
    return { ok: false, reason: "network_error" };
  }
}

async function sendTelegram(cfg, text, fetchImpl = fetch) {
  if (!cfg.token || !cfg.chatId) return false;
  try {
    const resp = await fetchImpl(`https://api.telegram.org/bot${cfg.token}/sendMessage`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ chat_id: cfg.chatId, text: String(text).slice(0, 4000), disable_web_page_preview: true }),
    });
    return resp.ok;
  } catch {
    return false;
  }
}

async function generateDraft(text, env, fetchImpl) {
  const system = "You are Riwaazo Leads assistant for Riwaazo Celebrations Pvt Ltd in Lucknow. Draft a short, plain-English outreach message (or refine the user's draft) for a Lucknow corporate prospect. Rules: never invent facts, contacts, prices, testimonials, or client names. If details are missing, keep placeholders like [company], [signal], [name]. Mention Riwaazo's single-contract GST execution in Lucknow when appropriate. Return ONLY JSON: {\"draft\":\"...\"}.";
  const geminiKey = String(env.GEMINI_API_KEY || "").trim();
  if (geminiKey) {
    try {
      const p = await callLLMJSON("https://generativelanguage.googleapis.com/v1beta/openai/chat/completions", "gemini-flash-lite-latest", geminiKey, system, text, fetchImpl);
      if (p.draft) return { draft: String(p.draft).trim(), source: "gemini" };
    } catch {}
  }
  const groqKey = String(env.GROQ_API_KEY || "").trim();
  if (groqKey) {
    try {
      const p = await callLLMJSON("https://api.groq.com/openai/v1/chat/completions", "llama-3.1-8b-instant", groqKey, system, text, fetchImpl);
      if (p.draft) return { draft: String(p.draft).trim(), source: "groq" };
    } catch {}
  }
  return { draft: "", source: "unavailable" };
}

async function planTask(text, env, fetchImpl) {
  const system = "You are Riwaazo Boss, AI CEO assistant for Riwaazo Celebrations Pvt Ltd in Lucknow. The Chairperson gave a business/operations task. Return ONLY JSON: {\"summary\":\"...\",\"steps\":[\"...\"],\"can_do_now\":[\"...\"],\"needs_approval\":[\"...\"],\"missing\":[\"...\"]}. Rules: be honest and plain. Never claim an action was completed. Never invent contacts/clients/prices. Anything that sends/publishes/spends/signs/changes records needs approval. Lucknow only. If info is missing, list it.";
  const geminiKey = String(env.GEMINI_API_KEY || "").trim();
  if (geminiKey) {
    try { const p = await callLLMJSON("https://generativelanguage.googleapis.com/v1beta/openai/chat/completions", "gemini-flash-lite-latest", geminiKey, system, text, fetchImpl); if (p.summary) return { ...p, source: "gemini" }; } catch {}
  }
  const groqKey = String(env.GROQ_API_KEY || "").trim();
  if (groqKey) {
    try { const p = await callLLMJSON("https://api.groq.com/openai/v1/chat/completions", "llama-3.1-8b-instant", groqKey, system, text, fetchImpl); if (p.summary) return { ...p, source: "groq" }; } catch {}
  }
  return null;
}

function formatPlan(plan, text) {
  if (!plan) {
    return "I received your task, but I can't generate a full plan right now (AI unavailable).\n" +
      `Task: ${String(text).slice(0, 300)}\n` +
      "What I can do now: break this into steps manually if you reply with more detail.\n" +
      "What needs your approval before acting: sending/publishing/spending/signing/changing records.\n" +
      "What was NOT done: no messages sent, no records changed, no spend.";
  }
  const lines = ["🧭 Riwaazo Boss — task received (no actions taken)"];
  lines.push(`Summary: ${plan.summary || String(text).slice(0, 200)}`);
  if (Array.isArray(plan.steps) && plan.steps.length) { lines.push("Plan:"); plan.steps.slice(0, 6).forEach((s, i) => lines.push(`${i + 1}. ${s}`)); }
  if (Array.isArray(plan.can_do_now) && plan.can_do_now.length) { lines.push("Can do now (safe): " + plan.can_do_now.slice(0, 4).join("; ")); }
  if (Array.isArray(plan.needs_approval) && plan.needs_approval.length) { lines.push("Needs your approval: " + plan.needs_approval.slice(0, 4).join("; ")); }
  if (Array.isArray(plan.missing) && plan.missing.length) { lines.push("Missing/info needed: " + plan.missing.slice(0, 4).join("; ")); }
  lines.push("What was NOT done: no messages sent, no records changed, no spend, no publishing.");
  return lines.join("\n");
}

function helpText(bot) {
  if (bot === "leads") {
    return "👋 Namaste, Chairperson. I am Riwaazo Leads (Stage 2).\n" +
      "You can ask: 'show leads' / 'लीड दिखाओ' (latest leads with source + contact status).\n" +
      "To re-research a company (updates existing Sheet row, no duplicate): reply exactly 'YES RESEARCH <company name>' after I confirm.\n" +
      "To draft/refine outreach: 'draft outreach for <company> ...' (I draft only; I never send).\n" +
      "I never message prospects or change records without your explicit approval.";
  }
  if (bot === "social") {
    return "👋 Riwaazo Social (Stage 3 not enabled yet). I can only acknowledge messages right now. No posts will be published.";
  }
  return "👋 Namaste, Chairperson. I am Riwaazo Boss (Stage 2).\n" +
    "I can take any Riwaazo business/ops task, break it down, and report plainly.\n" +
    "Try: 'show leads', or tell me a task (marketing, quotes, operations, sponsorships).\n" +
    "I never send/publish/spend/change records without your explicit approval.";
}

export async function handleUpdate(update, env, deps = {}) {
  const bot = deps.bot || "boss";
  const cfg = botConfig(bot, env);
  const fetchImpl = deps.fetchImpl || fetch;
  const dispatchRaw = deps.dispatch || ((payload) => dispatchBossJob(env, payload, fetchImpl));
  const dispatch = async (payload) => {
    const r = await dispatchRaw(payload);
    if (typeof r === "boolean") return { ok: r, reason: r ? "queued" : "failed" };
    return r && typeof r === "object" ? r : { ok: false, reason: "failed" };
  };
  const send = deps.send || ((text) => sendTelegram(cfg, text, fetchImpl));
  const intentFn = deps.resolveIntent || ((text) => resolveIntent(text, env, fetchImpl));
  const draftFn = deps.generateDraft || ((text) => generateDraft(text, env, fetchImpl));
  const planFn = deps.planTask || ((text) => planTask(text, env, fetchImpl));

  const msg = update && update.message;
  if (!msg || !msg.chat) return { ignored: true, bot, dispatched: false, reply: "" };
  if (msg.chat.type && msg.chat.type !== "private") return { ignored: true, bot, dispatched: false, reply: "" };
  if (String(msg.chat.id) !== String(cfg.chatId || "")) return { ignored: true, bot, dispatched: false, reply: "" };

  const text = String(msg.text || "").trim();
  if (!text) return { ignored: true, bot, dispatched: false, reply: "" };

  if (bot === "social") {
    const reply = helpText("social");
    await send(reply);
    return { ignored: false, bot, dispatched: false, reply, intent: "social_placeholder" };
  }

  const decision = await intentFn(text);
  const intent = decision && decision.intent ? decision.intent : "unknown";
  const company = String((decision && decision.company) || extractCompany(text) || "").trim();
  if (intent === "empty") return { ignored: true, bot, dispatched: false, reply: "" };

  let reply = "";
  let dispatched = false;

  if (intent === "help") {
    reply = helpText(bot);
  } else if (intent === "show_leads") {
    const res = await dispatch({ job: "show_leads", bot });
    dispatched = !!res.ok;
    reply = dispatched
      ? "✅ Queued: reading your most recent Lucknow leads (any status) from Google Sheets. I will report back here shortly."
      : "⚠️ Could not queue the leads job (GitHub Actions dispatch failed or missing config). Nothing was sent or changed.";
  } else if (intent === "draft_outreach" && bot === "leads") {
    const d = await draftFn(text);
    reply = d.draft
      ? `✍️ Draft (not sent to anyone):\n\n${d.draft}\n\nSay "refine: ..." to improve it. I will not send it without your explicit approval.`
      : "I can draft outreach, but AI drafting is unavailable right now. Reply with the company name, signal, and contact person and I’ll format a draft template. Nothing was sent.";
  } else if (intent === "research_request" && bot === "leads") {
    const name = company || "[company name]";
    reply = `⚠️ Re-research can update the existing Sheet row for "${name}" (no duplicate row). I will NOT do it without your explicit approval.\n` +
      `What was NOT done: nothing was changed (no research run, no Sheet update).\n` +
      `To approve, reply exactly:\nYES RESEARCH ${name === "[company name]" ? "<company name>" : name}`;
  } else if (intent === "research_confirm" && bot === "leads") {
    const name = company;
    if (!name) {
      reply = "I need the company name. Reply exactly: YES RESEARCH <company name>";
    } else {
      const res = await dispatch({ job: "research_company", company: name, bot });
      dispatched = !!res.ok;
      reply = dispatched
        ? `✅ Approved and queued: re-researching "${name}". I will update the existing Sheet row in place (no duplicate) and report back.`
        : `⚠️ Could not queue re-research for "${name}" (dispatch failed or missing config). Nothing was changed.`;
    }
  } else if (intent === "approval_required") {
    reply = "🔒 That involves sending, publishing, spending, signing, or changing records. I need your explicit approval before acting.\n" +
      "What was NOT done: nothing was sent, changed, published, or paid for.\n" +
      "What I need from you: reply with the exact action, target, and explicit 'YES' approval if you want me to proceed where supported. I can still show leads.";
  } else if (bot === "boss") {
    // Stage 2 Boss: accept any business/ops task, break down, report plainly.
    if (SIMPLE_COMMANDS.has(norm(text))) {
      const res = await dispatch({ job: "show_leads", bot });
      dispatched = !!res.ok;
      reply = dispatched ? "✅ Queued: reading your most recent Lucknow leads. I will report back here shortly." : "⚠️ Could not queue the leads job. Nothing was sent or changed.";
    } else {
      const plan = await planFn(text);
      reply = formatPlan(plan, text);
    }
  } else {
    // Leads bot unknown
    reply = "I can help with: 'show leads', 'draft outreach for ...', or re-research with your explicit confirmation (YES RESEARCH <company>).\n" +
      "What was NOT done: no messages sent, no records changed.";
  }

  await send(reply);
  return { ignored: false, bot, dispatched, reply, intent, company };
}

export default {
  async fetch(request, env) {
    if (request.method !== "POST") return new Response("Method Not Allowed", { status: 405 });
    const url = new URL(request.url);
    const provided = request.headers.get("X-Telegram-Bot-Api-Secret-Token") || "";
    const bot = routeBot(url.pathname, env, provided);
    const cfg = botConfig(bot, env);
    const expected = String(cfg.secret || "");
    if (!expected || provided !== expected) return new Response("Unauthorized", { status: 401 });
    let update;
    try { update = await request.json(); } catch { return new Response("Bad Request", { status: 400 }); }
    const outcome = await handleUpdate(update, env, { bot });
    return new Response(outcome.ignored ? "Ignored" : "OK", { status: 200 });
  },
};
