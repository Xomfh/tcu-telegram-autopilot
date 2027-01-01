# Troll Calicut University (TCU) — Grouped Digest Autopilot

Monitors **all major official University of Calicut portals** every 15 minutes (via `cron-job.org` + lightweight `--check-only` pre-check), **batches all new updates found in the same run** into at most **3 clean 1080×1440 TCU digest posters** (**UG**, **PG / Entrance**, and **General**), and posts them automatically to:
- **Telegram Channels** with smart routing:
  - **UG updates** → `@Troll_Calicut_University`
  - **PG / Entrance updates** → `@UG_PG_Entrance_Assistance_TCU`
  - **General / Common updates** → **Both** channels
  - Personal DM (`TELEGRAM_CHAT_ID`) receives all digests
- **Instagram Business / Creator Page** (with optional Collaborator invite `@tcu_backup`, photo user tagging & `@mention` `@troll_calicut_university`, retries, and safe fallbacks)
- **WhatsApp Business Cloud API** (optional, individual phone number only)

If only **1** new update appears in a group, it renders the classic **single-update TCU poster**; if **2+** appear, it renders a clean numbered **TCU Digest Poster** so your channels and Instagram stay clutter-free!

## Automated Student Replies (`auto_reply.py` + `reply_engine.py`)
Runs every 15 minutes right after the update check (even when there are no new CU portal updates):
- **Instagram Comments**, **Instagram DMs** (24h window), and **Telegram** (bot DMs + question messages in groups).
- Shares the **Study Material & WhatsApp groups** Linktree (`https://linktr.ee/troll_calicut_university`) with *"ഒന്നിലധികം group-ൽ join ചെയ്യരുത്!"*.
- Automatically searches the **TCU YouTube Channel** (`https://www.youtube.com/@trollcalicutuniversity`, free RSS feed) and attaches matching video links when a student asks about a covered topic (e.g., 1st/3rd/5th sem result, BEd/LLB result, private registration, Toppers Award, FYUGP exit diploma/certificate).
- Optional free AI replies: add a **`GEMINI_API_KEY`** secret in GitHub Actions to answer custom doubts using Gemini.
- **Required Meta System User permissions** for Instagram auto-replies (in addition to posting permissions):
  - `instagram_manage_comments` (for IG comments)
  - `instagram_manage_messages` + `pages_messaging` (for IG DMs)
  - Telegram auto-replies work immediately with the existing `TELEGRAM_BOT_TOKEN`.

## YouTube + NotebookLM Daily 9:00 AM News & Update Videos
- **Daily 9:00 AM IST Bulletin (`youtube_news_pack.py`):** Collects all **previous day's (IST)** Calicut University news across major Kerala outlets (Manorama, Mathrubhumi, Asianet News, MediaOne, News18, DoolNews, Kerala Kaumudi, TOI, etc.) + official UoC portals into **one single long-form 16:9 Explainer** (skips if nothing appeared yesterday).
- **Same-day Updates:** Packages new official updates into **long-form 16:9 videos** (never Shorts) and sends the **playable MP4 (`sendVideo`) + `1280×720` PNG thumbnail (`render_yt_thumbnail.py`) + `notebooklm_source.md`, `notebooklm_prompt.txt`, and `youtube_pack.md`** straight to your personal Telegram DM (`TELEGRAM_CHAT_ID`).
- **Real Google NotebookLM Whiteboard Videos (`notebooklm_video.py`):** Powered by [`teng-lin/notebooklm-py`](https://github.com/teng-lin/notebooklm-py) (`--format explainer --style whiteboard --language ml --wait`). Set the **`NOTEBOOKLM_AUTH_JSON`** GitHub Secret (from `notebooklm login` or `notebooklm login --browser-cookies chrome` on your own PC — dedicated Google account recommended; never share cookies in chat!).
- **Automatic Fallback Video (`make_yt_video.py`):** If `NOTEBOOKLM_AUTH_JSON` is not set or expires, automatically renders a `1280×720` MP4 using warm female Malayalam voice (`ml-IN-SobhanaNeural`) + phonetic normalizer — or **Gemini 2.5 Flash TTS (`Aoede`)** if **`GEMINI_API_KEY`** is added.
- **Optional YouTube Auto-Upload (`upload_youtube.py`):** Add `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, and `YT_REFRESH_TOKEN` (the short `1//...` refresh token, not a URL/access token) to upload automatically with custom thumbnail + AI disclosure (`containsSyntheticMedia: true`). Default privacy is `private` so you can turn on **Monetization** in YouTube Studio before publishing (YouTube API does not expose monetization toggles for standard channels).
