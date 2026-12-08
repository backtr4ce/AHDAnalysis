"""Cached read-only access to the documented game API."""

import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import NamedTemporaryFile
import time
from urllib.parse import urlencode

BASE = "https://ahousedividedgame.com/api/public/v1/"
ROOT = Path(__file__).resolve().parent
CACHE = ROOT / "data" / "cache"


def cache_ttl(endpoint):
    if endpoint in {"meta", "openapi.json", "country"} or endpoint.endswith("/regions"):
        return 7 * 86400
    if endpoint == "corporations":
        return 86400
    if endpoint.split("/")[0] == "elections":
        return 30 * 60
    return 15 * 60


class APIError(Exception):
    pass


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as temp:
        json.dump(data, temp, ensure_ascii=False)
    Path(temp.name).replace(path)


def settings():
    names = ("AHD_API_KEY", "AHD_COMPANY", "AHD_CHARACTER")
    values = {}
    path = ROOT / ".env"
    if path.exists():
        for line in path.read_text().splitlines():
            name, sep, value = line.strip().removeprefix("export ").partition("=")
            if sep and name.strip() in names:
                values[name.strip()] = value.strip().strip("'\\\"")
    return values | {name: os.environ[name] for name in names if name in os.environ}


class Client:
    def __init__(self, key, offline=False, refresh=False):
        self.key = key
        self.offline = offline
        self.refresh = refresh
        self.requests = 0
        self.hits = 0
        self.quota_path = CACHE / "quota.json"
        self.quota = json.loads(self.quota_path.read_text()) if self.quota_path.exists() else {}

    def get(self, endpoint, **params):
        query = urlencode(sorted(params.items()))
        url = BASE + endpoint + ("?" + query if query else "")
        path = CACHE / endpoint / (query + ".json")
        ttl = cache_ttl(endpoint)
        if path.exists() and (self.offline or (not self.refresh and time.time() - path.stat().st_mtime < ttl)):
            self.hits += 1
            return json.loads(path.read_text())
        if self.offline:
            raise APIError(f"No cached response for {endpoint} {query}")
        if not re.fullmatch(r"ahd_pub_[A-Za-z0-9_-]+", self.key or ""):
            raise APIError("Set a public AHD_API_KEY in .env or the environment.")
        last = self.quota.get(endpoint, {})
        remaining = last.get("headers", {}).get("x-ratelimit-remaining", "")
        if (endpoint == "market" and remaining.isdecimal() and int(remaining) <= 10
                and time.time() - last["observed"] < 60):
            raise APIError("Market quota reserve reached. Wait one minute or run --offline.")
        self.requests += 1
        try:
            result = subprocess.run(
                ["curl", "-q", "--silent", "--show-error", "--max-time", "25",
                 "--config", "-", "--write-out", "\n%{response_code}\n%header{x-ratelimit-limit}|%header{x-ratelimit-remaining}|%header{ratelimit}|%header{ratelimit-remaining}|%header{retry-after}", url],
                input=f'header = "X-API-Key: {self.key}"\n', text=True, capture_output=True,
            )
        except FileNotFoundError:
            raise APIError("Install curl or use --offline with a populated cache.") from None
        if result.returncode:
            raise APIError(f"GET {endpoint}: {result.stderr.strip()}")
        body, status, headers = result.stdout.rsplit("\n", 2)
        names = ("x-ratelimit-limit", "x-ratelimit-remaining", "ratelimit", "ratelimit-remaining", "retry-after")
        quota_headers = {
            name: value for name, value in zip(names, headers.split("|"))
            if value
        }
        self.quota[endpoint] = {"observed": time.time(), "headers": quota_headers}
        write_json(self.quota_path, self.quota)
        if status != "200":
            raise APIError(f"GET {endpoint} returned HTTP {status}")
        try:
            data = json.loads(body)
        except ValueError:
            raise APIError(f"GET {endpoint} returned invalid JSON") from None
        if not isinstance(data, dict) or data.get("ok") is False:
            raise APIError(f"GET {endpoint} failed")
        write_json(path, data)
        return data

    def usage(self):
        print(f"API requests this run: {self.requests} · cache hits: {self.hits}", file=sys.stderr)
        for bucket, observation in sorted(self.quota.items()):
            age = int(time.time() - observation["observed"])
            headers = observation["headers"]
            values = ", ".join(f"{key}={value}" for key, value in headers.items())
            print(f"  {bucket} ({age}s ago): {values or 'remaining quota not reported'}", file=sys.stderr)
