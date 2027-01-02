/**
 * Troll Calicut University (TCU) — Instant (~1–2s) Telegram Webhook Worker
 * Platform: Cloudflare Workers (Free Tier: 100,000 req/day, no card required)
 *
 * Features:
 * - Natural, complete Malayalam replies (thinking-part safe + generous token budgets, no 3-word truncation!)
 * - Politely asks clarifying questions on unclear/gibberish/incomplete messages (e.g. "2020 update")
 * - Automatically attaches matching (or latest) TCU YouTube video link via public RSS feed
 * - `/notes` Sem 1–6 inline keyboard browsing live `state/materials.json`
 * - `/quiz [1-5] <topic>` & `/mcq [1-5] <topic>` native Telegram Quiz Polls
 * - `/answer <doubt>` & `/plan <course / days>`
 * - Owner tools (`/posthelp`, `/materials`, optional `/post` via `GITHUB_PAT`)
 * - Bulletproof fallback when Gemini is temporarily rate-limited (never silent!)
 */

const LINKTREE_URL = "https://linktr.ee/troll_calicut_university";
const RESULTS_URL = "https://results.uoc.ac.in";
const PB_NOTIF_URL = "https://pareekshabhavan.uoc.ac.in";
const YT_CHANNEL_ID = "UCYChuvMXnfud0eDWH3Fdi7w";
const YT_CHANNEL_URL = "https://www.youtube.com/@trollcalicutuniversity";
const YT_RSS_URL = `https://www.youtube.com/feeds/videos.xml?channel_id=${YT_CHANNEL_ID}`;
const MATERIALS_RAW_URL =
  "https://raw.githubusercontent.com/Xomfh/tcu-telegram-autopilot/main/state/materials.json";
const GH_REPO = "Xomfh/tcu-telegram-autopilot";

// Tiny in-isolate caches
let materialsCache = { ts: 0, items: [] };
let geminiModelCache = { ts: 0, models: [] };
let ytCache = { ts: 0, items: [] };

const QUESTION_RE =
  /(\?|eppol|eppo|eppozhanu|eann|ethu|enth|engane|evide|undo|unda|venam|kittumo|vanno|varumo|ariyamo|result|timetable|time\s*table|hall\s*ticket|revaluation|reval|scrutin|photocopy|recheck|suppl|improvement|registration|\bfee[s]?\b|last\s*date|exam|admission|allotment|syllabus|notes?|pdf|capsule|pyq|update[s]?|news|info|details?|date|link|group|whatsapp|help|pls|please|b\.?\s*com|bba|bca|b\.?\s*sc|\bba\b|mba|mca|m\.?\s*com|m\.?\s*sc|\bma\b|llb|b\.?\s*ed|fyugp|cdoe|sde|\bsem(?:ester)?\b|\bs[1-6]\b|\b(?:1st|2nd|3rd|4th|5th|6th)\b|\b20\d{2}\b|സിലബസ്|റിസൾട്ട്|പരീക്ഷ|നോട്ട്|നോട്സ്|ക്യാപ്സൂൾ|എപ്പോൾ|എങ്ങനെ|ഉണ്ടോ|കിട്ടുമോ|വന്നോ|വരുമോ|അറിയാമോ|അപ്ഡേറ്റ്|വിവരം|തീയതി|ഫീസ്|സപ്ലി|ഇംപ്രൂവ്|റിവാലുവേഷൻ|ഹാൾടിക്കറ്റ്|ടൈംടേബിൾ|ലിങ്ക്|ഗ്രൂപ്പ്|ബികോം|ബിബിഎ|ബിസിഎ|ബിഎസ്സി|എംബിഎ|എംകോം|എംഎസ്സി|സെം|സെമസ്റ്റർ|ഡിസ്റ്റൻസ്|റെഗുലർ)/i;

const MATERIALS_RE =
  /(capsule|ക്യാപ്സൂൾ|notes?|നോട്ട്|നോട്സ്|pyq|\bqp\b|question\s*paper|ചോദ്യപേപ്പർ|syllabus|സിലബസ്|pdf|പിഡിഎഫ്|study\s*material|മെറ്റീരിയൽ|module|മോഡ്യൂൾ|handwritten|guide)/i;

const YT_STOP_WORDS = new Set([
  "the", "and", "for", "with", "calicut", "university", "uoc", "tcu", "troll",
  "daily", "news", "updates", "update", "fyugp", "link", "links", "notes", "note",
  "pdf", "group", "whatsapp", "telegram", "join", "pls", "please", "send", "bro",
  "പ്രധാന", "വാർത്തകൾ", "അപ്ഡേറ്റ്സ്", "ലിങ്ക്", "ഗ്രൂപ്പ്", "നോട്ട്", "നോട്സ്", "പിഡിഎഫ്",
]);

function timingSafeEqual(a, b) {
  const sa = String(a || "");
  const sb = String(b || "");
  if (sa.length !== sb.length) return false;
  let diff = 0;
  for (let i = 0; i < sa.length; i++) {
    diff |= sa.charCodeAt(i) ^ sb.charCodeAt(i);
  }
  return diff === 0;
}

function escapeHtml(text) {
  return String(text || "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;");
}

function decodeXmlEntities(s) {
  return String(s || "")
    .replaceAll("&amp;", "&")
    .replaceAll("&lt;", "<")
    .replaceAll("&gt;", ">")
    .replaceAll("&quot;", '"')
    .replaceAll("&#39;", "'");
}

function tokenize(text) {
  const matches = String(text || "").toLowerCase().match(/[a-z0-9\u0D00-\u0D7F]{2,}/g) || [];
  return new Set(matches.filter((w) => !YT_STOP_WORDS.has(w)));
}

async function tgCall(token, method, body) {
  const res = await fetch(`https://api.telegram.org/bot${token}/${method}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return res.json().catch(() => ({ ok: false }));
}

async function getMaterials() {
  const now = Date.now();
  if (now - materialsCache.ts < 5 * 60 * 1000 && materialsCache.items.length > 0) {
    return materialsCache.items;
  }
  try {
    const r = await fetch(MATERIALS_RAW_URL, { cf: { cacheTtl: 120 } });
    if (r.ok) {
      const data = await r.json();
      if (Array.isArray(data)) {
        materialsCache = { ts: now, items: data };
        return data;
      }
    }
  } catch {}
  return materialsCache.items || [];
}

async function getRecentYouTubeVideos() {
  const now = Date.now();
  if (now - ytCache.ts < 10 * 60 * 1000 && ytCache.items.length > 0) {
    return ytCache.items;
  }
  try {
    const r = await fetch(YT_RSS_URL, { cf: { cacheTtl: 300 } });
    if (r.ok) {
      const xml = await r.text();
      const entries = xml.match(/<entry>[\s\S]*?<\/entry>/g) || [];
      const items = [];
      for (const entry of entries.slice(0, 15)) {
        const vid = (entry.match(/<yt:videoId>([^<]+)<\/yt:videoId>/) || [])[1]?.trim();
        const titleRaw = (entry.match(/<title>([^<]+)<\/title>/) || [])[1]?.trim() || "";
        if (vid) {
          items.push({
            id: vid,
            title: decodeXmlEntities(titleRaw),
            url: `https://youtu.be/${vid}`,
          });
        }
      }
      if (items.length) {
        ytCache = { ts: now, items };
        return items;
      }
    }
  } catch {}
  return ytCache.items || [];
}

async function getYoutubeVideoLink(queryText = "") {
  const videos = await getRecentYouTubeVideos();
  if (!videos.length) {
    return { url: YT_CHANNEL_URL, label: "YouTube ചാനൽ", matched: false };
  }
  const qTokens = tokenize(queryText);
  if (qTokens.size > 0) {
    let bestScore = 0;
    let bestVid = null;
    for (const v of videos) {
      const vTokens = tokenize(v.title);
      let overlap = 0;
      for (const t of qTokens) {
        if (vTokens.has(t)) overlap++;
      }
      if (overlap > bestScore) {
        bestScore = overlap;
        bestVid = v;
      }
    }
    if (bestVid && bestScore >= 1) {
      return { url: bestVid.url, label: "ബന്ധപ്പെട്ട YouTube വീഡിയോ", matched: true };
    }
  }
  return { url: videos[0].url, label: "പുതിയ YouTube വീഡിയോ", matched: false };
}

async function getGeminiModels(apiKey) {
  const now = Date.now();
  if (now - geminiModelCache.ts < 6 * 60 * 60 * 1000 && geminiModelCache.models.length > 0) {
    return geminiModelCache.models;
  }
  const defaults = ["gemini-3-flash-preview", "gemini-2.5-flash"];
  try {
    const r = await fetch(
      `https://generativelanguage.googleapis.com/v1beta/models?key=${encodeURIComponent(apiKey)}`
    );
    if (r.ok) {
      const data = await r.json();
      const found = (data.models || [])
        .filter((m) => (m.supportedGenerationMethods || []).includes("generateContent"))
        .map((m) => String(m.name || "").replace(/^models\//, ""))
        .filter((n) => /gemini-.*flash/i.test(n) && !/image|tts|audio|live|omni/i.test(n));
      if (found.length) {
        found.sort((a, b) => (b.includes("3-") ? 1 : 0) - (a.includes("3-") ? 1 : 0));
        geminiModelCache = { ts: now, models: [...new Set([...found, ...defaults])].slice(0, 4) };
        return geminiModelCache.models;
      }
    }
  } catch {}
  return defaults;
}

function extractGeminiText(json) {
  const parts = json?.candidates?.[0]?.content?.parts || [];
  // Skip hidden thinking parts so only the actual user-facing answer is returned!
  const textParts = parts
    .filter((p) => !p?.thought && typeof p?.text === "string" && p.text.trim())
    .map((p) => p.text);
  return textParts.join("").trim();
}

const MEMORY_MAX_TURNS = 6; // 3 user+model pairs
const MEMORY_TTL_MS = 30 * 60 * 1000; // 30 minutes retention
const MEMORY_FOLLOWUP_MS = 15 * 60 * 1000; // 15 minutes active follow-up window in groups
const memFallback = new Map();

async function loadUserMemory(env, key) {
  if (!key) return { turns: [], active: false, ts: 0 };
  const now = Date.now();
  let rec = null;
  if (env.CHAT_MEMORY && typeof env.CHAT_MEMORY.get === "function") {
    try {
      rec = await env.CHAT_MEMORY.get(`u:${key}`, "json");
    } catch {}
  }
  if (!rec) {
    rec = memFallback.get(key) || null;
  }
  if (!rec || !Array.isArray(rec.turns) || now - (rec.ts || 0) > MEMORY_TTL_MS) {
    return { turns: [], active: false, ts: 0 };
  }
  return {
    turns: rec.turns.slice(-MEMORY_MAX_TURNS),
    active: now - (rec.ts || 0) <= MEMORY_FOLLOWUP_MS,
    ts: rec.ts || 0,
  };
}

async function saveUserMemory(env, key, turns) {
  if (!key) return;
  const rec = { ts: Date.now(), turns: turns.slice(-MEMORY_MAX_TURNS) };
  memFallback.set(key, rec);
  if (memFallback.size > 300) {
    const oldest = memFallback.keys().next().value;
    if (oldest) memFallback.delete(oldest);
  }
  if (env.CHAT_MEMORY && typeof env.CHAT_MEMORY.put === "function") {
    try {
      await env.CHAT_MEMORY.put(`u:${key}`, JSON.stringify(rec), {
        expirationTtl: Math.floor(MEMORY_TTL_MS / 1000),
      });
    } catch {}
  }
}

async function clearUserMemory(env, key) {
  if (!key) return;
  memFallback.delete(key);
  if (env.CHAT_MEMORY && typeof env.CHAT_MEMORY.delete === "function") {
    try {
      await env.CHAT_MEMORY.delete(`u:${key}`);
    } catch {}
  }
}

async function callGemini(
  apiKey,
  prompt,
  { systemPrompt = "", maxTokens = 1200, temperature = 0.3, jsonMode = false, history = [] } = {}
) {
  if (!apiKey) return null;
  const models = await getGeminiModels(apiKey);
  const contents = [];
  for (const t of history || []) {
    if ((t.role === "user" || t.role === "model") && typeof t.text === "string" && t.text.trim()) {
      contents.push({ role: t.role, parts: [{ text: t.text.slice(0, 1200) }] });
    }
  }
  contents.push({ role: "user", parts: [{ text: prompt }] });

  for (const model of models.slice(0, 3)) {
    // Try disabling hidden thinking tokens first (prevents truncated 3-word replies on Flash 2.5/3!),
    // then retry once without thinkingConfig if a model rejects the field.
    const configs = [{ includeThinkingOff: true }, { includeThinkingOff: false }];
    for (const opt of configs) {
      const genCfg = { maxOutputTokens: maxTokens, temperature };
      if (jsonMode) genCfg.responseMimeType = "application/json";
      if (opt.includeThinkingOff) {
        genCfg.thinkingConfig = { thinkingBudget: 0 };
      }

      const body = {
        contents,
        generationConfig: genCfg,
      };
      if (systemPrompt) {
        body.system_instruction = { parts: [{ text: systemPrompt }] };
      }

      try {
        const r = await fetch(
          `https://generativelanguage.googleapis.com/v1beta/models/${model}:generateContent?key=${encodeURIComponent(apiKey)}`,
          {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(body),
          }
        );
        if (r.status === 400 && opt.includeThinkingOff) {
          // Model doesn't support thinkingConfig — retry without it
          continue;
        }
        if (!r.ok) break;
        const j = await r.json();
        const txt = extractGeminiText(j);
        if (txt) return txt;
        break;
      } catch {
        break;
      }
    }
  }
  return null;
}

function studentHelpText() {
  return (
    "🎓 <b>TCU Study Bot കമാൻഡുകൾ (Instant!):</b>\n\n" +
    "• <code>/notes</code> — സെമസ്റ്റർ തിരിച്ച് PDF മെനു തുറക്കാൻ\n" +
    "• <code>/quiz &lt;topic&gt;</code> — Interactive Quiz Poll (ഉദാ: <code>/quiz 3 DBMS</code>)\n" +
    "• <code>/mcq &lt;topic&gt;</code> — Multiple-choice ചോദ്യം\n" +
    "• <code>/answer &lt;doubt&gt;</code> — വിഷയ സംശയത്തിന് വിശദമായ മറുപടി\n" +
    "• <code>/plan &lt;course / days&gt;</code> — സ്റ്റഡി പ്ലാൻ (ഉദാ: <code>/plan BCom S5 7 days</code>)\n\n" +
    `📚 Study material & WhatsApp groups:\n${LINKTREE_URL}\n(ഒന്നിലധികം group-ൽ join ചെയ്യരുത്!)`
  );
}

async function sendNotesMenu(token, chatId, replyToId) {
  const mats = await getMaterials();
  const total = mats.length;
  const keyboard = [
    [
      { text: "📘 Sem 1", callback_data: "mat_sem_1st" },
      { text: "📘 Sem 2", callback_data: "mat_sem_2nd" },
      { text: "📘 Sem 3", callback_data: "mat_sem_3rd" },
    ],
    [
      { text: "📗 Sem 4", callback_data: "mat_sem_4th" },
      { text: "📗 Sem 5", callback_data: "mat_sem_5th" },
      { text: "📗 Sem 6", callback_data: "mat_sem_6th" },
    ],
    [{ text: `📚 All Saved PDFs (${total})`, callback_data: "mat_all" }],
    [{ text: "🔗 Study Material & WhatsApp Groups", url: LINKTREE_URL }],
  ];
  await tgCall(token, "sendMessage", {
    chat_id: chatId,
    text:
      "📚 <b>TCU Study Material Menu</b>\n" +
      `Telegram Vault-ൽ ഇപ്പോൾ <b>${total}</b> PDF-കൾ ഉണ്ട്.\n` +
      "നിങ്ങളുടെ സെമസ്റ്റർ തിരഞ്ഞെടുക്കൂ:",
    parse_mode: "HTML",
    reply_markup: { inline_keyboard: keyboard },
    reply_to_message_id: replyToId || undefined,
  });
}

async function handleCallbackQuery(env, cb) {
  const cbId = cb.id;
  const data = String(cb.data || "");
  const chatId = cb?.message?.chat?.id;
  if (!cbId || !chatId || !data.startsWith("mat_")) return;

  await tgCall(env.TELEGRAM_BOT_TOKEN, "answerCallbackQuery", { callback_query_id: cbId });

  const mats = await getMaterials();
  let matched = [];
  let label = "";
  if (data === "mat_all") {
    matched = mats.slice(-5);
    label = "സേവ് ചെയ്ത PDF-കൾ";
  } else {
    const semTag = data.replace(/^mat_sem_/, "");
    matched = mats.filter((m) => Array.isArray(m.tokens) && m.tokens.includes(semTag)).slice(-5);
    label = `${semTag.toUpperCase()} Semester PDF-കൾ`;
  }

  if (!matched.length) {
    await tgCall(env.TELEGRAM_BOT_TOKEN, "sendMessage", {
      chat_id: chatId,
      text:
        `ℹ️ ${label} ഇതുവരെ Telegram Vault-ൽ അപ്‌ലോഡ് ചെയ്തിട്ടില്ല.\n` +
        `ഒന്നിലധികം group-ൽ join ചെയ്യരുത്! 😊\nStudy material & WhatsApp groups:\n${LINKTREE_URL}`,
    });
    return;
  }

  for (const m of matched) {
    const cap = [
      `📄 ${m.caption || m.file_name || "Study Material"}`,
      m.summary ? `\n📝 സംഗ്രഹം:\n${m.summary}` : "",
    ]
      .filter(Boolean)
      .join("\n")
      .slice(0, 1000);
    await tgCall(env.TELEGRAM_BOT_TOKEN, "sendDocument", {
      chat_id: chatId,
      document: m.file_id,
      caption: cap,
    });
  }
}

async function sendQuizPolls(env, chatId, topic, count, replyToId) {
  const n = Math.max(1, Math.min(5, count || 1));
  const cleanTopic = String(topic || "Calicut University General Knowledge").slice(0, 200);
  const prompt =
    `Generate exactly ${n} high-quality exam-level multiple-choice question(s) on the topic: '${cleanTopic}'. ` +
    "Keep language clear for Kerala college students (simple English or bilingual Malayalam+English key terms). " +
    'Return ONLY a JSON array where each object has exact keys: "question" (max 250 chars), ' +
    '"options" (array of exactly 4 short strings, max 90 chars each), "correct_index" (integer 0 to 3), ' +
    '"explanation" (max 170 chars). No markdown fences.';

  const raw = await callGemini(env.GEMINI_API_KEY, prompt, {
    maxTokens: 1600,
    temperature: 0.4,
    jsonMode: true,
  });
  let mcqs = [];
  if (raw) {
    try {
      const cleaned = raw.trim().replace(/^```(?:json)?\s*|\s*```$/gi, "");
      let parsed = JSON.parse(cleaned);
      if (parsed && !Array.isArray(parsed)) parsed = parsed.questions || parsed.mcqs || [parsed];
      if (Array.isArray(parsed)) {
        mcqs = parsed
          .filter(
            (q) =>
              q &&
              q.question &&
              Array.isArray(q.options) &&
              q.options.length === 4 &&
              Number.isInteger(Number(q.correct_index)) &&
              Number(q.correct_index) >= 0 &&
              Number(q.correct_index) <= 3
          )
          .slice(0, n);
      }
    } catch {}
  }

  if (!mcqs.length) {
    await tgCall(env.TELEGRAM_BOT_TOKEN, "sendMessage", {
      chat_id: chatId,
      text: "ക്ഷമിക്കണം, ഇപ്പോൾ ക്വിസ് തയ്യാറാക്കാൻ കഴിഞ്ഞില്ല — <code>/quiz Operating System</code> എന്ന് വീണ്ടും ശ്രമിക്കൂ!",
      parse_mode: "HTML",
      reply_to_message_id: replyToId,
    });
    return;
  }

  for (let i = 0; i < mcqs.length; i++) {
    const q = mcqs[i];
    await tgCall(env.TELEGRAM_BOT_TOKEN, "sendPoll", {
      chat_id: chatId,
      question: String(q.question).slice(0, 290),
      options: q.options.map((o) => String(o).slice(0, 95)),
      type: "quiz",
      correct_option_id: Number(q.correct_index),
      is_anonymous: true,
      explanation: q.explanation ? String(q.explanation).slice(0, 195) : undefined,
      reply_to_message_id: i === 0 ? replyToId : undefined,
    });
  }
}

function b64DecodeUtf8(b64) {
  const bin = atob(String(b64 || "").replace(/\s+/g, ""));
  const bytes = Uint8Array.from(bin, (ch) => ch.charCodeAt(0));
  return new TextDecoder("utf-8").decode(bytes);
}

function b64EncodeUtf8(str) {
  const bytes = new TextEncoder().encode(String(str || ""));
  let bin = "";
  for (let i = 0; i < bytes.length; i++) {
    bin += String.fromCharCode(bytes[i]);
  }
  return btoa(bin);
}

async function queueOwnerCustomPost(env, entry) {
  if (!env.GITHUB_PAT) return { queued: false, dispatched: false };
  const apiBase = `https://api.github.com/repos/${GH_REPO}/contents/state/custom_queue.json`;
  const headers = {
    Authorization: `Bearer ${env.GITHUB_PAT}`,
    Accept: "application/vnd.github+json",
    "User-Agent": "tcu-tg-worker",
  };
  let existing = [];
  let sha;
  try {
    const getRes = await fetch(apiBase, { headers });
    if (getRes.ok) {
      const info = await getRes.json();
      sha = info.sha;
      const decoded = b64DecodeUtf8(info.content);
      const parsed = JSON.parse(decoded);
      if (Array.isArray(parsed)) existing = parsed;
    }
  } catch {}
  existing.push(entry);
  const contentB64 = b64EncodeUtf8(JSON.stringify(existing, null, 2) + "\n");
  const putRes = await fetch(apiBase, {
    method: "PUT",
    headers: { ...headers, "Content-Type": "application/json" },
    body: JSON.stringify({
      message: "chore: queue owner custom post via Telegram webhook",
      content: contentB64,
      ...(sha ? { sha } : {}),
    }),
  });
  if (!putRes.ok) {
    return { queued: false, dispatched: false };
  }
  let dispatched = false;
  try {
    const dispRes = await fetch(
      `https://api.github.com/repos/${GH_REPO}/actions/workflows/tcu_telegram_autopilot.yml/dispatches`,
      {
        method: "POST",
        headers: { ...headers, "Content-Type": "application/json" },
        body: JSON.stringify({ ref: "main" }),
      }
    );
    dispatched = dispRes.status === 204 || dispRes.ok;
  } catch {}
  return { queued: true, dispatched };
}

const PLATFORM_ORDER = ["tg", "ig", "yt"];
const PLATFORM_TOKEN_MAP = {
  all: ["tg", "ig", "yt"],
  tg: ["tg"],
  telegram: ["tg"],
  ig: ["ig"],
  insta: ["ig"],
  instagram: ["ig"],
  yt: ["yt"],
  youtube: ["yt"],
};

function normalizePlatforms(list) {
  const chosen = new Set();
  for (const item of list || []) {
    const key = String(item || "").trim().toLowerCase();
    for (const p of PLATFORM_TOKEN_MAP[key] || []) {
      chosen.add(p);
    }
  }
  const ordered = PLATFORM_ORDER.filter((p) => chosen.has(p));
  return ordered.length ? ordered : [...PLATFORM_ORDER];
}

function formatPlatformsLabel(platforms) {
  return normalizePlatforms(platforms)
    .map((p) => p.toUpperCase())
    .join(" + ");
}

function parsePlatformSuffix(suffix) {
  const s = String(suffix || "").toLowerCase();
  if (!s) return null;
  if (s === "all") return [...PLATFORM_ORDER];
  const m = s.match(/^(?:tg|ig|yt)+$/);
  if (!m) return null;
  const parts = s.match(/(?:tg|ig|yt)/g) || [];
  return normalizePlatforms(parts);
}

function consumeLeadingPlatformTokens(text) {
  let remaining = String(text || "").trimStart();
  const matched = [];
  const tokenRe =
    /^((?:all|tg|telegram|ig|insta|instagram|yt|youtube)(?:[,+/](?:all|tg|telegram|ig|insta|instagram|yt|youtube))*)([:,+]?)(?=\s|$)/i;
  while (remaining) {
    const m = remaining.match(tokenRe);
    if (!m) break;
    const rawGroup = m[1];
    const trail = m[2] || "";
    for (const tok of rawGroup.split(/[,+/]/)) {
      if (tok) matched.push(tok);
    }
    remaining = remaining.slice(m[0].length).replace(/^[,\s]+/, "");
    if (trail === ":") {
      break;
    }
  }
  return {
    platforms: matched.length ? normalizePlatforms(matched) : [...PLATFORM_ORDER],
    body: remaining.trim(),
    hasExplicitTags: matched.length > 0,
  };
}

function parseOwnerPostCommand(rawText, rawCaption, hasPhoto) {
  const text = String(rawText || "").trim();
  const caption = String(rawCaption || "").trim();

  // 1) Slash command: /post, /postall, /posttg, /postig, /postyt, /posttgig, /posttgyt, /postigyt, etc.
  const slashMatch = text.match(/^\/post([a-z]*)(?:@[A-Za-z0-9_]+)?(?:[:\s]\s*([\s\S]*))?$/i);
  if (slashMatch) {
    const suffix = (slashMatch[1] || "").toLowerCase();
    const rest = (slashMatch[2] || "").trim();
    const suffixPlatforms = suffix ? parsePlatformSuffix(suffix) : null;
    if (suffix && !suffixPlatforms) {
      return null; // e.g. /posthelp or unrelated /post... command
    }
    if (suffixPlatforms) {
      return {
        platforms: suffixPlatforms,
        text: rest.replace(/^:\s*/, "").trim(),
      };
    }
    const parsed = consumeLeadingPlatformTokens(rest);
    return {
      platforms: parsed.platforms,
      text: parsed.body,
    };
  }

  // 2) Text prefix: "post: <text>" or "post tg ig: <text>"
  const colonMatch = text.match(/^post(?:\s+([a-z,+/\s]+?))?\s*:\s*([\s\S]*)$/i);
  if (colonMatch) {
    const tagPart = (colonMatch[1] || "").trim();
    const bodyPart = (colonMatch[2] || "").trim();
    if (!tagPart) {
      const parsed = consumeLeadingPlatformTokens(bodyPart);
      return { platforms: parsed.platforms, text: parsed.body };
    }
    const parsedTags = consumeLeadingPlatformTokens(tagPart);
    if (parsedTags.hasExplicitTags && !parsedTags.body) {
      return { platforms: parsedTags.platforms, text: bodyPart };
    }
  }

  // 3) Photo upload (with optional /post ... or /posttgig caption)
  if (hasPhoto) {
    if (caption) {
      const capCmd = parseOwnerPostCommand(caption, "", false);
      if (capCmd) {
        return capCmd;
      }
    }
    return {
      platforms: [...PLATFORM_ORDER],
      text: caption,
    };
  }

  return null;
}

function ownerPostHelpText() {
  return (
    "📤 TCU Owner Tools (Instant Webhook Bot):\n\n" +
    "1) Platform-Selective Custom Post:\n" +
    "   • /post <news> അല്ലെങ്കിൽ /postall <news> → TG + IG + YT\n" +
    "   • /posttg <news> → Telegram മാത്രം\n" +
    "   • /postig <news> → Instagram (Feed + Trial Reel) മാത്രം\n" +
    "   • /postyt <news> → YouTube 16:9 മാത്രം\n" +
    "   • /posttgig <news> → TG + IG (YT ഒഴിവാക്കും, ക്വാട്ട ലാഭിക്കാം!)\n" +
    "   • /posttgyt <news> → TG + YT\n" +
    "   • /postigyt <news> → IG + YT\n" +
    "   • സ്പേസ് ഇട്ടും ഉപയോഗിക്കാം: /post tg ig <news> അല്ലെങ്കിൽ post tg ig: <news>\n" +
    "   • ഫോട്ടോ അയക്കുമ്പോൾ ക്യാപ്ഷനിൽ /post tg ig അല്ലെങ്കിൽ /post yt എന്ന് കൊടുക്കാം!\n\n" +
    "2) PDF Vault & Study Tools:\n" +
    "   • /materials — സേവ് ചെയ്ത PDF-കൾ കാണാൻ\n" +
    "   • /notes — Sem 1–6 PDF മെനു\n" +
    "   • /quiz [1-5] <topic> | /answer <doubt> | /plan <course days>"
  );
}

async function handleUpdate(env, update) {
  const token = env.TELEGRAM_BOT_TOKEN;
  if (!token || !update) return;

  if (update.callback_query) {
    await handleCallbackQuery(env, update.callback_query);
    return;
  }

  const msg = update.message;
  if (!msg || msg?.from?.is_bot || msg.is_automatic_forward) return;
  const chatId = msg?.chat?.id;
  const chatType = msg?.chat?.type || "private";
  const msgId = msg.message_id;
  const rawText = (msg.text || "").trim();
  const rawCaption = (msg.caption || "").trim();
  if (!chatId) return;

  const ownerId = String(env.TELEGRAM_CHAT_ID || "").trim();
  const isOwnerDm = Boolean(ownerId && chatType === "private" && String(chatId) === ownerId);

  if (isOwnerDm) {
    const low = rawText.toLowerCase();
    if (low === "/posthelp" || low === "/help") {
      await tgCall(token, "sendMessage", {
        chat_id: chatId,
        reply_to_message_id: msgId,
        text: ownerPostHelpText(),
      });
      return;
    }
    if (low === "/materials") {
      const mats = await getMaterials();
      const text = !mats.length
        ? "📚 ഇതുവരെ PDF-കൾ ഒന്നും സേവ് ചെയ്തിട്ടില്ല."
        : [`📚 സേവ് ചെയ്ത PDF-കൾ: ${mats.length}`, ...mats.slice(-10).map((m, i) => `${i + 1}. ${m.caption || m.file_name}`)].join("\n");
      await tgCall(token, "sendMessage", { chat_id: chatId, text: text.slice(0, 3900), reply_to_message_id: msgId });
      return;
    }
    const hasPhoto = Boolean(msg.photo && msg.photo.length);
    const parsedPost = parseOwnerPostCommand(rawText, rawCaption, hasPhoto);
    if (parsedPost) {
      if (!hasPhoto && !parsedPost.text) {
        await tgCall(token, "sendMessage", {
          chat_id: chatId,
          reply_to_message_id: msgId,
          text:
            `ℹ️ പോസ്റ്റ് ചെയ്യാനുള്ള വാർത്ത കൂടി ചേർക്കൂ (${formatPlatformsLabel(parsedPost.platforms)}).\n` +
            "ഉദാഹരണം: /post tg ig നാളത്തെ പരീക്ഷ മാറ്റി!\n" +
            "എല്ലാ കമാൻഡുകളും കാണാൻ: /posthelp",
        });
        return;
      }
      const platformLabel = formatPlatformsLabel(parsedPost.platforms);
      const res = await queueOwnerCustomPost(env, {
        msg_id: msgId,
        text: parsedPost.text,
        photo_file_id: hasPhoto ? msg.photo[msg.photo.length - 1].file_id : "",
        platforms: parsedPost.platforms,
      });
      const detailParts = [];
      if (parsedPost.platforms.includes("tg")) detailParts.push("Telegram");
      if (parsedPost.platforms.includes("ig")) detailParts.push("Instagram (Feed & Trial Reel)");
      if (parsedPost.platforms.includes("yt")) detailParts.push("16:9 YouTube");
      await tgCall(token, "sendMessage", {
        chat_id: chatId,
        reply_to_message_id: msgId,
        text: res.queued && res.dispatched
          ? `🚀 സ്വീകരിച്ചു! [${platformLabel}]\nഉടൻ തന്നെ ${detailParts.join(", ")} എന്നിവയിലേക്ക് പബ്ലിഷിംഗ് തുടങ്ങി!`
          : res.queued
            ? `✅ കസ്റ്റം പോസ്റ്റ് ക്യൂവിൽ ചേർത്തു! [${platformLabel}]\nഅടുത്ത ഓട്ടോപൈലറ്റ് റണ്ണിൽ (≤15 മിനിറ്റ്) ${detailParts.join(", ")}-ലേക്ക് പബ്ലിഷ് ആകും.`
            : "ℹ️ ഓട്ടോ-പബ്ലിഷ് ഓൺ ആക്കാൻ Cloudflare Worker-ൽ GITHUB_PAT (repo+workflow) സീക്രട്ട് കൂടി ചേർക്കൂ.",
      });
      return;
    }
  }

  const queryText = rawText || rawCaption;
  if (!queryText) return;

  // Slash commands (works in both DMs & groups; strips @botusername)
  const cmdMatch = rawText.match(/^\/([a-zA-Z]+)(?:@[A-Za-z0-9_]+)?(?:\s+([\s\S]*))?$/);
  if (cmdMatch) {
    const cmd = cmdMatch[1].toLowerCase();
    const arg = (cmdMatch[2] || "").trim();

    if (cmd === "studyhelp" || cmd === "help" || cmd === "start") {
      await tgCall(token, "sendMessage", {
        chat_id: chatId,
        text: studentHelpText(),
        parse_mode: "HTML",
        disable_web_page_preview: true,
        reply_to_message_id: msgId,
      });
      return;
    }
    if (cmd === "notes") {
      await sendNotesMenu(token, chatId, msgId);
      return;
    }
    if (cmd === "quiz" || cmd === "mcq") {
      let n = chatType === "private" ? 3 : 1;
      let topic = arg;
      const numMatch = arg.match(/^([1-5])\s+([\s\S]+)$/);
      if (numMatch) {
        n = Number(numMatch[1]);
        topic = numMatch[2].trim();
      }
      if (!topic) {
        await tgCall(token, "sendMessage", {
          chat_id: chatId,
          text: "ഉദാഹരണം: <code>/quiz Operating System</code> അല്ലെങ്കിൽ <code>/quiz 3 DBMS</code> എന്ന് അയക്കൂ!",
          parse_mode: "HTML",
          reply_to_message_id: msgId,
        });
        return;
      }
      await sendQuizPolls(env, chatId, topic, n, msgId);
      return;
    }
    if (cmd === "answer") {
      if (!arg) {
        await tgCall(token, "sendMessage", {
          chat_id: chatId,
          text: "ഉദാഹരണം: <code>/answer What is normalization in DBMS?</code>",
          parse_mode: "HTML",
          reply_to_message_id: msgId,
        });
        return;
      }
      const txt = await callGemini(
        env.GEMINI_API_KEY,
        `Question: ${arg.slice(0, 700)}`,
        {
          systemPrompt:
            "You are an expert, friendly Calicut University tutor on Telegram. " +
            "Explain clearly for college exams in natural Malayalam (keep standard English technical terms in brackets). " +
            "Use clean short paragraphs or bullet points as appropriate so the student understands completely (do not truncate mid-sentence). " +
            "Never invent official exam dates or university notifications.",
          maxTokens: 1400,
          temperature: 0.25,
        }
      );
      await tgCall(token, "sendMessage", {
        chat_id: chatId,
        parse_mode: "HTML",
        reply_to_message_id: msgId,
        text: txt
          ? `📘 <b>${escapeHtml(arg.slice(0, 90))}</b>\n\n${escapeHtml(txt.slice(0, 3700))}`
          : "ക്ഷമിക്കണം, ഇപ്പോൾ ഉത്തരം തയ്യാറാക്കാൻ കഴിഞ്ഞില്ല — കുറച്ചുകഴിഞ്ഞ് വീണ്ടും ശ്രമിക്കൂ.",
      });
      return;
    }
    if (cmd === "plan") {
      if (!arg) {
        await tgCall(token, "sendMessage", {
          chat_id: chatId,
          text: "ഉദാഹരണം: <code>/plan BCom 5th sem 7 days</code>",
          parse_mode: "HTML",
          reply_to_message_id: msgId,
        });
        return;
      }
      const txt = await callGemini(
        env.GEMINI_API_KEY,
        `Goal: ${arg.slice(0, 500)}`,
        {
          systemPrompt:
            "Create a realistic, well-structured exam study plan for a Calicut University college student. " +
            "Use natural Malayalam with English subject terms where helpful. " +
            "Organize day-by-day blocks, revision, and PYQ practice clearly without cutting off. " +
            "Never invent exact official exam dates.",
          maxTokens: 1600,
          temperature: 0.3,
        }
      );
      await tgCall(token, "sendMessage", {
        chat_id: chatId,
        parse_mode: "HTML",
        reply_to_message_id: msgId,
        text: txt
          ? `🗓 <b>സ്റ്റഡി പ്ലാൻ: ${escapeHtml(arg.slice(0, 80))}</b>\n\n${escapeHtml(txt.slice(0, 3700))}`
          : "ക്ഷമിക്കണം, ഇപ്പോൾ സ്റ്റഡി പ്ലാൻ തയ്യാറാക്കാൻ കഴിഞ്ഞില്ല — കുറച്ചുകഴിഞ്ഞ് വീണ്ടും ശ്രമിക്കൂ.",
      });
      return;
    }
    if (cmd === "reset" || cmd === "clear") {
      const uid = msg?.from?.id;
      if (uid) await clearUserMemory(env, `${chatId}:${uid}`);
      await tgCall(token, "sendMessage", {
        chat_id: chatId,
        reply_to_message_id: msgId,
        text: "🔄 നിങ്ങളുടെ മുൻ സംഭാഷണം ക്ലിയർ ചെയ്തു — പുതിയ ചോദ്യം ചോദിക്കാം!",
      });
      return;
    }
  }

  // Per-user isolated conversation memory (User A, B, C in the same group NEVER mix!)
  const userId = msg?.from?.id;
  const memKey = userId ? `${chatId}:${userId}` : "";
  const mem = await loadUserMemory(env, memKey);
  const replyMsg = msg.reply_to_message;
  const isReplyToBot = Boolean(replyMsg?.from?.is_bot && (replyMsg?.text || replyMsg?.caption));
  const isFollowUp = Boolean(mem.active) || isReplyToBot;

  // Group filter: answer questions, study-material requests, OR follow-ups from this user's own active chat!
  if (chatType !== "private" && !QUESTION_RE.test(queryText) && !MATERIALS_RE.test(queryText) && !isFollowUp) {
    return;
  }

  // Fast material / capsule / notes menu
  if (MATERIALS_RE.test(queryText)) {
    await sendNotesMenu(token, chatId, msgId);
    return;
  }

  // Build clean per-user multi-turn history
  const history = [...mem.turns];
  if (history.length === 0 && isReplyToBot) {
    const botPrev = String(replyMsg.text || replyMsg.caption || "").slice(0, 1000);
    if (botPrev) {
      history.push({ role: "model", text: botPrev });
    }
  }

  // Match YouTube video using combined user context (e.g. "2020 update" + "BCom")
  const combinedQuery = [
    ...history.filter((t) => t.role === "user").slice(-2).map((t) => t.text),
    queryText,
  ].join(" ");
  const yt = await getYoutubeVideoLink(combinedQuery);

  // Full natural Gemini reply — handles multi-turn follow-ups AND unclear/gibberish messages gracefully!
  const systemPrompt =
    "You are the friendly, knowledgeable Telegram assistant for 'Troll Calicut University (TCU)'.\n" +
    "Rules:\n" +
    "1. Reply in clear, natural, complete Malayalam (keep common English academic terms where natural).\n" +
    "2. Adapt your length naturally to the question — a short helpful paragraph for a simple question, or a fuller well-structured paragraph/bullets when more detail is needed. NEVER cut off or reply with just 2–3 random words.\n" +
    "3. MULTI-TURN CONTEXT: Always combine this user's previous messages in the conversation history with their latest message! (For example, if their previous message was '2020 any update?', you asked for course/semester, and now they reply just 'BCom', treat their full question as '2020 BCom update' and answer accordingly!)\n" +
    "4. IMPORTANT — Unclear / incomplete / gibberish / vague messages (for example: just '2020 update', 'BCom', random letters, or missing details): DO NOT guess or give a weird unrelated answer! Instead, politely say what you still need to clarify (ഏത് കോഴ്സ്/സെമസ്റ്റർ/അഡ്മിഷൻ വർഷം, റെഗുലർ/ഡിസ്റ്റൻസ് (CDOE), റിസൾട്ട് / ടൈംടേബിൾ / നോട്ടിഫിക്കേഷൻ / സിലബസ് / സ്റ്റഡി മെറ്റീരിയൽ എന്നിവയിൽ ഏതാണ് വേണ്ടത്?), with 1–2 short examples.\n" +
    "5. Never invent exact exam dates, results, fees, or deadlines — guide students to check official portals when needed:\n" +
    `   • Results: ${RESULTS_URL}\n` +
    `   • Notifications & Timetables: ${PB_NOTIF_URL}\n` +
    `   • Study Materials & WhatsApp Groups: ${LINKTREE_URL} (warn: ഒന്നിലധികം group-ൽ join ചെയ്യരുത്!)\n` +
    "6. Do NOT include any YouTube URL yourself (the system will attach the latest/matching TCU YouTube video link automatically below your answer if helpful).";

  const aiReply = await callGemini(
    env.GEMINI_API_KEY,
    queryText.slice(0, 800),
    { systemPrompt, maxTokens: 1200, temperature: 0.35, history }
  );

  // Bulletproof fallback if Gemini is temporarily busy (429/503) — NEVER stay silent or send gibberish!
  let finalText = aiReply;
  if (!finalText) {
    finalText =
      "നിങ്ങൾ അയച്ച മെസ്സേജ് വ്യക്തമായി മനസ്സിലാക്കാനായില്ല അല്ലെങ്കിൽ സെർവർ ഇപ്പോൾ തിരക്കിലാണ്. 😊\n\n" +
      "കൃത്യമായ മറുപടി തരാൻ നിങ്ങളുടെ കോഴ്സ്, സെമസ്റ്റർ, പിന്നെ എന്താണ് വേണ്ടത് (റിസൾട്ട് / ടൈംടേബിൾ / നോട്ടിഫിക്കേഷൻ / സ്റ്റഡി മെറ്റീരിയൽ / സംശയം) എന്ന് കുറച്ച് വ്യക്തമായി ഒന്ന് അയക്കാമോ?\n\n" +
      "ഉദാഹരണം:\n" +
      "• BCom 3rd sem result എപ്പോൾ വരും?\n" +
      "• /notes അല്ലെങ്കിൽ /quiz DBMS\n\n" +
      `ഔദ്യോഗിക പോർട്ടലുകൾ:\n• റിസൾട്ട്: ${RESULTS_URL}\n• നോട്ടിഫിക്കേഷൻ: ${PB_NOTIF_URL}\n• സ്റ്റഡി മെറ്റീരിയൽ: ${LINKTREE_URL} (ഒന്നിലധികം group-ൽ join ചെയ്യരുത്!)`;
  }

  // Save this user's own conversation turn (without the auto-appended YouTube link footer)
  if (memKey && aiReply) {
    await saveUserMemory(env, memKey, [
      ...history,
      { role: "user", text: queryText.slice(0, 600) },
      { role: "model", text: aiReply.slice(0, 900) },
    ]);
  }

  // Attach matching or latest TCU YouTube video cleanly
  if (yt?.url && !finalText.includes(yt.url)) {
    finalText += `\n\n▶️ ${yt.label}: ${yt.url}`;
  }

  await tgCall(token, "sendMessage", {
    chat_id: chatId,
    text: finalText.slice(0, 3900),
    reply_to_message_id: msgId,
    disable_web_page_preview: false,
  });
}

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);

    if (url.pathname === "/" || url.pathname === "/health") {
      return new Response(
        JSON.stringify({
          ok: true,
          service: "tcu-telegram-instant-webhook",
          version: "2.5",
          has_bot_token: Boolean(env.TELEGRAM_BOT_TOKEN),
          has_gemini_key: Boolean(env.GEMINI_API_KEY),
          has_webhook_secret: Boolean(env.WEBHOOK_SECRET),
          has_kv_memory: Boolean(env.CHAT_MEMORY),
        }),
        { headers: { "Content-Type": "application/json" } }
      );
    }

    // One-time browser helper to register Telegram webhook using the encrypted TELEGRAM_BOT_TOKEN
    if (url.pathname === "/setup") {
      if (!env.TELEGRAM_BOT_TOKEN) {
        return new Response("Missing TELEGRAM_BOT_TOKEN secret", { status: 400 });
      }
      if (!env.WEBHOOK_SECRET) {
        return new Response("Set WEBHOOK_SECRET first in Worker Variables and Secrets", { status: 400 });
      }
      const key = url.searchParams.get("key") || "";
      if (!timingSafeEqual(key, env.WEBHOOK_SECRET)) {
        return new Response("Unauthorized", { status: 401 });
      }
      const webhookUrl = `${url.origin}/webhook`;
      const res = await tgCall(env.TELEGRAM_BOT_TOKEN, "setWebhook", {
        url: webhookUrl,
        secret_token: env.WEBHOOK_SECRET,
        allowed_updates: ["message", "callback_query"],
        drop_pending_updates: false,
      });
      return new Response(JSON.stringify({ webhookUrl, telegram: res }, null, 2), {
        headers: { "Content-Type": "application/json" },
      });
    }

    if (url.pathname === "/webhook" && request.method === "POST") {
      if (env.WEBHOOK_SECRET) {
        const hdr = request.headers.get("X-Telegram-Bot-Api-Secret-Token") || "";
        if (!timingSafeEqual(hdr, env.WEBHOOK_SECRET)) {
          return new Response("Forbidden", { status: 403 });
        }
      }
      const update = await request.json().catch(() => null);
      if (update) {
        ctx.waitUntil(handleUpdate(env, update));
      }
      return new Response("ok", { status: 200 });
    }

    return new Response("Not Found", { status: 404 });
  },
};
