#!/usr/bin/env python3
"""x-fetch: free-first X/Twitter fetcher (fxtwitter -> monid -> TikHub).

Standard library only. Python 3.9+.
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import ProxyHandler, Request, build_opener

VERSION = "2.0.0"
SKILL_DIR = Path(__file__).resolve().parents[1]
ROUTING_PATH = SKILL_DIR / "references" / "routing.json"
EXAMPLE_CONFIG = SKILL_DIR / "references" / "config.example.json"
USER_AGENT = "x-fetch/%s (+https://github.com/akenlabs/aken-skills)" % VERSION
DEFAULT_BUDGET = 0.005
PROVIDERS_ORDER = ("fxtwitter", "monid", "tikhub")
CAPABILITY_ORDER = ("tweet", "thread", "profile", "user-tweets", "search", "trends")

EXIT_OK, EXIT_USAGE, EXIT_ALL_FAILED, EXIT_USE_MCP, EXIT_NOT_FOUND = 0, 1, 2, 3, 4

STATUS_RE = re.compile(
    r"(?:https?://)?(?:(?:www|mobile)\.)?(?:x|twitter|fxtwitter|fixupx)\.com/(?:i/web|[^/]+)/status/(\d+)",
    re.I,
)
HANDLE_RE = re.compile(
    r"(?:https?://)?(?:(?:www|mobile)\.)?(?:x|twitter)\.com/([A-Za-z0-9_]{1,15})/?(?:[?#].*)?$",
    re.I,
)
ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")

DEFAULT_CONFIG: Dict[str, Any] = {
    "version": 1,
    "proxy": None,
    "budget": {"max_cost_per_call_usd": DEFAULT_BUDGET},
    "providers": {
        "fxtwitter": {"enabled": True, "base_url": "https://api.fxtwitter.com"},
        "monid": {"enabled": True, "bin": "monid", "wait_seconds": 90, "mcp_fallback": False},
        "tikhub": {"enabled": True, "api_key": "", "env_file": "", "base_url": "https://api.tikhub.io"},
    },
    "routing_overrides": {},
}

PAID_HINT = (
    "x-fetch: 此能力需要付费服务。可任选其一配置：monid（npm i -g @monid-ai/cli && monid keys add）"
    " / TikHub（export TIKHUB_API_KEY=...）。运行 'python3 scripts/x_fetch.py doctor' 查看状态。"
)


class XFetchError(Exception):
    def __init__(self, message: str, exit_code: int = EXIT_USAGE):
        super().__init__(message)
        self.exit_code = exit_code


class UseMcp(Exception):
    def __init__(self, payload: Dict[str, Any]):
        super().__init__("use monid MCP")
        self.payload = payload


# --------------------------------------------------------------------------
# Parsing helpers
# --------------------------------------------------------------------------

def extract_tweet_id(value: str) -> str:
    value = (value or "").strip()
    m = STATUS_RE.search(value)
    if m:
        return m.group(1)
    if value.isdigit():
        return value
    raise XFetchError("cannot parse tweet id from: %s" % value[:120])


def extract_screen_name(value: str) -> str:
    value = (value or "").strip().lstrip("@")
    m = HANDLE_RE.search(value)
    if m:
        return m.group(1)
    if re.fullmatch(r"[A-Za-z0-9_]{1,15}", value):
        return value
    raise XFetchError("cannot parse screen_name from: %s" % value[:120])


# --------------------------------------------------------------------------
# Config
# --------------------------------------------------------------------------

def config_path() -> Path:
    env = os.environ.get("X_FETCH_CONFIG", "").strip()
    if env:
        return Path(env).expanduser()
    xdg = os.environ.get("XDG_CONFIG_HOME", "").strip()
    base = Path(xdg).expanduser() if xdg else Path.home() / ".config"
    return base / "x-fetch" / "config.json"


def local_md_path() -> Path:
    return config_path().parent / "local.md"


def _deep_merge(base: Dict[str, Any], extra: Dict[str, Any]) -> Dict[str, Any]:
    out = copy.deepcopy(base)
    for k, v in extra.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def load_config(warn: bool = True) -> Dict[str, Any]:
    path = config_path()
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    if path.exists():
        try:
            file_cfg = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise XFetchError("config file unreadable: %s (%s)" % (path, exc))
        if not isinstance(file_cfg, dict):
            raise XFetchError("config file must be a JSON object: %s" % path)
        cfg = _deep_merge(cfg, file_cfg)
        if warn:
            try:
                mode = path.stat().st_mode & 0o777
                if mode & 0o077:
                    sys.stderr.write(
                        "x-fetch: warning: %s permissions are %o; run 'chmod 600 %s'\n" % (path, mode, path)
                    )
            except OSError:
                pass
    return cfg


def load_routing(path: Optional[Path] = None) -> Dict[str, Any]:
    p = path or ROUTING_PATH
    try:
        routing = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise XFetchError("routing.json unreadable: %s" % exc)
    seen = set()
    for cap, spec in (routing.get("capabilities") or {}).items():
        for r in spec.get("routes") or []:
            rid = r.get("id")
            if not rid or rid in seen:
                raise XFetchError("routing.json: missing or duplicate route id %r" % rid)
            seen.add(rid)
            if r.get("provider") not in PROVIDERS_ORDER:
                raise XFetchError("routing.json: route %s has unknown provider" % rid)
            if r.get("normalizer") not in NORMALIZERS:
                raise XFetchError("routing.json: route %s has unknown normalizer %r" % (rid, r.get("normalizer")))
            for field in ("price_usd", "verified"):
                if field not in r:
                    raise XFetchError("routing.json: route %s missing %s" % (rid, field))
    return routing


# --------------------------------------------------------------------------
# Templates and HTTP
# --------------------------------------------------------------------------

_MISSING = object()
_FULL_PLACEHOLDER = re.compile(r"^\{(\w+)\}$")
_ANY_PLACEHOLDER = re.compile(r"\{(\w+)\}")


def fill_template(obj: Any, values: Dict[str, Any]) -> Any:
    """Replace {name} placeholders. Keys whose whole value is a missing placeholder are dropped."""
    if isinstance(obj, str):
        m = _FULL_PLACEHOLDER.match(obj)
        if m:
            v = values.get(m.group(1))
            return _MISSING if v is None or v == "" else v
        return _ANY_PLACEHOLDER.sub(lambda mm: str(values.get(mm.group(1), "")), obj)
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            filled = fill_template(v, values)
            if filled is not _MISSING:
                out[k] = filled
        return out
    if isinstance(obj, list):
        return [x for x in (fill_template(v, values) for v in obj) if x is not _MISSING]
    return obj


def fill_path(path: str, values: Dict[str, Any]) -> str:
    return _ANY_PLACEHOLDER.sub(lambda mm: quote(str(values.get(mm.group(1), "")), safe=""), path)


class CallResult:
    def __init__(self, ok: bool, http_status: Optional[int] = None, raw: Any = None, cost_usd: float = 0.0,
                 cost_kind: str = "free", error: Optional[str] = None, elapsed_s: Optional[float] = None):
        self.ok = ok
        self.http_status = http_status
        self.raw = raw
        self.cost_usd = cost_usd
        self.cost_kind = cost_kind
        self.error = error
        self.elapsed_s = elapsed_s


def proxy_handlers(cfg: Dict[str, Any], no_proxy: bool) -> list:
    if no_proxy:
        return [ProxyHandler({})]
    explicit = os.environ.get("X_FETCH_PROXY", "").strip() or (cfg.get("proxy") or "")
    if explicit:
        return [ProxyHandler({"http": explicit, "https": explicit})]
    return []


def http_get_json(url: str, headers: Dict[str, str], cfg: Dict[str, Any], no_proxy: bool,
                  timeout: int = 30) -> CallResult:
    opener = build_opener(*proxy_handlers(cfg, no_proxy))
    hdrs = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    hdrs.update(headers or {})
    t0 = time.time()
    try:
        with opener.open(Request(url, headers=hdrs), timeout=timeout) as resp:
            body = resp.read()
            status = resp.status
    except HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:300]
        return CallResult(False, exc.code, None, error="HTTP %s: %s" % (exc.code, detail),
                          elapsed_s=round(time.time() - t0, 3))
    except (URLError, OSError, ValueError) as exc:
        reason = getattr(exc, "reason", exc)
        return CallResult(False, None, None, error="network error: %s" % reason,
                          elapsed_s=round(time.time() - t0, 3))
    elapsed = round(time.time() - t0, 3)
    try:
        data = json.loads(body)
    except ValueError:
        return CallResult(False, status, None, error="non-JSON response", elapsed_s=elapsed)
    if isinstance(data, dict):
        code = data.get("code")
        if isinstance(code, int) and code not in (0, 200):
            return CallResult(False, code, data, error="%s: %s" % (code, data.get("message", "")),
                              elapsed_s=elapsed)
    return CallResult(True, status, data, elapsed_s=elapsed)


# --------------------------------------------------------------------------
# Providers
# --------------------------------------------------------------------------

class Context:
    def __init__(self, cfg: Dict[str, Any], no_proxy: bool = False):
        self.cfg = cfg
        self.no_proxy = no_proxy
        self._avail: Dict[str, Tuple[bool, Optional[str]]] = {}

    def provider_cfg(self, name: str) -> Dict[str, Any]:
        return (self.cfg.get("providers") or {}).get(name) or {}


class FxProvider:
    name = "fxtwitter"

    def available(self, ctx: Context) -> Tuple[bool, Optional[str]]:
        return True, None

    def call(self, ctx: Context, route: Dict[str, Any], values: Dict[str, Any]) -> CallResult:
        base = (ctx.provider_cfg("fxtwitter").get("base_url") or "https://api.fxtwitter.com").rstrip("/")
        url = base + fill_path(route["path"], values)
        params = fill_template(route.get("params") or {}, values)
        if params:
            url += "?" + urlencode(params)
        res = http_get_json(url, {}, ctx.cfg, ctx.no_proxy)
        res.cost_usd, res.cost_kind = 0.0, "free"
        return res


def find_monid_bin(cfg_bin: str) -> Optional[str]:
    candidates = []
    env = os.environ.get("MONID_BIN", "").strip()
    if env:
        candidates.append(env)
    candidates.append(cfg_bin or "monid")
    for c in candidates:
        found = shutil.which(c)
        if found:
            return found
    for extra in ("~/.local/bin/monid", "/opt/homebrew/bin/monid", "/usr/local/bin/monid", "~/.npm-global/bin/monid"):
        p = Path(extra).expanduser()
        if p.is_file() and os.access(str(p), os.X_OK):
            return str(p)
    return None


class MonidProvider:
    name = "monid"

    def _env(self, bin_path: Optional[str] = None) -> Dict[str, str]:
        env = dict(os.environ)
        env["NO_COLOR"] = "1"
        if bin_path:
            # monid is a Node script (`#!/usr/bin/env node`); non-login shells often lack node on PATH,
            # so make the directories next to the CLI visible.
            extra = []
            for p in (os.path.dirname(bin_path), os.path.dirname(os.path.realpath(bin_path))):
                if p and p not in extra and p not in env.get("PATH", "").split(os.pathsep):
                    extra.append(p)
            if extra:
                env["PATH"] = os.pathsep.join(extra + [env.get("PATH", "")])
        return env

    def bin_path(self, ctx: Context) -> Optional[str]:
        return find_monid_bin(ctx.provider_cfg("monid").get("bin") or "monid")

    def available(self, ctx: Context) -> Tuple[bool, Optional[str]]:
        if "monid" in ctx._avail:
            return ctx._avail["monid"]
        bin_path = self.bin_path(ctx)
        if not bin_path:
            result: Tuple[bool, Optional[str]] = (False, "cli_missing")
        else:
            try:
                proc = subprocess.run([bin_path, "keys", "list"], capture_output=True, text=True,
                                      timeout=20, env=self._env(bin_path))
                out = ANSI_RE.sub("", (proc.stdout or "") + (proc.stderr or ""))
                if "No API keys" in out or "No active API key" in out:
                    result = (False, "no_key")
                elif proc.returncode != 0:
                    result = (False, "cli_error")
                else:
                    result = (True, None)
            except (OSError, subprocess.SubprocessError):
                result = (False, "cli_error")
        ctx._avail["monid"] = result
        return result

    def call(self, ctx: Context, route: Dict[str, Any], values: Dict[str, Any]) -> CallResult:
        mcfg = ctx.provider_cfg("monid")
        bin_path = self.bin_path(ctx)
        if not bin_path:
            return CallResult(False, None, None, error="monid CLI not found")
        wait = int(mcfg.get("wait_seconds") or 90)
        body = fill_template(route.get("body") or {}, values)
        query = fill_template(route.get("monid_query") or {}, values)
        t0 = time.time()
        with tempfile.TemporaryDirectory() as td:
            save = Path(td) / "run.json"
            cmd = [bin_path, "run", "-p", route["monid_provider"], "-e", route["endpoint"], "-w", str(wait)]
            if body:
                cmd += ["-i", json.dumps(body, ensure_ascii=False)]
            if query:
                cmd += ["--query", json.dumps(query, ensure_ascii=False)]
            cmd += ["--save", str(save)]
            try:
                proc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
                                      timeout=wait + 30, env=self._env(bin_path))
            except subprocess.TimeoutExpired:
                return CallResult(False, None, None, error="monid timed out", elapsed_s=round(time.time() - t0, 3))
            except OSError as exc:
                return CallResult(False, None, None, error="monid failed to start: %s" % exc)
            run = None
            if save.exists():
                try:
                    run = json.loads(save.read_text(encoding="utf-8"))
                except ValueError:
                    run = None
        elapsed = round(time.time() - t0, 3)
        stderr_tail = ANSI_RE.sub("", proc.stderr or "")[-300:]
        if not isinstance(run, dict):
            return CallResult(False, None, None, error="monid returned no result: %s" % stderr_tail.strip(),
                              elapsed_s=elapsed)
        http_status = (run.get("providerResponse") or {}).get("httpStatus")
        cost = 0.0
        try:
            cost = float((run.get("cost") or {}).get("value") or 0.0)
        except (TypeError, ValueError):
            cost = 0.0
        ok = run.get("status") == "COMPLETED" and isinstance(http_status, int) and 200 <= http_status < 300
        if not ok:
            return CallResult(False, http_status if isinstance(http_status, int) else None, None, cost_usd=cost,
                              cost_kind="actual", error="monid status=%s http=%s %s" % (
                                  run.get("status"), http_status, stderr_tail.strip()), elapsed_s=elapsed)
        return CallResult(True, http_status, run.get("output"), cost_usd=cost, cost_kind="actual", elapsed_s=elapsed)


def read_env_file_value(path: Path, key: str) -> str:
    try:
        for line in path.expanduser().read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith("export "):
                line = line[7:].strip()
            if line.startswith(key + "="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    except OSError:
        pass
    return ""


class TikhubProvider:
    name = "tikhub"

    def resolve(self, ctx: Context) -> Tuple[str, str, str]:
        """Return (api_key, base_url, source)."""
        pcfg = ctx.provider_cfg("tikhub")
        base = (os.environ.get("TIKHUB_BASE_URL", "").strip() or pcfg.get("base_url") or "https://api.tikhub.io")
        key = os.environ.get("TIKHUB_API_KEY", "").strip()
        if key:
            return key, base.rstrip("/"), "env"
        key = (pcfg.get("api_key") or "").strip()
        if key:
            return key, base.rstrip("/"), "config"
        env_file = (pcfg.get("env_file") or "").strip()
        if env_file:
            p = Path(env_file).expanduser()
            key = read_env_file_value(p, "TIKHUB_API_KEY")
            if key:
                env_base = read_env_file_value(p, "TIKHUB_BASE_URL")
                return key, (env_base or base).rstrip("/"), "env_file"
        return "", base.rstrip("/"), ""

    def available(self, ctx: Context) -> Tuple[bool, Optional[str]]:
        key, _, _ = self.resolve(ctx)
        return (True, None) if key else (False, "no_key")

    def call(self, ctx: Context, route: Dict[str, Any], values: Dict[str, Any]) -> CallResult:
        key, base, _ = self.resolve(ctx)
        if not key:
            return CallResult(False, None, None, error="no key")
        url = base + route["path"]
        params = fill_template(route.get("params") or {}, values)
        if params:
            url += "?" + urlencode(params)
        res = http_get_json(url, {"Authorization": "Bearer " + key}, ctx.cfg, ctx.no_proxy, timeout=60)
        if res.error:
            res.error = res.error.replace(key, "***")
        res.cost_usd, res.cost_kind = float(route.get("price_usd") or 0.0), "estimated"
        if not res.ok:
            res.cost_usd = 0.0
        return res


PROVIDERS = {"fxtwitter": FxProvider(), "monid": MonidProvider(), "tikhub": TikhubProvider()}


# --------------------------------------------------------------------------
# Normalizers
# --------------------------------------------------------------------------

def draft_blocks_to_text(blocks: Any) -> str:
    prefix = {
        "header-one": "# ", "header-two": "## ", "header-three": "### ",
        "unordered-list-item": "- ", "ordered-list-item": "1. ", "blockquote": "> ",
    }
    out = []
    for b in blocks or []:
        if not isinstance(b, dict) or b.get("type") == "atomic":
            continue
        t = (b.get("text") or "").strip()
        if t:
            out.append(prefix.get(b.get("type"), "") + t)
    return "\n\n".join(out)


def _iso(value: Any) -> Optional[str]:
    """Normalize assorted timestamp shapes to ISO 8601 UTC; fall back to the original string."""
    if value in (None, ""):
        return None
    try:
        if isinstance(value, (int, float)):
            return datetime.fromtimestamp(float(value), tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        s = str(value)
        for fmt in ("%a %b %d %H:%M:%S %z %Y", "%Y-%m-%dT%H:%M:%S.%f%z", "%Y-%m-%dT%H:%M:%S%z"):
            try:
                return datetime.strptime(s, fmt).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            except ValueError:
                continue
        if s.endswith("Z") and re.match(r"^\d{4}-\d{2}-\d{2}T", s):
            return s
        return s
    except (OverflowError, OSError, ValueError):
        return str(value)


def _int(v: Any) -> Optional[int]:
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _tweet(**kw: Any) -> Dict[str, Any]:
    text = kw.get("text")
    article = kw.get("article")
    full_text = (article or {}).get("full_text") or text
    metrics = kw.get("metrics") or {}
    return {
        "id": kw.get("id"), "url": kw.get("url"), "text": text, "full_text": full_text,
        "created_at": kw.get("created_at"), "lang": kw.get("lang"), "author": kw.get("author") or {},
        "metrics": {k: metrics.get(k) for k in ("likes", "reposts", "replies", "quotes", "views", "bookmarks")},
        "media": kw.get("media") or [], "article": article, "quote": kw.get("quote"),
        "replying_to": kw.get("replying_to"),
    }


def _fx_media(media: Any) -> List[Dict[str, Any]]:
    out = []
    for m in (media or {}).get("all") or []:
        item = {"type": m.get("type"), "url": m.get("url"), "thumbnail_url": m.get("thumbnail_url"),
                "width": m.get("width"), "height": m.get("height"), "duration_s": m.get("duration"),
                "variants": m.get("formats") or m.get("variants") or []}
        out.append(item)
    return out


def _fx_tweet(s: Any, shallow: bool = False) -> Dict[str, Any]:
    if not isinstance(s, dict):
        return {}
    author = s.get("author") or {}
    article = None
    a = s.get("article")
    if isinstance(a, dict):
        full = draft_blocks_to_text((a.get("content") or {}).get("blocks")) or a.get("preview_text") or ""
        article = {"title": a.get("title"), "preview_text": a.get("preview_text"), "full_text": full}
    return _tweet(
        id=s.get("id"), url=s.get("url"), text=s.get("text"), created_at=_iso(s.get("created_at")),
        lang=s.get("lang"),
        author={"id": author.get("id"), "name": author.get("name"), "screen_name": author.get("screen_name")},
        metrics={"likes": s.get("likes"), "reposts": s.get("reposts"), "replies": s.get("replies"),
                 "quotes": s.get("quotes"), "views": s.get("views"), "bookmarks": s.get("bookmarks")},
        media=_fx_media(s.get("media")), article=article,
        quote=None if shallow else (_fx_tweet(s["quote"], True) if s.get("quote") else None),
        replying_to=s.get("replying_to"),
    )


def n_fx_status(raw: Any) -> Dict[str, Any]:
    s = (raw or {}).get("status") or (raw or {}).get("tweet")
    return _fx_tweet(s)


def n_fx_thread(raw: Any) -> Dict[str, Any]:
    data = _fx_tweet((raw or {}).get("status") or (raw or {}).get("tweet"))
    data["thread"] = [_fx_tweet(x, True) for x in ((raw or {}).get("thread") or [])]
    return data


def n_fx_profile(raw: Any) -> Dict[str, Any]:
    u = (raw or {}).get("user") or {}
    if not u:
        return {}
    ver = u.get("verification") or {}
    return {"id": u.get("id"), "screen_name": u.get("screen_name"), "name": u.get("name"),
            "description": u.get("description"), "followers": u.get("followers"), "following": u.get("following"),
            "statuses": u.get("statuses"), "joined": u.get("joined"), "url": u.get("url"),
            "location": u.get("location"), "website": u.get("website"),
            "verified": bool(ver.get("verified")) if isinstance(ver, dict) else bool(ver)}


def n_fx_list(raw: Any) -> Dict[str, Any]:
    items = [_fx_tweet(x, True) for x in ((raw or {}).get("results") or [])]
    return {"items": items, "next_cursor": ((raw or {}).get("cursor") or {}).get("bottom")}


def n_fx_trends(raw: Any) -> Dict[str, Any]:
    items = []
    for t in (raw or {}).get("trends") or []:
        name = t.get("name")
        items.append({"name": name, "context": t.get("context"), "rank": t.get("rank"),
                      "url": "https://x.com/search?q=" + quote(name or "")})
    return {"items": items}


def n_sft_profile(raw: Any) -> Dict[str, Any]:
    r = raw or {}
    if not r.get("handle"):
        return {}
    return {"id": None, "screen_name": r.get("handle"), "name": r.get("displayName"),
            "description": r.get("bio"), "followers": r.get("followers"), "following": r.get("following"),
            "statuses": r.get("posts"), "joined": r.get("joinedAt"), "url": r.get("url"),
            "location": r.get("location"), "website": r.get("website"), "verified": bool(r.get("verified"))}


def _anyapi_media(media: Any) -> List[Dict[str, Any]]:
    return [{"type": m.get("type"), "url": m.get("url"), "thumbnail_url": None, "width": m.get("width"),
             "height": m.get("height"), "duration_s": None, "variants": []}
            for m in (media or []) if isinstance(m, dict)]


def n_anyapi_tweet(raw: Any) -> Dict[str, Any]:
    d = (raw or {}).get("data") or {}
    if not d.get("id"):
        return {}
    handle = d.get("authorHandle")
    media = _anyapi_media(d.get("media"))
    if d.get("videoUrl") and not any(m["type"] == "video" for m in media):
        media.append({"type": "video", "url": d["videoUrl"], "thumbnail_url": None, "width": None, "height": None,
                      "duration_s": None, "variants": []})
    return _tweet(
        id=d.get("id"), url="https://x.com/%s/status/%s" % (handle, d.get("id")) if handle else None,
        text=d.get("text"), created_at=_iso(d.get("createdUtc")), lang=d.get("lang"),
        author={"id": d.get("authorId"), "name": d.get("authorName"), "screen_name": handle},
        metrics={"likes": d.get("likes"), "reposts": d.get("retweets"), "replies": d.get("replies"),
                 "quotes": d.get("quotes"), "views": d.get("views"), "bookmarks": d.get("bookmarks")},
        media=media, quote=None, replying_to=d.get("inReplyToId"),
    )


def n_anyapi_list(raw: Any) -> Dict[str, Any]:
    d = (raw or {}).get("data") or {}
    items = []
    for x in d.get("items") or []:
        handle = x.get("authorUsername")
        items.append(_tweet(
            id=x.get("id"), url="https://x.com/%s/status/%s" % (handle, x.get("id")) if handle else None,
            text=x.get("text"), created_at=_iso(x.get("createdUtc")), lang=x.get("lang"),
            author={"id": x.get("authorId"), "name": x.get("authorName"), "screen_name": handle},
            metrics={"likes": x.get("likeCount"), "reposts": x.get("retweetCount"), "replies": x.get("replyCount"),
                     "quotes": x.get("quoteCount"), "views": None, "bookmarks": x.get("bookmarkCount")},
            media=_anyapi_media(x.get("media")), replying_to=x.get("inReplyToId")))
    return {"items": items, "next_cursor": d.get("nextCursor")}


def n_anyapi_trends(raw: Any) -> Dict[str, Any]:
    d = (raw or {}).get("data") or {}
    return {"items": [{"name": t.get("name"), "context": None, "rank": t.get("rank"), "url": t.get("url")}
                      for t in d.get("items") or []]}


def n_crawl4ai_rows(raw: Any) -> Dict[str, Any]:
    items = []
    for x in (raw or {}).get("rows") or []:
        items.append(_tweet(
            id=x.get("id"), url=x.get("url"), text=x.get("text"), created_at=_iso(x.get("created")),
            author={"id": None, "name": None, "screen_name": x.get("author")},
            metrics={"likes": x.get("likes"), "reposts": x.get("retweets"), "replies": x.get("replies"),
                     "quotes": x.get("quotes"), "views": None, "bookmarks": None},
            replying_to=x.get("in_reply_to_id")))
    return {"items": items, "next_cursor": None}


def _walk_strings(obj: Any, key_hint: Optional[str] = None):
    if isinstance(obj, dict):
        for k, v in obj.items():
            for pair in _walk_strings(v, str(k)):
                yield pair
    elif isinstance(obj, list):
        for v in obj:
            for pair in _walk_strings(v, key_hint):
                yield pair
    elif isinstance(obj, str) and key_hint:
        yield key_hint, obj


def _generic_item(item: Any) -> Dict[str, Any]:
    blob = json.dumps(item, ensure_ascii=False)
    text = ""
    for key, val in _walk_strings(item):
        if key in ("full_text", "text", "legacy_full_text") and len(val) > len(text):
            text = val
    m_id = re.search(r'"id_str"\s*:\s*"(\d+)"', blob) or re.search(r'"rest_id"\s*:\s*"(\d+)"', blob) \
        or re.search(r'"id"\s*:\s*"(\d+)"', blob)
    m_user = re.search(r'"screen_name"\s*:\s*"([A-Za-z0-9_]{1,15})"', blob) \
        or re.search(r'"(?:username|author|handle)"\s*:\s*"([A-Za-z0-9_]{1,15})"', blob)
    m_time = re.search(r'"created_at"\s*:\s*"([^"]+)"', blob)
    tid = m_id.group(1) if m_id else None
    user = m_user.group(1) if m_user else None
    url = None
    if tid:
        url = "https://x.com/%s/status/%s" % (user, tid) if user else "https://x.com/i/status/%s" % tid
    return _tweet(id=tid, url=url, text=text or None, created_at=_iso(m_time.group(1)) if m_time else None,
                  author={"id": None, "name": None, "screen_name": user})


def n_tikhub_tweet(raw: Any) -> Dict[str, Any]:
    d = (raw or {}).get("data") or {}
    if not isinstance(d, dict) or not (d.get("id") or d.get("text")):
        return {}
    a = d.get("author")
    if isinstance(a, dict):
        author = {"id": a.get("rest_id") or a.get("id"), "name": a.get("name"), "screen_name": a.get("screen_name")}
    else:
        author = {"id": None, "name": a if isinstance(a, str) else None, "screen_name": d.get("screen_name")}
    media = []
    mm = d.get("media")
    if isinstance(mm, dict):
        for kind, entries in mm.items():
            for e in entries or []:
                if isinstance(e, dict):
                    vinfo = e.get("video_info") if isinstance(e.get("video_info"), dict) else {}
                    media.append({"type": kind, "url": e.get("media_url_https") or e.get("url"),
                                  "thumbnail_url": e.get("thumbnail") or None, "width": e.get("width"),
                                  "height": e.get("height"), "duration_s": None,
                                  "variants": e.get("variants") or vinfo.get("variants") or []})
    art = d.get("article")
    article = None
    if isinstance(art, dict):
        article = {"title": art.get("title"), "preview_text": art.get("preview_text"),
                   "full_text": art.get("full_text") or art.get("preview_text") or ""}
    tid = d.get("id") or d.get("rest_id")
    sn = author.get("screen_name")
    return _tweet(
        id=tid, url="https://x.com/%s/status/%s" % (sn, tid) if sn and tid else None, text=d.get("text"),
        created_at=_iso(d.get("created_at")), lang=d.get("lang"), author=author,
        metrics={"likes": d.get("likes"), "reposts": d.get("retweets"), "replies": d.get("replies"),
                 "quotes": d.get("quotes"), "views": _int(d.get("views")), "bookmarks": d.get("bookmarks")},
        media=media, article=article, replying_to=d.get("in_reply_to_status_id_str"),
    )


def n_tikhub_list(raw: Any) -> Dict[str, Any]:
    data = (raw or {}).get("data") if isinstance((raw or {}).get("data"), dict) else {}
    entries = data.get("timeline") or data.get("entries") or data.get("tweets") or []
    items = []
    if isinstance(entries, list):
        for e in entries:
            item = _generic_item(e)
            if item.get("text") or item.get("id"):
                items.append(item)
    return {"items": items, "next_cursor": data.get("next_cursor") or None}


def n_tikhub_profile(raw: Any) -> Dict[str, Any]:
    d = (raw or {}).get("data") or {}
    u = d.get("user") if isinstance(d.get("user"), dict) else d
    if not isinstance(u, dict) or not (u.get("screen_name") or u.get("name")):
        return {}
    legacy = u.get("legacy") if isinstance(u.get("legacy"), dict) else {}

    def pick(*keys: str) -> Any:
        for k in keys:
            for src in (u, legacy):
                if src.get(k) not in (None, ""):
                    return src.get(k)
        return None

    return {"id": pick("rest_id", "id"), "screen_name": pick("screen_name"), "name": pick("name"),
            "description": pick("description", "desc"), "followers": pick("followers_count", "followers"),
            "following": pick("friends_count", "following"), "statuses": pick("statuses_count", "statuses"),
            "joined": pick("created_at"), "url": None, "location": pick("location"), "website": None,
            "verified": bool(pick("blue_verified", "verified"))}


def n_tikhub_trends(raw: Any) -> Dict[str, Any]:
    d = (raw or {}).get("data")
    entries = d if isinstance(d, list) else (d or {}).get("trends") or (d or {}).get("items") or []
    items = []
    for t in entries if isinstance(entries, list) else []:
        name = t.get("name") if isinstance(t, dict) else str(t)
        items.append({"name": name, "context": (t.get("context") if isinstance(t, dict) else None),
                      "rank": (t.get("rank") if isinstance(t, dict) else None),
                      "url": "https://x.com/search?q=" + quote(name or "")})
    return {"items": items}


def n_generic_list(raw: Any) -> Dict[str, Any]:
    cands: List[Any] = []
    if isinstance(raw, dict):
        for k in ("items", "results", "tweets", "rows"):
            cands.append(raw.get(k))
        if isinstance(raw.get("data"), dict):
            for k in ("items", "results", "tweets", "rows"):
                cands.append(raw["data"].get(k))
    elif isinstance(raw, list):
        cands.append(raw)
    for c in cands:
        if isinstance(c, list):
            return {"items": [_generic_item(e) for e in c], "next_cursor": None}
    return {"items": [], "next_cursor": None}


NORMALIZERS = {
    "fx_status": n_fx_status, "fx_thread": n_fx_thread, "fx_profile": n_fx_profile, "fx_list": n_fx_list,
    "fx_trends": n_fx_trends, "sft_profile": n_sft_profile, "anyapi_tweet": n_anyapi_tweet,
    "anyapi_list": n_anyapi_list, "anyapi_trends": n_anyapi_trends, "crawl4ai_rows": n_crawl4ai_rows,
    "tikhub_tweet": n_tikhub_tweet, "tikhub_list": n_tikhub_list, "tikhub_profile": n_tikhub_profile,
    "tikhub_trends": n_tikhub_trends, "generic_list": n_generic_list,
}


def normalize(name: str, raw: Any) -> Dict[str, Any]:
    try:
        return NORMALIZERS[name](raw)
    except Exception as exc:  # noqa: BLE001 - normalizers must never break the router
        return {"_normalize_error": "%s: %s" % (type(exc).__name__, exc)}


def is_empty(capability: str, data: Dict[str, Any]) -> bool:
    if not data or (len(data) == 1 and "_normalize_error" in data):
        return True
    if capability in ("tweet", "thread"):
        return not data.get("id")
    if capability == "profile":
        return not data.get("screen_name")
    return not data.get("items")


# --------------------------------------------------------------------------
# Router
# --------------------------------------------------------------------------

def is_terminal(res: CallResult, provider: str) -> bool:
    """True when retrying on another provider cannot help.

    fxtwitter answers 404 intermittently for accounts that exist, so only its 400 is final;
    its 404 falls through to the next configured tier (a paid tier's 404 is then final).
    """
    if provider == "fxtwitter":
        return res.http_status == 400
    if res.http_status in (400, 404):
        return True
    return False


class Router:
    def __init__(self, ctx: Context, routing: Dict[str, Any], provider_filter: str = "auto"):
        self.ctx = ctx
        self.routing = routing
        self.provider_filter = provider_filter

    def ordered_routes(self, capability: str) -> List[Dict[str, Any]]:
        routes = list((self.routing["capabilities"][capability]).get("routes") or [])
        order = (self.ctx.cfg.get("routing_overrides") or {}).get(capability)
        if order:
            rank = {p: i for i, p in enumerate(order)}
            routes = sorted(routes, key=lambda r: rank.get(r["provider"], len(rank)))  # stable
        if self.provider_filter != "auto":
            routes = [r for r in routes if r["provider"] == self.provider_filter]
        return routes

    def _skip_reason(self, route: Dict[str, Any], values: Dict[str, Any]) -> Optional[str]:
        provider = route["provider"]
        pcfg = self.ctx.provider_cfg(provider)
        if not route.get("enabled", True):
            return "route_disabled"
        if pcfg.get("enabled") is False:
            return "disabled_by_config"
        budget = float((self.ctx.cfg.get("budget") or {}).get("max_cost_per_call_usd", DEFAULT_BUDGET))
        if float(route.get("price_usd") or 0) > budget:
            return "over_budget"
        if values.get("cursor") and not route.get("supports_cursor"):
            return "no_cursor_support"
        if values.get("rest_id") and not values.get("handle") and not route.get("supports_rest_id"):
            return "no_rest_id_support"
        ok, reason = PROVIDERS[provider].available(self.ctx)
        if not ok:
            return reason or "unavailable"
        return None

    def run(self, capability: str, values: Dict[str, Any]) -> Tuple[Dict[str, Any], int]:
        attempts: List[Dict[str, Any]] = []
        skipped: List[Dict[str, Any]] = []
        unconfigured_paid = False
        for route in self.ordered_routes(capability):
            provider = route["provider"]
            reason = self._skip_reason(route, values)
            if reason:
                if provider == "monid" and reason == "cli_missing" and \
                        self.ctx.provider_cfg("monid").get("mcp_fallback"):
                    payload = {"action": "use_monid_mcp", "tool": "monid_run",
                               "provider": route.get("monid_provider"), "endpoint": route.get("endpoint"),
                               "input": fill_template(route.get("body") or {}, values),
                               "note": "monid CLI not found; call the monid MCP tool with these arguments"}
                    env = self._envelope(False, capability, None, None, attempts, skipped, error="use_monid_mcp")
                    env["mcp"] = payload
                    return env, EXIT_USE_MCP
                skipped.append({"route": route["id"], "provider": provider, "reason": reason})
                if provider != "fxtwitter" and reason in ("no_key", "cli_missing", "cli_error"):
                    unconfigured_paid = True
                continue
            res = PROVIDERS[provider].call(self.ctx, route, values)
            att = {"route": route["id"], "provider": provider, "ok": res.ok, "http_status": res.http_status,
                   "elapsed_s": res.elapsed_s, "error": res.error}
            if res.ok:
                data = normalize(route["normalizer"], res.raw)
                if route.get("empty_is_failure", False) and is_empty(capability, data):
                    att["ok"], att["error"] = False, "empty result"
                    attempts.append(att)
                    continue
                attempts.append(att)
                env = self._envelope(True, capability, route, res, attempts, skipped, data=data)
                env["next_cursor"] = data.get("next_cursor") if isinstance(data, dict) else None
                env["degraded"] = route.get("degraded")
                self._finish(env, unconfigured_paid)
                return env, EXIT_OK
            attempts.append(att)
            if is_terminal(res, provider):
                env = self._envelope(False, capability, None, None, attempts, skipped, error=res.error)
                self._finish(env, unconfigured_paid)
                return env, EXIT_NOT_FOUND
        env = self._envelope(False, capability, None, None, attempts, skipped, error="all routes failed or skipped")
        self._finish(env, unconfigured_paid)
        if any(a.get("http_status") == 404 for a in attempts):
            # fxtwitter's 404 is unreliable (it also answers 404 for items that exist), so without a
            # second tier to confirm it this is a failure, not a confirmed "not found" (exit 4).
            env["not_found_confirmed"] = False
            env["error"] = ("fxtwitter answered 404 but its 404 is unreliable and no other tier could confirm it; "
                            "not confirmed as missing, retry later")
        return env, EXIT_ALL_FAILED

    @staticmethod
    def _envelope(ok: bool, capability: str, route: Optional[Dict[str, Any]], res: Optional[CallResult],
                  attempts: list, skipped: list, data: Any = None, error: Optional[str] = None) -> Dict[str, Any]:
        return {
            "ok": ok, "capability": capability,
            "provider": route["provider"] if route else None, "route": route["id"] if route else None,
            "cost_usd": res.cost_usd if res else 0.0, "cost_kind": res.cost_kind if res else "free",
            "degraded": None, "next_cursor": None, "attempts": attempts, "skipped": skipped,
            "data": data if ok else None, "raw": res.raw if (ok and res) else None, "error": error,
        }

    @staticmethod
    def _finish(env: Dict[str, Any], unconfigured_paid: bool) -> None:
        sys.stderr.write(summary_line(env) + "\n")
        if unconfigured_paid:
            sys.stderr.write(PAID_HINT + "\n")


def summary_line(env: Dict[str, Any]) -> str:
    if env["ok"]:
        return "x-fetch: capability=%s provider=%s route=%s cost=$%.6f (%s) attempts=%d skipped=%d" % (
            env["capability"], env["provider"], env["route"], env["cost_usd"], env["cost_kind"],
            len(env["attempts"]), len(env["skipped"]))
    why = ", ".join("%s:%s" % (s["provider"], s["reason"]) if s["reason"] in ("no_key", "cli_missing", "cli_error")
                    else "%s:%s" % (s["route"], s["reason"]) for s in env["skipped"]) or "-"
    return "x-fetch: capability=%s FAILED attempts=%d skipped=%d (%s)" % (
        env["capability"], len(env["attempts"]), len(env["skipped"]), why)


# --------------------------------------------------------------------------
# Output
# --------------------------------------------------------------------------

def _fmt_metrics(m: Dict[str, Any]) -> str:
    parts = []
    for key, label in (("likes", "赞"), ("reposts", "转"), ("replies", "评"), ("views", "浏览"), ("bookmarks", "收藏")):
        if m.get(key) is not None:
            parts.append("%s %s" % (label, m[key]))
    return " · ".join(parts)


def _print_tweet(t: Dict[str, Any]) -> None:
    a = t.get("author") or {}
    head = "@%s" % a.get("screen_name") if a.get("screen_name") else ""
    if a.get("name"):
        head = "%s (%s)" % (a["name"], head) if head else a["name"]
    print("%s · %s" % (head, t.get("created_at") or ""))
    if t.get("url"):
        print(t["url"])
    m = _fmt_metrics(t.get("metrics") or {})
    if m:
        print(m)
    art = t.get("article")
    if art:
        print("\n[X Article] %s" % (art.get("title") or ""))
    body = t.get("full_text") or ""
    print("\n" + body[:3000] + ("\n…（已截断，用 --json 取全文）" if len(body) > 3000 else ""))
    media = t.get("media") or []
    if media:
        print("\n媒体: " + ", ".join("%s" % x.get("type") for x in media))
    q = t.get("quote")
    if q and q.get("text"):
        print("\n引用 @%s: %s" % ((q.get("author") or {}).get("screen_name"), q["text"][:300]))


def print_human(env: Dict[str, Any]) -> None:
    cap, data = env["capability"], env["data"] or {}
    if cap in ("tweet", "thread"):
        _print_tweet(data)
        if cap == "thread":
            th = data.get("thread") or []
            print("\n线程共 %d 条" % len(th))
            for i, x in enumerate(th, 1):
                print("%d. %s" % (i, (x.get("text") or "").replace("\n", " ")[:160]))
    elif cap == "profile":
        for k in ("screen_name", "name", "description", "followers", "following", "statuses", "location", "joined",
                  "verified", "url"):
            print("%s: %s" % (k, data.get(k)))
    elif cap == "trends":
        for i, t in enumerate(data.get("items") or [], 1):
            print("%d. %s  %s" % (i, t.get("name"), t.get("context") or ""))
    else:
        print("| # | user | created_at | text | url |")
        print("| --- | --- | --- | --- | --- |")
        for i, t in enumerate(data.get("items") or [], 1):
            text = (t.get("text") or "").replace("\n", " ").replace("|", "\\|")[:160]
            print("| %d | @%s | %s | %s | %s |" % (i, (t.get("author") or {}).get("screen_name") or "",
                                                  t.get("created_at") or "", text, t.get("url") or ""))
        if data.get("next_cursor"):
            print("\nnext_cursor: %s（默认不自动翻页；需要时带 --cursor 再调用）" % data["next_cursor"])


# --------------------------------------------------------------------------
# Commands
# --------------------------------------------------------------------------

ALIASES = {"user": "profile", "trending": "trends"}


def build_values(args: argparse.Namespace, cap: str) -> Dict[str, Any]:
    v: Dict[str, Any] = {}
    if cap in ("tweet", "thread"):
        raw = getattr(args, "id", None) or getattr(args, "target", None)
        if not raw:
            raise XFetchError("need a tweet id or URL")
        v["id"] = extract_tweet_id(raw)
    elif cap in ("profile", "user-tweets"):
        sn = getattr(args, "screen_name", "") or getattr(args, "target", None) or ""
        rest = getattr(args, "rest_id", "") or ""
        if not sn and not rest:
            raise XFetchError("need a handle (positional or --screen-name) or --rest-id")
        if sn:
            v["handle"] = extract_screen_name(sn)
        if rest:
            v["rest_id"] = rest
        if cap == "user-tweets":
            v["cursor"] = getattr(args, "cursor", "") or ""
            v["count"] = getattr(args, "count", 20)
    elif cap == "search":
        q = getattr(args, "keyword", "") or getattr(args, "target", None) or ""
        if not q:
            raise XFetchError("need a search query (positional or --keyword)")
        v["query"] = q
        v["cursor"] = getattr(args, "cursor", "") or ""
        v["search_type"] = getattr(args, "type", "Latest")
    elif cap == "trends":
        v["location"] = getattr(args, "location", "") or ""
    return v


def cmd_fetch(args: argparse.Namespace) -> int:
    cap = ALIASES.get(args.cmd, args.cmd)
    cfg = load_config()
    values = build_values(args, cap)
    ctx = Context(cfg, no_proxy=bool(getattr(args, "no_proxy", False)))
    router = Router(ctx, load_routing(), getattr(args, "provider", "auto"))
    env, code = router.run(cap, values)
    save = getattr(args, "save", None)
    if save:
        Path(save).parent.mkdir(parents=True, exist_ok=True)
        Path(save).write_text(json.dumps(env, ensure_ascii=False, indent=2), encoding="utf-8")
    if code == EXIT_USE_MCP:
        print(json.dumps(env["mcp"], ensure_ascii=False))
        return code
    if getattr(args, "json", False):
        print(json.dumps(env, ensure_ascii=False, indent=2))
    elif env["ok"]:
        print_human(env)
    else:
        sys.stderr.write("x-fetch: %s\n" % env.get("error"))
        for a in env["attempts"]:
            sys.stderr.write("  attempt %s (%s): %s\n" % (a["route"], a["provider"], a.get("error")))
    return code


def _config_dir_note() -> str:
    return str(config_path())


def cmd_doctor(args: argparse.Namespace) -> int:
    cfg = load_config(warn=False)
    ctx = Context(cfg, no_proxy=bool(getattr(args, "no_proxy", False)))
    print("x-fetch %s · python %s" % (VERSION, sys.version.split()[0]))
    cp = config_path()
    if cp.exists():
        mode = cp.stat().st_mode & 0o777
        warn = "" if not (mode & 0o077) else "  ← 权限过宽，运行 chmod 600 %s" % cp
        print("config     OK       %s (%o)%s" % (cp, mode, warn))
    else:
        print("config     NONE     %s（可选；运行 python3 scripts/x_fetch.py init 生成模板）" % cp)
    lp = local_md_path()
    print("local.md   %s  %s" % ("OK  " if lp.exists() else "NONE", lp))
    fx_ok = False
    res = PROVIDERS["fxtwitter"].call(ctx, {"path": "/2/status/{id}"}, {"id": "20"})
    if res.ok:
        fx_ok = True
        print("fxtwitter  OK       200 in %ss（免费，无需配置）" % res.elapsed_s)
    else:
        print("fxtwitter  FAIL     %s" % res.error)
    mp: MonidProvider = PROVIDERS["monid"]  # type: ignore[assignment]
    ok, reason = mp.available(ctx)
    paid_ok = False
    if ok:
        paid_ok = True
        extra = ""
        bin_path = mp.bin_path(ctx)
        try:
            bal = subprocess.run([bin_path, "balance"], capture_output=True, text=True, timeout=20,
                                 env=mp._env(bin_path))
            m = re.search(r"Balance:\s*\$?([0-9.]+)", ANSI_RE.sub("", (bal.stdout or "") + (bal.stderr or "")))
            extra = " · balance $%s" % m.group(1) if m else " · balance ?"
        except (OSError, subprocess.SubprocessError):
            extra = " · balance ?"
        print("monid      OK       key active%s" % extra)
    elif reason == "cli_missing":
        print("monid      MISSING  未找到 monid CLI → npm i -g @monid-ai/cli，然后 monid keys add")
    elif reason == "no_key":
        print("monid      NO KEY   monid keys add")
    else:
        print("monid      ERROR    monid keys list 运行失败（路径 %s；monid 依赖 Node.js，确认 node 在 PATH 中）" %
              (mp.bin_path(ctx) or "?"))
    tp: TikhubProvider = PROVIDERS["tikhub"]  # type: ignore[assignment]
    key, base, source = tp.resolve(ctx)
    if key:
        paid_ok = True
        print("tikhub     OK       key from %s" % source)
    else:
        print("tikhub     MISSING  export TIKHUB_API_KEY=...（https://tikhub.io）或写入配置 providers.tikhub.api_key")
    explicit = os.environ.get("X_FETCH_PROXY", "").strip() or (cfg.get("proxy") or "")
    proxy = "off(--no-proxy)" if ctx.no_proxy else ("explicit" if explicit else
            ("env" if any(os.environ.get(k) for k in ("HTTPS_PROXY", "https_proxy")) else "none"))
    print("proxy      %s" % proxy)
    if not fx_ok and not paid_ok:
        return EXIT_ALL_FAILED
    return EXIT_OK


def cmd_init(args: argparse.Namespace) -> int:
    path = config_path()
    if path.exists():
        print("已存在，未覆盖：%s" % path)
    else:
        os.makedirs(str(path.parent), mode=0o700, exist_ok=True)
        shutil.copyfile(str(EXAMPLE_CONFIG), str(path))
        os.chmod(str(path), 0o600)
        print("已生成：%s（权限 0600）" % path)
    print("下一步（均可选）：\n  1. 付费搜索等能力：npm i -g @monid-ai/cli && monid keys add\n"
          "  2. 或设置 TIKHUB_API_KEY（环境变量优先于配置）\n"
          "  3. 个人偏好写进 %s（Skill 会先读它）\n  4. 自检：python3 scripts/x_fetch.py doctor" % local_md_path())
    return EXIT_OK


def render_routes_md(routing: Dict[str, Any]) -> str:
    lines = ["<!-- 由 scripts/x_fetch.py routes --md 生成，勿手改；修改 references/routing.json 后重新生成 -->",
             "# x-fetch 路由表", "", "更新于 %s。顺序即降级顺序；价格为参考值，以服务商实时标价为准。" % routing.get("updated"), ""]
    lines += ["## 服务商", "", "| 级 | provider | 付费 | 配置方式 |", "| --- | --- | --- | --- |"]
    for name, p in sorted(routing["providers"].items(), key=lambda kv: kv[1]["tier"]):
        lines.append("| %s | %s | %s | %s |" % (p["tier"], name, "是" if p["paid"] else "否", p["auth"]))
    for cap in CAPABILITY_ORDER:
        spec = routing["capabilities"].get(cap)
        if not spec:
            continue
        lines += ["", "## %s — %s" % (cap, spec.get("description", "")), "",
                  "| 顺序 | provider | route | 启用 | 价格 USD | 已知缺口 | 验证日期 |",
                  "| --- | --- | --- | --- | --- | --- | --- |"]
        for i, r in enumerate(spec["routes"], 1):
            gaps = "；".join(r.get("gaps") or []) or "-"
            lines.append("| %d | %s | %s | %s | %s | %s | %s |" % (
                i, r["provider"], r["id"], "是" if r.get("enabled", True) else "否",
                ("%g" % r["price_usd"]) if r["price_usd"] else "0", gaps.replace("|", "\\|"), r["verified"]))
    return "\n".join(lines) + "\n"


def cmd_routes(args: argparse.Namespace) -> int:
    routing = load_routing()
    if getattr(args, "md", False):
        sys.stdout.write(render_routes_md(routing))
        return EXIT_OK
    for cap in CAPABILITY_ORDER:
        spec = routing["capabilities"].get(cap)
        if not spec:
            continue
        chain = " -> ".join("%s%s" % (r["provider"], "" if r.get("enabled", True) else "(off)") for r in spec["routes"])
        print("%-12s %s" % (cap, chain))
    return EXIT_OK


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def _add_globals(p: argparse.ArgumentParser, suppress: bool) -> None:
    sup = argparse.SUPPRESS
    p.add_argument("--json", action="store_true", default=sup if suppress else False,
                   help="print the full envelope as JSON")
    p.add_argument("--save", type=Path, default=sup if suppress else None, help="write the envelope to a file")
    p.add_argument("--no-proxy", action="store_true", default=sup if suppress else False)
    p.add_argument("--provider", choices=["auto"] + list(PROVIDERS_ORDER), default=sup if suppress else "auto")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="x_fetch.py", description="free-first X/Twitter fetcher")
    _add_globals(p, suppress=False)
    p.add_argument("--version", action="version", version=VERSION)
    sub = p.add_subparsers(dest="cmd", required=True)

    def sp(name: str, **kw: Any) -> argparse.ArgumentParser:
        s = sub.add_parser(name, **kw)
        _add_globals(s, suppress=True)
        return s

    for name in ("tweet", "thread"):
        t = sp(name)
        t.add_argument("target", nargs="?")
        t.add_argument("--id")
    for name in ("profile", "user"):
        u = sp(name)
        u.add_argument("target", nargs="?")
        u.add_argument("--screen-name", default="")
        u.add_argument("--rest-id", default="")
    ut = sp("user-tweets")
    ut.add_argument("target", nargs="?")
    ut.add_argument("--screen-name", default="")
    ut.add_argument("--rest-id", default="")
    ut.add_argument("--cursor", default="")
    ut.add_argument("--count", type=int, default=20)
    s = sp("search")
    s.add_argument("target", nargs="?")
    s.add_argument("--keyword", "-k", default="")
    s.add_argument("--type", default="Latest", choices=["Top", "Latest", "Media", "People", "Lists"])
    s.add_argument("--cursor", default="")
    for name in ("trends", "trending"):
        tr = sp(name)
        tr.add_argument("--location", default="")
    sp("doctor")
    sp("init")
    r = sp("routes")
    r.add_argument("--md", action="store_true")
    return p


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.cmd == "doctor":
            return cmd_doctor(args)
        if args.cmd == "init":
            return cmd_init(args)
        if args.cmd == "routes":
            return cmd_routes(args)
        return cmd_fetch(args)
    except XFetchError as exc:
        sys.stderr.write("x-fetch: %s\n" % exc)
        return exc.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
