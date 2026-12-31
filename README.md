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

## YouTube + NotebookLM Daily 9:00 AM News & Update Packs (`youtube_news_pack.py`)
- **Daily 9:00 AM IST Bulletin:** Collects all **previous day's (IST)** Calicut University news across major Kerala outlets (Manorama, Mathrubhumi, Asianet News, MediaOne, News18, DoolNews, Kerala Kaumudi, TOI, etc.) + official UoC portals into **one single long-form Explainer pack** (skips if nothing appeared yesterday).
- **Same-day Updates:** Packages new official updates into **long-form landscape Explainer video packs** (never Shorts) and sends `notebooklm_source.md`, `notebooklm_prompt.txt`, and `youtube_pack.md` directly to your personal Telegram DM (`TELEGRAM_CHAT_ID`).
- **Monetization & Thumbnails:** Enable Monetization (and Mid-roll ads for 8:00+ min videos) inside YouTube Studio after uploading. Share your preferred 16:9 thumbnail reference models to add automated `1280×720` PNG thumbnail generation.


