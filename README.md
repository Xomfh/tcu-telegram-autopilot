# Troll Calicut University (TCU) — All-Updates Telegram, Instagram & WhatsApp Autopilot

Automatically monitors **all major official University of Calicut portals** every **15 minutes** (using a fast pre-check so Chromium only installs when a new update appears), renders an authentic **1080×1440 TCU poster**, and sends each update to:
- **Telegram** (personal chat **or** channel — add bot as Admin!)
- **Instagram Business / Creator Page** (optional, with optional **Collaborator** invite & automatic fallback!)
- **WhatsApp Business Cloud API** (optional, individual phone number only)

## Covered Official Sources
1. **Exam Results & Revaluation / Scrutiny** — `results.uoc.ac.in`
2. **Pareeksha Bhavan Notifications** — `pareekshabhavan.uoc.ac.in/?page=notifications` (prioritizes **Postponements, Cancellations, Revised Notifications & Re-Exams**)
3. **Examination Time Tables** — `pareekshabhavan.uoc.ac.in/?page=timetable`
4. **University General News & Announcements** — `www.uoc.ac.in/index.php/see-all-news`

## GitHub Secrets Setup

Go to **Settings → Secrets and variables → Actions → New repository secret**:

### Telegram (Active)
- `TELEGRAM_BOT_TOKEN`
- `TELEGRAM_CHAT_ID` *(For a **Telegram Channel**, add `@trolltcu_news_bot` as **Admin** with Post Messages permission, then use `@channelusername` for public channels or the `-100...` ID from `@userinfobot` for private channels.)*

### Instagram Auto-Post (Optional)
- `INSTAGRAM_ACCESS_TOKEN` — Long-lived Meta User/System User token with `instagram_basic`, `instagram_content_publish`, `pages_show_list`
- `INSTAGRAM_USER_ID` — Numeric Instagram Business/Creator Account ID
- `INSTAGRAM_COLLABORATOR` *(Optional)* — Collaborator Instagram username(s) without `@` (comma-separated, max 3). Leave empty to post **without** collab. If Meta rejects the collab invite, the script automatically retries and posts **without** collab!

> Public repo hosting: Rendered JPEGs are committed to `published_images/` before calling Instagram Graph API so `raw.githubusercontent.com` serves them free over HTTPS.

### WhatsApp Business Cloud API (Optional)
- `WHATSAPP_ACCESS_TOKEN`
- `WHATSAPP_PHONE_NUMBER_ID`
- `WHATSAPP_TO` (digits only with country code, e.g. `919876543210`)
