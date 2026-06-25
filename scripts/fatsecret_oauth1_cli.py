"""Generate a FatSecret 3-legged OAuth1 access token for your real FatSecret account.

Run:
  cp .env.example .env
  # fill FATSECRET_CONSUMER_KEY and FATSECRET_CONSUMER_SECRET
  python scripts/fatsecret_oauth1_cli.py

Then paste the printed FATSECRET_ACCESS_TOKEN / FATSECRET_ACCESS_SECRET into .env.
"""
import base64
import hashlib
import hmac
import os
import secrets
import time
from urllib.parse import parse_qs, quote

import requests
from dotenv import load_dotenv

load_dotenv()

CONSUMER_KEY = os.getenv("FATSECRET_CONSUMER_KEY", "")
CONSUMER_SECRET = os.getenv("FATSECRET_CONSUMER_SECRET", "")
REQUEST_TOKEN_URL = "https://authentication.fatsecret.com/oauth/request_token"
AUTHORIZE_URL = "https://authentication.fatsecret.com/oauth/authorize"
ACCESS_TOKEN_URL = "https://authentication.fatsecret.com/oauth/access_token"


def pct(value):
    return quote(str(value), safe="")


def sign(method, url, params, token_secret=""):
    pairs = [(pct(k), pct(v)) for k, v in params.items() if v is not None]
    pairs.sort()
    normalized = "&".join(f"{k}={v}" for k, v in pairs)
    base_string = "&".join([method.upper(), pct(url), pct(normalized)])
    signing_key = f"{pct(CONSUMER_SECRET)}&{pct(token_secret)}"
    return base64.b64encode(hmac.new(signing_key.encode(), base_string.encode(), hashlib.sha1).digest()).decode()


def oauth_params(token=None):
    p = {
        "oauth_consumer_key": CONSUMER_KEY,
        "oauth_nonce": secrets.token_urlsafe(16),
        "oauth_signature_method": "HMAC-SHA1",
        "oauth_timestamp": str(int(time.time())),
        "oauth_version": "1.0",
    }
    if token:
        p["oauth_token"] = token
    return p


def request_token():
    params = {**oauth_params(), "oauth_callback": "oob"}
    params["oauth_signature"] = sign("POST", REQUEST_TOKEN_URL, params)
    r = requests.post(REQUEST_TOKEN_URL, data=params, timeout=30)
    r.raise_for_status()
    parsed = parse_qs(r.text)
    return parsed["oauth_token"][0], parsed["oauth_token_secret"][0]


def access_token(req_token, req_secret, verifier):
    params = {**oauth_params(req_token), "oauth_verifier": verifier}
    params["oauth_signature"] = sign("GET", ACCESS_TOKEN_URL, params, token_secret=req_secret)
    r = requests.get(ACCESS_TOKEN_URL, params=params, timeout=30)
    r.raise_for_status()
    parsed = parse_qs(r.text)
    return parsed["oauth_token"][0], parsed["oauth_token_secret"][0]


if __name__ == "__main__":
    if not CONSUMER_KEY or not CONSUMER_SECRET:
        raise SystemExit("Fill FATSECRET_CONSUMER_KEY and FATSECRET_CONSUMER_SECRET in .env first.")
    token, secret = request_token()
    print("\nOpen this URL, log into FatSecret, approve access, then copy the verifier PIN:\n")
    print(f"{AUTHORIZE_URL}?oauth_token={pct(token)}")
    verifier = input("\nVerifier PIN: ").strip()
    access, access_secret = access_token(token, secret, verifier)
    print("\nPaste these into .env:\n")
    print(f"FATSECRET_ACCESS_TOKEN={access}")
    print(f"FATSECRET_ACCESS_SECRET={access_secret}")
