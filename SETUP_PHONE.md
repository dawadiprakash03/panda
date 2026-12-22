# Phone number (SMS code) sign-in

People type their phone number, receive a code by SMS, type it in, and are signed in.
Their data is saved on the server under that number, so it follows them to every device.

How it works in this project:
- `auth_portal.py` adds `POST /auth/phone/send` and `POST /auth/phone/verify`, and a phone form on `/login`.
- Twilio Verify creates, sends and checks the code (this server never stores codes in this mode).
- Built-in protection: max 3 codes per number per 10 min, max 10 per IP per hour, max 6 wrong
  codes per number per 10 min. Codes expire (Twilio decides how soon, normally 10 minutes).
- The session cookie works exactly like the Google one (30 days).

## 1. Try it on your own computer (no SMS, free)
    WS_SMS_DEV=1 python3 auth_portal.py
Open http://127.0.0.1:8000/login, enter any number like +977 98XXXXXXXX, press "Send code".
The 6-digit code is printed in the terminal window. Type it in. (Never use WS_SMS_DEV=1 on a public server.)

## 2. Real SMS with Twilio Verify
1. Create an account at twilio.com. (Trial accounts can only text numbers you have verified in the Twilio console,
   and trial messages carry a Twilio note. Upgrade the account to text anyone.)
2. Console > Verify > Services > Create new. Name it e.g. "Panda". Copy the Service SID (starts with VA).
3. From the console home page copy your Account SID (starts with AC) and Auth Token.
4. Check Twilio's pricing and country list for the countries your users are in (including Nepal).
   Verify is charged per verification, so look at the current price before you launch.
5. Put the three values in `.env` (copy `.env.example`):
       TWILIO_ACCOUNT_SID=AC...
       TWILIO_AUTH_TOKEN=...
       TWILIO_VERIFY_SID=VA...
   Keep `.env` private. Never upload it to GitHub.
6. `./start.sh` and open /login.

Prefer a different SMS company (for example a local one)? Only `send_login_code()` and
`check_login_code()` in auth_portal.py talk to the provider. Replace those two functions
(you would have to create and check the codes yourself, as the WS_SMS_DEV mode does).

## 3. It must be hosted to work from your phone
The server has to be reachable from the internet over https, with a persistent folder for WS_DATA_DIR.
Render, Railway, Fly.io or a small VPS all work. Set these settings there:
    WS_PUBLIC_URL=https://your-address
    WS_DATA_DIR=/path/to/persistent/disk
    TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_VERIFY_SID
    PORT is normally set by the host.
Start command: `python3 auth_portal.py`

## Notes
- Phone numbers are the account name: the same number on two phones means the same data.
  Anyone who can receive that number's SMS can sign in as it (SIM-swap risk exists, as with any SMS login).
- The saved data stays in `users/` inside WS_DATA_DIR, named by a hash of the account, not the number.
- Google/Facebook login keeps working next to phone login if you configure them too.
