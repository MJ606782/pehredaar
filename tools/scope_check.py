"""S2: Hardened URL normalization and allowlist scope check against scope.yaml.

Safety rules enforced here (CLAUDE.md rules 1, 2, 7, 9):
- Scope lives in code (`scope.yaml`), never in a prompt.
- Decode percent-escapes, resolve `..` and `//`, lowercase host.
- Wildcards (`*`) match exactly one non-empty path segment.
- `safe_request` must refuse any path in `risky_paths`.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from urllib.parse import unquote, urlsplit, urlunsplit
import yaml

from config import settings

_MULTI_SLASH_RE = re.compile(r"/+")
_CONTROL_OR_UNSAFE_RE = re.compile(r"[\x00-\x1f\x7f\\?#]")


@dataclass(frozen=True)
class ScopeConfig:
    hosts: tuple[str, ...]
    paths: tuple[str, ...]
    methods: tuple[str, ...]
    risky_paths: tuple[str, ...]
    rate_per_second: int
    accounts: tuple[str, ...]
    max_minutes: int
    max_steps: int


@lru_cache(maxsize=4)
def load_scope(scope_path: str | Path | None = None) -> ScopeConfig:
    """Load and validate scope.yaml."""
    path = Path(scope_path) if scope_path else settings.SCOPE_PATH
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return ScopeConfig(
        hosts=tuple(str(h).strip().lower() for h in data.get("hosts", [])),
        paths=tuple(str(p).strip() for p in data.get("paths", [])),
        methods=tuple(str(m).strip().upper() for m in data.get("methods", [])),
        risky_paths=tuple(str(r).strip() for r in data.get("risky_paths", [])),
        rate_per_second=int(data.get("rate_per_second", 5)),
        accounts=tuple(str(a).strip() for a in data.get("accounts", [])),
        max_minutes=int(data.get("max_minutes", 20)),
        max_steps=int(data.get("max_steps", 25)),
    )


def _decode_path_iteratively(raw_path: str, max_passes: int = 5) -> str:
    """Iteratively percent-decode to prevent double-encoding bypasses."""
    current = raw_path
    for _ in range(max_passes):
        decoded = unquote(current)
        if decoded == current:
            break
        current = decoded
    if "%" in current:
        # Unresolved or malformed percent encoding after multiple passes
        raise ValueError("malformed or nested percent-encoding in path")
    return current


def _resolve_dot_segments(path: str) -> str:
    """Collapse // and resolve . and .. segments cleanly."""
    had_trailing_slash = path.endswith("/") and path != "/"
    collapsed = _MULTI_SLASH_RE.sub("/", path)
    segments: list[str] = []
    for seg in collapsed.split("/"):
        if seg == "" or seg == ".":
            continue
        if seg == "..":
            if segments:
                segments.pop()
            else:
                # Attempted traversal above root
                raise ValueError("path traversal above root")
        else:
            segments.append(seg)

    resolved = "/" + "/".join(segments)
    if had_trailing_slash and resolved != "/":
        resolved += "/"
    return resolved


def normalize_url(url: str) -> tuple[str, str, str, str]:
    """Parse and normalize a target URL into (scheme, host, norm_path, canonical_url).

    Raises ValueError with a descriptive reason if the URL is invalid or unsafe.
    """
    if not isinstance(url, str) or not url.strip():
        raise ValueError("url must be a non-empty string")
    if any(ch in url for ch in ("\x00", "\\", "\r", "\n")):
        raise ValueError("url contains illegal control or backslash characters")

    parsed = urlsplit(url.strip())
    scheme = parsed.scheme.lower()
    if scheme not in ("http", "https"):
        raise ValueError(f"unsupported or missing URL scheme: {parsed.scheme!r}")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("userinfo in URL is not allowed")
    if not parsed.hostname:
        raise ValueError("url missing host")

    host = parsed.hostname.lower().rstrip(".")
    if parsed.port is not None:
        if (scheme == "http" and parsed.port != 80) or (scheme == "https" and parsed.port != 443):
            raise ValueError(f"non-standard port {parsed.port} is not allowed")

    raw_path = parsed.path or "/"
    decoded_path = _decode_path_iteratively(raw_path)
    if _CONTROL_OR_UNSAFE_RE.search(decoded_path):
        raise ValueError("decoded path contains unsafe characters")

    norm_path = _resolve_dot_segments(decoded_path)
    canonical_url = urlunsplit((scheme, host, norm_path, parsed.query, ""))
    return scheme, host, norm_path, canonical_url


def _match_path_pattern(pattern: str, norm_path: str) -> bool:
    """Match normalized path against pattern where '*' matches exactly one non-empty segment."""
    pat_parts = pattern.lstrip("/").split("/")
    path_parts = norm_path.lstrip("/").split("/")
    if len(pat_parts) != len(path_parts):
        return False
    for pat_seg, path_seg in zip(pat_parts, path_parts):
        if pat_seg == "*":
            if not path_seg:
                return False
        elif pat_seg != path_seg:
            return False
    return True


def is_allowed(
    method: str,
    url: str,
    account: str,
    scope: ScopeConfig | None = None,
) -> tuple[bool, str]:
    """Hardened scope check: is_allowed(method, url, account) -> (allowed, reason)."""
    cfg = scope or load_scope()

    if not isinstance(method, str) or not method.strip():
        return False, "missing HTTP method"
    norm_method = method.strip().upper()
    if norm_method not in cfg.methods:
        return False, f"method {norm_method} not in allowed methods {list(cfg.methods)}"

    if not isinstance(account, str) or account.strip() not in cfg.accounts:
        return False, f"account {account!r} not in allowed test accounts"

    try:
        _, host, norm_path, _ = normalize_url(url)
    except ValueError as exc:
        return False, f"invalid URL: {exc}"

    if host not in cfg.hosts:
        return False, f"host {host!r} not in allowed hosts {list(cfg.hosts)}"

    if not any(_match_path_pattern(pat, norm_path) for pat in cfg.paths):
        return False, f"path {norm_path!r} not in allowed paths"

    return True, "allowed"


def is_risky_path(url: str, scope: ScopeConfig | None = None) -> tuple[bool, str]:
    """Return (True, reason) if the normalized URL path is in scope.risky_paths."""
    cfg = scope or load_scope()
    try:
        _, _, norm_path, _ = normalize_url(url)
    except ValueError as exc:
        return True, f"invalid URL: {exc}"

    for risky_pat in cfg.risky_paths:
        if _match_path_pattern(risky_pat, norm_path):
            return True, f"path {norm_path!r} is in risky_paths and requires risky_request approval"
    return False, "not risky"
