# Troll Calicut University (TCU) — All-Updates Telegram Autopilot

Automatically monitors **all major official University of Calicut portals** 3 times every day (**9:00 AM, 1:30 PM & 6:00 PM IST**), renders an authentic **1080×1440 TCU poster** matching your exact white/red/yellow/CU-gate template, and sends each update to your **Telegram** with a ready-to-copy Malayalam Instagram caption, hashtags, and direct PDF/page link.

## Covered Official Sources
1. **Exam Results & Revaluation / Scrutiny** — `results.uoc.ac.in`
2. **Pareeksha Bhavan Notifications** — `pareekshabhavan.uoc.ac.in/?page=notifications`
   - Automatically detects and **prioritizes Exam Postponements, Cancellations, Revised Notifications & Re-Examinations**!
3. **Examination Time Tables** — `pareekshabhavan.uoc.ac.in/?page=timetable`
4. **University General News & Announcements** — `www.uoc.ac.in/index.php/see-all-news`

Duplicate notices appearing across multiple portals are filtered automatically via `state/seen.json`.

## Setup on GitHub (5 Minutes, Free)

1. **Create a Telegram Bot** (`@BotFather` → `/newbot`) → copy `TELEGRAM_BOT_TOKEN`.
2. Send a message to your bot (or make it **Admin** of your Telegram channel) → get `TELEGRAM_CHAT_ID`.
3. Upload all files in this folder (including `assets/` and `.github/workflows/tcu_telegram_autopilot.yml`) to your GitHub repo.
4. Go to **Settings → Secrets and variables → Actions → New repository secret**:
   - `TELEGRAM_BOT_TOKEN`
   - `TELEGRAM_CHAT_ID`
5. Go to **Actions → TCU Telegram Autopilot → Run workflow** (`force_latest: true`) to receive the latest poster from each category immediately!
