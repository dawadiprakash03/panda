# My Workspace App (Python + OAuth Portal)

## Contents
- `index.html`: Workspace UI (To-do, Documents, Notes, Social with 5 app panels).
- `sw.js`: Service worker (`workspace-home-v41`): offline copy of the page; never caches `/api` or sign-in.
- `workspace_app.py`: Python backend. Saves each account's data on the server (`users/*.json`, or `workspace_data.json` when no sign-in is needed) and syncs it to every device (`POST /api/sync`).
- `auth_portal.py`: Google & Facebook OAuth 2.0 and phone-number (SMS code) login portal (`/login`, `/auth/google`, `/auth/facebook`, `/auth/phone/send`, `/auth/phone/verify`, `/auth/logout`, `/auth/me`).

## Phone number (SMS code) sign-in
See `SETUP_PHONE.md`. Test it for free on your own computer with `WS_SMS_DEV=1 python3 auth_portal.py`.

## Google sign-in + sync
See `SETUP_GOOGLE.md` for the step-by-step guide. Short version: add your Google credentials to `.env` (copy `.env.example`) and run `./start.sh` on a host your devices can reach.

## Quick Start
1. Set environment variables (for live OAuth):
   - `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`
   - `FACEBOOK_APP_ID`, `FACEBOOK_APP_SECRET`
   - `WS_AUTH_SECRET` (optional)
2. Run:
   ```bash
   python auth_portal.py
   ```
3. Open `http://127.0.0.1:8000/login`.

## How sync works
- Every change you make is saved in the browser at once and sent to the server about a second later.
- Every open page (website tab, installed app, another phone) asks the server for newer data every 8 seconds and whenever it comes back into view, so all of them show the same data.
- Data is stored per signed-in account on the server, so it is still there after you sign out and sign in again, on any device.
- Offline? Changes are kept on the device and sent when the connection returns.
- If two devices change the same list at the very same moment, nothing is dropped: the items from both are kept.
- Sign-in is required automatically once Google, Facebook or phone login is configured (or set `WS_REQUIRE_LOGIN=1`). Without it, everyone who opens the link shares one data set, so only use that on a private address.

## Hosting settings (environment variables)
- `WS_PUBLIC_URL` – the site's public address, e.g. `https://my-workspace.example.com` (used for the OAuth redirect URLs and secure cookies).
- `WS_DATA_DIR` – folder for saved data. **Point this at a persistent disk**, otherwise many hosts wipe it on every deploy.
- `PORT` / `WS_PORT`, `WS_HOST` – where to listen (a host-provided `PORT` makes it listen on all interfaces).
- `WS_AUTH_SECRET` – optional; if unset a secret is generated once and kept in the data folder.

## Added in this version
- **Notes**: optional due date, a Done button in the ⋯ menu, and reminders. On the due day the note's title is added to the to-do list (list "From notes") and a notification is shown (tap "Turn on reminders" once). Notifications appear while the app or site is open.
- **To-do**: each category (College, Job, Freelance, Business, From notes) has its own colour; finished tasks are dimmed brown instead of struck through; "Show completed" is a switch.
- **Health**: Nutrients page (Carbs, Protein, Fats, Junk, Tea) with food + grams; gym calendar shows one month at a time on phones; progress-photo date uses the site's own calendar.
- **Future plans** (side menu): Gym, Agro Farm, Mart — blank pages that save and sync.
- **Social**: WhatsApp panel with a WhatsApp Web login button; "Time used" panel (kept per device).

## Theme
- The whole app (Home, To-do, Documents, Notes, Gym, Nutrients, Future plans, Social) now uses one cream paper theme with `background.jpg` as the page background. The old black/gold Gym theme and green Nutrients theme were removed.

## Google sign-in
The code is already there. To turn it on, create an OAuth client at https://console.cloud.google.com (APIs & Services > Credentials > OAuth client ID, type Web), add `<WS_PUBLIC_URL>/auth/google/callback` as a redirect URI, then set `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` and `WS_PUBLIC_URL`, and run `python auth_portal.py`.

## v38 changes
- **Nutrients**: aligned Food / Amount rows on phones, smaller header card, a single bubble animation, same on every group.
- **Tabs**: sliding glass highlight on Gym, To-do, Documents and the Strength chart options.
- **To-do > View**: "From notes" is now "Notes"; month calendar with task counts, tap a day to see or add its tasks; list grouped by day.
- **Gym**: picture sits at the back and the page slides over it; progress entries have Weight (kg) with a weight graph and How I feel (1 Excellent to 5 Poor); new Weekly report tab (day by day) with a Strength chart for Bench, Deadlifts and Squats.

## Mobile performance (v39)
- Removed the full-page background blur and popup-backdrop blurs on phones (largest GPU cost).
- Removed card shadows, hover-lift effects and permanent `will-change` layers on touch devices; tab change is a short fade.
- Gym hero parallax now runs only on mouse devices; phones get a static hero (no per-scroll style recalculation).
- Home/usage refresh no longer rewrites the DOM when nothing changed; clock pauses when the tab is hidden; server poll is every 8 s.
- Google Fonts load without blocking first paint; scan/progress photos decode lazily.
- Server gzips the page (about 220 KB to 66 KB) and lets phones cache images for a week.
