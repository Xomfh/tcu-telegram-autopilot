# Troll Calicut University (TCU) — All-Updates Telegram & WhatsApp Autopilot

Automatically monitors **all major official University of Calicut portals** 3 times every day (**9:00 AM, 1:30 PM & 6:00 PM IST**), renders an authentic **1080×1440 TCU poster**, and sends each update to your **Telegram** (and optionally **WhatsApp Business Cloud API**) with a ready-to-copy Malayalam Instagram caption, hashtags, and direct PDF/page link.

## Covered Official Sources
1. **Exam Results & Revaluation / Scrutiny** — `results.uoc.ac.in`
2. **Pareeksha Bhavan Notifications** — `pareekshabhavan.uoc.ac.in/?page=notifications`
   - Automatically detects and **prioritizes Exam Postponements, Cancellations, Revised Notifications & Re-Examinations**!
3. **Examination Time Tables** — `pareekshabhavan.uoc.ac.in/?page=timetable`
4. **University General News & Announcements** — `www.uoc.ac.in/index.php/see-all-news`

Duplicate notices across portals are filtered automatically via `state/seen.json`.

## GitHub Secrets Setup

Go to **Settings → Secrets and variables → Actions → New repository secret**:

### Telegram (Active)
- `TELEGRAM_BOT_TOKEN` — Token from `@BotFather`
- `TELEGRAM_CHAT_ID` — Your chat or channel ID (start your bot or add it as channel Admin first)

### WhatsApp Business Cloud API (Optional)
If all three secrets below are added, posters are also sent via the official Meta WhatsApp Cloud API (if omitted, WhatsApp is skipped automatically):
- `WHATSAPP_ACCESS_TOKEN` — Permanent System User or temporary Cloud API access token from `developers.facebook.com`
- `WHATSAPP_PHONE_NUMBER_ID` — Phone Number ID from **Meta App → WhatsApp → API Setup**
- `WHATSAPP_TO` — Recipient phone number with country code, digits only (e.g. `919876543210`)

> **WhatsApp Caveats:** Meta's official Cloud API delivers images only to individual phone numbers (not WhatsApp Channels or Groups), and free-form image messages require an active 24-hour conversation window (send a message to your WhatsApp Business number first).
