# Google sign-in + multi-device sync: setup

Sign-in and sync are already built in. You only need Google credentials and a place to run the server.
Anyone who signs in with the same Google account sees the same data on every phone/laptop.

## 1. Create Google credentials (5 minutes, free)
1. Open https://console.cloud.google.com and create a project.
2. APIs & Services > OAuth consent screen: choose External, fill app name and your email, save.
   (While in "Testing", add your own Google address under Test users. Click Publish app to let anyone sign in.)
3. APIs & Services > Credentials > Create credentials > OAuth client ID > Web application.
4. Authorised redirect URI (exactly): `https://YOUR-DOMAIN/auth/google/callback`
   For testing on your computer also add `http://127.0.0.1:8000/auth/google/callback`.
5. Copy the Client ID and Client secret.

## 2. Run the server somewhere reachable from all your devices
Sync needs the Python server to stay online (your laptop alone is not enough for phone sync).
Any host that runs Python works (Render, Railway, Fly.io, a VPS, etc). No packages to install.

```bash
cp .env.example .env     # fill in the values
./start.sh
```
Set the same values as environment variables on a hosting service. Point `WS_DATA_DIR` at a persistent disk
or your data is wiped on each deploy. HTTPS is required for installing the app and for Google on a real domain.

## 3. Use it
Open your site, tap Continue with Google. Sign in with the same Google account on another device and your
to-dos, notes, documents, gym and nutrition data appear there. Changes sync within seconds.

## Notes
- Each Google account has its own private data file under `WS_DATA_DIR/users/`.
- Do not open `index.html` directly from a file: it must be loaded through the server.
- Keep the client secret private. Do not put it in `index.html`.
