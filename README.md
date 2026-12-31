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
