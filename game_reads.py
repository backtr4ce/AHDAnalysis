"""Read selected game web endpoints with an in-memory session."""

from getpass import getpass
import json
import re
import subprocess
import sys
from urllib.parse import urlencode


DEFAULT_COOKIE = "auth-token-ahd-production"


class APIError(Exception):
    pass


def validate_cookie(name, token):
    if not re.fullmatch(r"auth-token-[a-z0-9-]+", name):
        raise APIError("Invalid game session cookie name.")
    if not re.fullmatch(r"[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+){2}", token):
        raise APIError("Enter the cookie value alone, without a name, Bearer prefix, or quotes.")
    return name, token


def prompt_token():
    if not sys.stdin.isatty():
        raise APIError("Enter the cookie in an interactive terminal to open the shell.")
    return getpass("Game session cookie value (hidden): ").strip()


def fetch_ad_quote(region, count, *, cookie):
    params = {"count": count}
    if region:
        params["stateId"] = region.upper()
    return get_game_json("/api/targeted-ads", params, cookie=cookie)


def get_game_json(path, params=None, *, cookie):
    name, token = validate_cookie(*cookie)
    config = f'header = "Accept: application/json"\nheader = "Cookie: {name}={token}"\n'
    query = urlencode(params or {})
    url = f"https://ahousedividedgame.com{path}" + (f"?{query}" if query else "")
    try:
        response = subprocess.run(
            ["curl", "-q", "--silent", "--max-time", "20", "--proto", "=https",
             "--write-out", "\n%{response_code}", "--config", "-", "--", url],
            input=config,
            text=True, capture_output=True, check=True,
        )
        body, status = response.stdout.rsplit("\n", 1)
    except (OSError, subprocess.SubprocessError, ValueError):
        raise APIError("Could not read the game response.") from None
    try:
        quote = json.loads(body)
    except ValueError:
        quote = None
    if status != "200":
        message = (quote.get("error") or quote.get("title")) if isinstance(quote, dict) else None
        detail = (" ".join(message.replace(token, "[redacted]").split())[:240]
                  if isinstance(message, str) else "No game error message.")
        renewal = " Reopen the shell with a current game cookie." if status == "401" else ""
        raise APIError(f"Game request returned HTTP {status}. {detail}{renewal}")
    if not isinstance(quote, dict):
        raise APIError("The game did not return a JSON object.")
    return quote
