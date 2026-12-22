"""Google, Facebook and phone-number (SMS code) login portal for Workspace App."""

from __future__ import annotations

import base64
import hashlib
import hmac
import html
import http.cookies
import json
import os
import re
import secrets
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from workspace_app import DATA_DIR, WorkspaceHandler, run_server

APP_DIR = Path(__file__).resolve().parent
SESSION_COOKIE = "ws_session"
SESSION_TTL = 86400 * 30  # stay signed in for 30 days

# Public address of the site, e.g. https://my-workspace.example.com (used for the OAuth redirect URLs)
PUBLIC_URL = os.environ.get("WS_PUBLIC_URL", "http://127.0.0.1:8000").rstrip("/")
COOKIE_SECURE = PUBLIC_URL.startswith("https://") or os.environ.get("WS_COOKIE_SECURE") == "1"


def _load_auth_secret() -> str:
    """Use WS_AUTH_SECRET if set, otherwise create one once and keep it, so logins survive a restart."""
    env = os.environ.get("WS_AUTH_SECRET")
    if env:
        return env
    secret_file = DATA_DIR / ".auth_secret"
    try:
        value = secret_file.read_text(encoding="utf-8").strip()
        if value:
            return value
    except OSError:
        pass
    value = secrets.token_hex(32)
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        secret_file.write_text(value, encoding="utf-8")
        secret_file.chmod(0o600)
    except OSError:
        pass
    return value


AUTH_SECRET = _load_auth_secret()

GOOGLE_CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID", "")
GOOGLE_CLIENT_SECRET = os.environ.get("GOOGLE_CLIENT_SECRET", "")
GOOGLE_REDIRECT_URI = os.environ.get("GOOGLE_REDIRECT_URI", PUBLIC_URL + "/auth/google/callback")

FACEBOOK_APP_ID = os.environ.get("FACEBOOK_APP_ID", "")
FACEBOOK_APP_SECRET = os.environ.get("FACEBOOK_APP_SECRET", "")
FACEBOOK_REDIRECT_URI = os.environ.get("FACEBOOK_REDIRECT_URI", PUBLIC_URL + "/auth/facebook/callback")

# --- phone number (SMS code) login -------------------------------------------
# Real SMS: Twilio Verify (sends and checks the code for you). See SETUP_PHONE.md.
TWILIO_ACCOUNT_SID = os.environ.get("TWILIO_ACCOUNT_SID", "")
TWILIO_AUTH_TOKEN = os.environ.get("TWILIO_AUTH_TOKEN", "")
TWILIO_VERIFY_SID = os.environ.get("TWILIO_VERIFY_SID", "")
TWILIO_VERIFY_BASE = os.environ.get("TWILIO_VERIFY_BASE", "https://verify.twilio.com/v2").rstrip("/")
# Testing only: no SMS is sent, the code is printed in the server log instead.
SMS_DEV = os.environ.get("WS_SMS_DEV") == "1"
DEFAULT_CC = os.environ.get("WS_DEFAULT_CC", "+977")

_PHONE_RE = re.compile(r"^\+[1-9]\d{7,14}$")
_DEV_CODES: dict[str, list[Any]] = {}      # phone -> [sha256(code), expires, attempts_left]
_SEND_LOG: dict[str, list[float]] = {}     # "phone:+..." / "ip:..." -> send times
_VERIFY_FAILS: dict[str, list[float]] = {} # phone -> failed attempt times
_PHONE_LOCK = threading.Lock()
SEND_LIMIT_PHONE = (3, 600)    # 3 codes per phone per 10 minutes
SEND_LIMIT_IP = (10, 3600)     # 10 codes per IP per hour
VERIFY_LIMIT = (6, 600)        # 6 wrong codes per phone per 10 minutes


class SmsError(Exception):
    """Raised with a message that is safe to show to the person signing in."""


def phone_login_ready() -> bool:
    return SMS_DEV or bool(TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN and TWILIO_VERIFY_SID)


def normalize_phone(raw: Any) -> str | None:
    """'+977 98-1234 5678' -> '+9779812345678'. Returns None unless it looks like an international number."""
    text = re.sub(r"[\s().-]", "", str(raw or ""))
    return text if _PHONE_RE.match(text) else None


def mask_phone(phone: str) -> str:
    return phone[:4] + "\u2022" * max(0, len(phone) - 6) + phone[-2:]


def _allow(bucket: dict[str, list[float]], key: str, limit: tuple[int, int], record: bool) -> bool:
    max_n, window = limit
    now = time.time()
    with _PHONE_LOCK:
        recent = [t for t in bucket.get(key, []) if now - t < window]
        if len(recent) >= max_n:
            bucket[key] = recent
            return False
        if record:
            recent.append(now)
        bucket[key] = recent
        if len(bucket) > 5000:  # keep memory bounded
            for k in [k for k, v in bucket.items() if not v or now - v[-1] > window]:
                bucket.pop(k, None)
    return True


def _twilio_post(path: str, data: dict[str, str]) -> dict[str, Any]:
    url = f"{TWILIO_VERIFY_BASE}/Services/{TWILIO_VERIFY_SID}/{path}"
    req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode("utf-8"), method="POST")
    token = base64.b64encode(f"{TWILIO_ACCOUNT_SID}:{TWILIO_AUTH_TOKEN}".encode("utf-8")).decode("ascii")
    req.add_header("Authorization", "Basic " + token)
    req.add_header("Content-Type", "application/x-www-form-urlencoded")
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:300]
        print(f"[phone login] Twilio HTTP {exc.code}: {detail}", file=sys.stderr)
        if exc.code == 404 and path.endswith("VerificationCheck"):
            return {"status": "expired"}  # no pending code (expired or already used)
        raise SmsError("Could not send the code. Check the number and try again.") from exc
    except Exception as exc:
        print(f"[phone login] Twilio request failed: {exc}", file=sys.stderr)
        raise SmsError("The SMS service is not reachable right now. Try again in a minute.") from exc


def send_login_code(phone: str) -> None:
    if SMS_DEV:
        code = f"{secrets.randbelow(1_000_000):06d}"
        with _PHONE_LOCK:
            _DEV_CODES[phone] = [hashlib.sha256(code.encode()).hexdigest(), time.time() + 300, 5]
        print(f"[phone login] DEV MODE: code for {phone} is {code}", file=sys.stderr, flush=True)
        return
    _twilio_post("Verifications", {"To": phone, "Channel": "sms"})


def check_login_code(phone: str, code: str) -> bool:
    code = re.sub(r"\s", "", code or "")
    if not re.fullmatch(r"\d{4,10}", code):
        return False
    if SMS_DEV:
        with _PHONE_LOCK:
            entry = _DEV_CODES.get(phone)
            if not entry or entry[1] < time.time() or entry[2] <= 0:
                _DEV_CODES.pop(phone, None)
                return False
            entry[2] -= 1
            ok = hmac.compare_digest(entry[0], hashlib.sha256(code.encode()).hexdigest())
            if ok:
                _DEV_CODES.pop(phone, None)
            return ok
    result = _twilio_post("VerificationCheck", {"To": phone, "Code": code})
    return result.get("status") == "approved"


_OAUTH_STATES: dict[str, float] = {}
_STATE_LOCK = threading.Lock()


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _b64url_decode(token: str) -> bytes:
    pad = "=" * (-len(token) % 4)
    return base64.urlsafe_b64decode((token + pad).encode("ascii"))


def sign_session(user: dict[str, Any], ttl_seconds: int = SESSION_TTL) -> str:
    payload = {
        "user": user,
        "exp": int(time.time()) + ttl_seconds,
    }
    body = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    sig = hmac.new(AUTH_SECRET.encode("utf-8"), body.encode("utf-8"), hashlib.sha256).digest()
    return f"{body}.{_b64url_encode(sig)}"


def verify_session(token: str | None) -> dict[str, Any] | None:
    if not token or "." not in token:
        return None
    body, sig = token.split(".", 1)
    expected = hmac.new(AUTH_SECRET.encode("utf-8"), body.encode("utf-8"), hashlib.sha256).digest()
    try:
        actual = _b64url_decode(sig)
    except Exception:
        return None
    if not hmac.compare_digest(expected, actual):
        return None
    try:
        payload = json.loads(_b64url_decode(body).decode("utf-8"))
    except Exception:
        return None
    if int(payload.get("exp", 0)) < int(time.time()):
        return None
    user = payload.get("user")
    return user if isinstance(user, dict) else None


def _issue_state() -> str:
    now = time.time()
    with _STATE_LOCK:
        for k, exp in list(_OAUTH_STATES.items()):
            if exp < now:
                _OAUTH_STATES.pop(k, None)
        state = secrets.token_urlsafe(24)
        _OAUTH_STATES[state] = now + 600
    return state


def _consume_state(state: str | None) -> bool:
    if not state:
        return False
    with _STATE_LOCK:
        exp = _OAUTH_STATES.pop(state, None)
    return exp is not None and exp >= time.time()


def _http_post_form(url: str, data: dict[str, str]) -> dict[str, Any]:
    encoded = urllib.parse.urlencode(data).encode("utf-8")
    req = urllib.request.Request(url, data=encoded, method="POST")
    req.add_header("Content-Type", "application/x-www-form-urlencoded")
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _http_get_json(url: str, headers: dict[str, str] | None = None) -> dict[str, Any]:
    req = urllib.request.Request(url, method="GET")
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def build_google_auth_url(state: str) -> str:
    params = {
        "client_id": GOOGLE_CLIENT_ID,
        "redirect_uri": GOOGLE_REDIRECT_URI,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "access_type": "online",
        "prompt": "select_account",
    }
    return "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode(params)


def build_facebook_auth_url(state: str) -> str:
    params = {
        "client_id": FACEBOOK_APP_ID,
        "redirect_uri": FACEBOOK_REDIRECT_URI,
        "response_type": "code",
        "scope": "public_profile,email",
        "state": state,
    }
    return "https://www.facebook.com/v21.0/dialog/oauth?" + urllib.parse.urlencode(params)


def auth_required() -> bool:
    """Sign-in is enforced as soon as Google, Facebook or phone login is configured (or WS_REQUIRE_LOGIN=1)."""
    return bool(
        os.environ.get("WS_REQUIRE_LOGIN") == "1"
        or (GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET)
        or (FACEBOOK_APP_ID and FACEBOOK_APP_SECRET)
        or phone_login_ready()
    )


PHONE_BLOCK_HTML = """
<style>
  .or { margin:20px 0 12px; color:var(--mut); font-size:.85rem; display:flex; align-items:center; gap:10px; }
  .or::before, .or::after { content:""; flex:1; height:1px; background:var(--bd); }
  .phone form { display:flex; flex-direction:column; gap:10px; text-align:left; }
  .phone .row { display:flex; gap:8px; }
  .phone input { width:100%; padding:12px 14px; border-radius:12px; border:1px solid #d4c3ae; background:#fffdf9; color:var(--tx); font:1rem system-ui,sans-serif; }
  .phone input#phCc { width:92px; flex:none; text-align:center; }
  .phone input#phCode { letter-spacing:.35em; text-align:center; font-size:1.25rem; }
  .phone input:focus { outline:2px solid var(--ac); outline-offset:1px; }
  .phone .linkbtn { background:none; border:0; color:var(--ac); text-decoration:underline; cursor:pointer; font:.88rem system-ui,sans-serif; padding:4px; align-self:center; }
  .phone .msg { min-height:1.3em; margin-top:10px; font-size:.88rem; color:var(--mut); }
  .phone .msg.bad { color:var(--bad); }
  .phone button.btn:disabled { opacity:.6; cursor:default; transform:none; box-shadow:none; }
</style>
<div class="or">or use your phone number</div>
<div class="phone">
  <form id="phSend" autocomplete="on">
    <div class="row">
      <input id="phCc" value="__CC__" inputmode="tel" aria-label="Country code" autocomplete="tel-country-code">
      <input id="phNum" type="tel" inputmode="tel" placeholder="Phone number" aria-label="Phone number" autocomplete="tel-national" required>
    </div>
    <button class="btn primary" type="submit" id="phSendBtn">Send code by SMS</button>
  </form>
  <form id="phVerify" hidden>
    <input id="phCode" inputmode="numeric" maxlength="10" placeholder="Code" aria-label="SMS code" autocomplete="one-time-code" required>
    <button class="btn primary" type="submit" id="phVerifyBtn">Verify and sign in</button>
    <button class="linkbtn" type="button" id="phBack">Use a different number</button>
  </form>
  <div class="msg" id="phMsg" role="status" aria-live="polite"></div>
</div>
<script>
(function(){
  var $ = function(i){ return document.getElementById(i); }, phone = '';
  function msg(t, bad){ var m = $('phMsg'); m.textContent = t || ''; m.className = 'msg' + (bad ? ' bad' : ''); }
  function post(url, body){
    return fetch(url, {method:'POST', headers:{'Content-Type':'application/json'}, credentials:'same-origin', body:JSON.stringify(body)})
      .then(function(r){ return r.json().then(function(j){ j.status = r.status; return j; }, function(){ return {error:'Unexpected reply from the server.', status:r.status}; }); });
  }
  function busy(btn, on){ btn.disabled = on; }
  $('phSend').addEventListener('submit', function(e){
    e.preventDefault();
    var cc = $('phCc').value.trim(); if (cc && cc.charAt(0) !== '+') cc = '+' + cc;
    var num = $('phNum').value.replace(/[^0-9]/g, '').replace(/^0+/, '');
    phone = cc + num; msg('Sending...'); busy($('phSendBtn'), true);
    post('/auth/phone/send', {phone: phone}).then(function(j){
      busy($('phSendBtn'), false);
      if (j.ok) { $('phSend').hidden = true; $('phVerify').hidden = false; $('phCode').value = ''; $('phCode').focus(); msg('We sent a code to ' + (j.masked || phone) + '. It expires in a few minutes.'); }
      else { msg(j.error || 'Could not send the code.', true); }
    }).catch(function(){ busy($('phSendBtn'), false); msg('No connection. Check your internet and try again.', true); });
  });
  $('phVerify').addEventListener('submit', function(e){
    e.preventDefault(); msg('Checking...'); busy($('phVerifyBtn'), true);
    post('/auth/phone/verify', {phone: phone, code: $('phCode').value}).then(function(j){
      if (j.ok) { msg('Signed in.'); location.href = '/'; }
      else { busy($('phVerifyBtn'), false); msg(j.error || 'That code did not work.', true); }
    }).catch(function(){ busy($('phVerifyBtn'), false); msg('No connection. Check your internet and try again.', true); });
  });
  $('phBack').addEventListener('click', function(){ $('phVerify').hidden = true; $('phSend').hidden = false; msg(''); $('phNum').focus(); });
})();
</script>
"""


def render_login_portal_html(user: dict[str, Any] | None = None, error: str | None = None) -> str:
    google_ready = bool(GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET)
    fb_ready = bool(FACEBOOK_APP_ID and FACEBOOK_APP_SECRET)
    err_html = f'<div class="err">{html.escape(error)}</div>' if error else ""
    if user:
        status_html = f"""
        <div class="signed-in">
          <p>Signed in via <strong>{html.escape(str(user.get("provider", "")))}</strong> as <strong>{html.escape(str(user.get("name") or user.get("email") or "User"))}</strong></p>
          <div class="actions">
            <a class="btn primary" href="/">Open Workspace</a>
            <form method="post" action="/auth/logout" style="display:inline" onsubmit="try{{['ws_tasks','ws_docs','ws_notes','ws_social_v2','ws_social','ws_gym_v1','ws_plans_v1','ws_sync_meta'].forEach(function(k){{localStorage.removeItem(k)}})}}catch(e){{}}">
              <button class="btn ghost" type="submit">Sign out</button>
            </form>
          </div>
        </div>
        """
    else:
        status_html = ""
    cfg_note = ""
    if not google_ready and not phone_login_ready() and not fb_ready:
        cfg_note = '<p class="hint">Google sign-in is not set up on this server yet. Set <b>GOOGLE_CLIENT_ID</b>, <b>GOOGLE_CLIENT_SECRET</b> and <b>WS_PUBLIC_URL</b>, then restart (see SETUP_GOOGLE.md).</p>'
    google_btn = '<a class="btn google" href="/auth/google"><svg width="18" height="18" viewBox="0 0 48 48" aria-hidden="true"><path fill="#EA4335" d="M24 9.5c3.5 0 6.6 1.2 9.1 3.6l6.8-6.8C35.8 2.4 30.3 0 24 0 14.6 0 6.5 5.4 2.6 13.2l7.9 6.1C12.4 13.6 17.7 9.5 24 9.5z"/><path fill="#4285F4" d="M46.5 24.5c0-1.6-.1-3.1-.4-4.5H24v9h12.7c-.6 3-2.3 5.5-4.8 7.2l7.5 5.8c4.4-4.1 7.1-10.1 7.1-17.5z"/><path fill="#FBBC05" d="M10.5 28.7A14.5 14.5 0 0 1 9.5 24c0-1.6.3-3.2.8-4.7l-7.9-6.1A24 24 0 0 0 0 24c0 3.9.9 7.5 2.6 10.8l7.9-6.1z"/><path fill="#34A853" d="M24 48c6.5 0 11.9-2.1 15.9-5.8l-7.5-5.8c-2.1 1.4-4.8 2.3-8.4 2.3-6.3 0-11.6-4.1-13.5-9.8l-7.9 6.1C6.5 42.6 14.6 48 24 48z"/></svg>Continue with Google</a>'
    fb_btn = '<a class="btn facebook" href="/auth/facebook">Continue with Facebook</a>' if fb_ready else ""
    phone_ready = phone_login_ready()
    phone_html = PHONE_BLOCK_HTML.replace("__CC__", html.escape(DEFAULT_CC)) if phone_ready else ""
    google_shown = google_btn if (google_ready or not phone_ready) else ""
    phone_section = phone_html
    if phone_ready and not (google_ready or fb_ready):
        phone_section = phone_html.replace('<div class="or">or use your phone number</div>', "")
    if phone_ready and SMS_DEV:
        cfg_note += '<p class="hint">Test mode: no SMS is sent, the code appears in the server log.</p>'

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Sign in — Workspace Portal</title>
<style>
  :root {{ --bg:#e5d6c5; --frame:#cdb69d; --sheet:#f5eee3; --card:#fbf7f0; --tx:#392519; --mut:#705b49; --bd:#ddcfbd; --ac:#563622; --bad:#a84432; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; min-height:100vh; display:grid; place-items:center; padding:20px; background:#ece3d7 url(/background.jpg) center/cover fixed no-repeat; color:var(--tx); font:16px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif; }}
  .frame {{ width:100%; max-width:440px; padding:12px; background:rgba(250,244,234,.6); border:2px solid #cdb69d; border-radius:24px; box-shadow:0 18px 46px rgba(57,37,25,.14); }}
  .card {{ background:rgba(255,251,245,.85); border-radius:16px; padding:32px 26px; text-align:center; }}
  h1 {{ margin:0 0 6px; font:700 1.85rem/1.2 Georgia,serif; }}
  p.sub {{ margin:0 0 22px; color:var(--mut); font-size:.95rem; }}
  .providers {{ display:flex; flex-direction:column; gap:12px; }}
  .btn {{ display:flex; align-items:center; justify-content:center; gap:10px; width:100%; padding:12px 18px; border-radius:12px; border:1px solid var(--bd); font:600 .96rem/1 system-ui,sans-serif; text-decoration:none; cursor:pointer; transition:transform .14s ease, box-shadow .14s ease; }}
  .btn:hover {{ transform:translateY(-1px); box-shadow:0 6px 14px rgba(57,37,25,.12); }}
  .btn.google {{ background:#fffdf9; color:var(--tx); border-color:#d4c3ae; }}
  .btn.facebook {{ background:#1877f2; color:#fff; border-color:#1877f2; }}
  .btn.primary {{ background:var(--ac); color:#fffaf3; border-color:var(--ac); }}
  .btn.ghost {{ background:transparent; color:var(--ac); border-color:var(--ac); width:auto; display:inline-flex; }}
  .err {{ margin-bottom:16px; padding:10px 14px; border-radius:10px; background:#fbeae7; color:var(--bad); font-size:.9rem; text-align:left; }}
  .signed-in {{ margin-bottom:20px; padding:14px; border-radius:12px; background:var(--card); border:1px solid var(--bd); text-align:left; }}
  .actions {{ display:flex; gap:10px; margin-top:12px; align-items:center; }}
  .hint {{ margin:18px 0 0; color:var(--mut); font-size:.8rem; line-height:1.45; }}
</style>
</head>
<body>
  <div class="frame">
    <div class="card">
      <h1>Workspace Portal</h1>
      <p class="sub">Sign in to keep your data with you on every device.</p>
      {err_html}
      {status_html}
      <div class="providers">
        {google_shown}
        {fb_btn}
      </div>
      {phone_section}
      {cfg_note}
    </div>
  </div>
</body>
</html>"""


class AuthPortalHandler(WorkspaceHandler):
    def _get_session_user(self) -> dict[str, Any] | None:
        raw_cookie = self.headers.get("Cookie", "")
        if not raw_cookie:
            return None
        cookie = http.cookies.SimpleCookie()
        try:
            cookie.load(raw_cookie)
        except Exception:
            return None
        morsel = cookie.get(SESSION_COOKIE)
        return verify_session(morsel.value if morsel else None)

    # --- hooks used by the workspace handler ------------------------------
    def auth_required(self) -> bool:
        return auth_required()

    def current_user_key(self) -> str | None:
        user = self._get_session_user()
        if user and user.get("provider") and user.get("id"):
            return f"{user['provider']}:{user['id']}"
        return None if auth_required() else "guest"

    def current_user_info(self) -> dict[str, Any] | None:
        user = self._get_session_user()
        if not user:
            return None
        return {k: user.get(k, "") for k in ("provider", "name", "email", "picture")}

    def _send_html(self, status: int, html_str: str, extra_headers: dict[str, str] | None = None) -> None:
        body = html_str.encode("utf-8")
        self._skip_cc = True
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra_headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _cookie(self, value: str, max_age: int) -> str:
        secure = "; Secure" if COOKIE_SECURE or self.headers.get("X-Forwarded-Proto") == "https" else ""
        return f"{SESSION_COOKIE}={value}; HttpOnly; Path=/; SameSite=Lax; Max-Age={max_age}{secure}"

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(parsed.query)

        if parsed.path == "/login":
            user = self._get_session_user()
            err = (qs.get("error") or [None])[0]
            self._send_html(200, render_login_portal_html(user=user, error=err))
            return

        if parsed.path == "/auth/me":
            user = self._get_session_user()
            self._send_json(200 if user else 401, {"authenticated": bool(user), "user": user})
            return

        if parsed.path == "/auth/google":
            if not GOOGLE_CLIENT_ID or not GOOGLE_CLIENT_SECRET:
                self._redirect("/login?error=" + urllib.parse.quote("Google OAuth is not configured."))
                return
            self._redirect(build_google_auth_url(_issue_state()))
            return

        if parsed.path == "/auth/google/callback":
            if not _consume_state((qs.get("state") or [None])[0]):
                self._redirect("/login?error=" + urllib.parse.quote("Invalid or expired OAuth state."))
                return
            code = (qs.get("code") or [None])[0]
            if not code:
                self._redirect("/login?error=" + urllib.parse.quote("Missing Google authorization code."))
                return
            try:
                token_data = _http_post_form(
                    "https://oauth2.googleapis.com/token",
                    {
                        "code": code,
                        "client_id": GOOGLE_CLIENT_ID,
                        "client_secret": GOOGLE_CLIENT_SECRET,
                        "redirect_uri": GOOGLE_REDIRECT_URI,
                        "grant_type": "authorization_code",
                    },
                )
                access_token = token_data.get("access_token", "")
                profile = _http_get_json(
                    "https://openidconnect.googleapis.com/v1/userinfo",
                    {"Authorization": f"Bearer {access_token}"},
                )
                user = {
                    "provider": "google",
                    "id": profile.get("sub", ""),
                    "name": profile.get("name", ""),
                    "email": profile.get("email", ""),
                    "picture": profile.get("picture", ""),
                }
                cookie_val = self._cookie(sign_session(user), SESSION_TTL)
                self._redirect("/", set_cookie=cookie_val)
            except Exception as exc:
                self._redirect("/login?error=" + urllib.parse.quote(f"Google sign-in failed: {exc}"))
            return

        if parsed.path == "/auth/facebook":
            if not FACEBOOK_APP_ID or not FACEBOOK_APP_SECRET:
                self._redirect("/login?error=" + urllib.parse.quote("Facebook OAuth is not configured."))
                return
            self._redirect(build_facebook_auth_url(_issue_state()))
            return

        if parsed.path == "/auth/facebook/callback":
            if not _consume_state((qs.get("state") or [None])[0]):
                self._redirect("/login?error=" + urllib.parse.quote("Invalid or expired OAuth state."))
                return
            code = (qs.get("code") or [None])[0]
            if not code:
                self._redirect("/login?error=" + urllib.parse.quote("Missing Facebook authorization code."))
                return
            try:
                token_url = "https://graph.facebook.com/v21.0/oauth/access_token?" + urllib.parse.urlencode(
                    {
                        "client_id": FACEBOOK_APP_ID,
                        "client_secret": FACEBOOK_APP_SECRET,
                        "redirect_uri": FACEBOOK_REDIRECT_URI,
                        "code": code,
                    }
                )
                token_data = _http_get_json(token_url)
                access_token = token_data.get("access_token", "")
                me_url = "https://graph.facebook.com/me?" + urllib.parse.urlencode(
                    {
                        "fields": "id,name,email,picture.type(large)",
                        "access_token": access_token,
                    }
                )
                profile = _http_get_json(me_url)
                pic_url = ""
                if isinstance(profile.get("picture"), dict):
                    pic_url = (profile["picture"].get("data") or {}).get("url", "")
                user = {
                    "provider": "facebook",
                    "id": profile.get("id", ""),
                    "name": profile.get("name", ""),
                    "email": profile.get("email", ""),
                    "picture": pic_url,
                }
                cookie_val = self._cookie(sign_session(user), SESSION_TTL)
                self._redirect("/", set_cookie=cookie_val)
            except Exception as exc:
                self._redirect("/login?error=" + urllib.parse.quote(f"Facebook sign-in failed: {exc}"))
            return

        super().do_GET()

    def _client_ip(self) -> str:
        # Behind a proxy (Render, Fly, Nginx...) the real address is the last X-Forwarded-For hop it added.
        fwd = self.headers.get("X-Forwarded-For", "")
        if fwd and os.environ.get("WS_TRUST_PROXY", "1") == "1":
            return fwd.split(",")[-1].strip() or self.client_address[0]
        return self.client_address[0]

    def _phone_reply(self, status: int, payload: dict[str, Any], set_cookie: str | None = None) -> None:
        body = json.dumps(payload).encode("utf-8")
        self._skip_cc = True
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if set_cookie:
            self.send_header("Set-Cookie", set_cookie)
        self.end_headers()
        self.wfile.write(body)

    def _handle_phone_post(self, path: str) -> None:
        if not phone_login_ready():
            self._phone_reply(404, {"ok": False, "error": "Phone login is not set up on this server."})
            return
        if self.headers.get("Content-Type", "").split(";")[0].strip().lower() != "application/json":
            self._phone_reply(415, {"ok": False, "error": "Send JSON."})
            return
        try:
            body = self._read_json()
            if not isinstance(body, dict):
                raise ValueError("object expected")
        except Exception:
            self._phone_reply(400, {"ok": False, "error": "Invalid request."})
            return
        phone = normalize_phone(body.get("phone"))
        if not phone:
            self._phone_reply(400, {"ok": False, "error": "Enter the number with its country code, for example +97798XXXXXXXX."})
            return

        if path == "/auth/phone/send":
            ip = self._client_ip()
            if not (_allow(_SEND_LOG, "phone:" + phone, SEND_LIMIT_PHONE, record=False)
                    and _allow(_SEND_LOG, "ip:" + ip, SEND_LIMIT_IP, record=False)):
                self._phone_reply(429, {"ok": False, "error": "Too many codes requested. Please wait a few minutes and try again."})
                return
            _allow(_SEND_LOG, "phone:" + phone, SEND_LIMIT_PHONE, record=True)
            _allow(_SEND_LOG, "ip:" + ip, SEND_LIMIT_IP, record=True)
            try:
                send_login_code(phone)
            except SmsError as exc:
                self._phone_reply(502, {"ok": False, "error": str(exc)})
                return
            self._phone_reply(200, {"ok": True, "masked": mask_phone(phone)})
            return

        # /auth/phone/verify
        if not _allow(_VERIFY_FAILS, phone, VERIFY_LIMIT, record=False):
            self._phone_reply(429, {"ok": False, "error": "Too many wrong codes. Request a new code in a few minutes."})
            return
        try:
            good = check_login_code(phone, str(body.get("code", "")))
        except SmsError as exc:
            self._phone_reply(502, {"ok": False, "error": str(exc)})
            return
        if not good:
            _allow(_VERIFY_FAILS, phone, VERIFY_LIMIT, record=True)
            self._phone_reply(401, {"ok": False, "error": "That code is wrong or has expired."})
            return
        user = {"provider": "phone", "id": phone, "name": mask_phone(phone), "email": "", "picture": ""}
        self._phone_reply(200, {"ok": True}, set_cookie=self._cookie(sign_session(user), SESSION_TTL))

    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path in ("/auth/phone/send", "/auth/phone/verify"):
            self._handle_phone_post(parsed.path)
            return
        if parsed.path == "/auth/logout":
            cookie_val = self._cookie("", 0)
            self._redirect("/login", set_cookie=cookie_val)
            return
        super().do_POST()


if __name__ == "__main__":
    run_server(handler_cls=AuthPortalHandler)
