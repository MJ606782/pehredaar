"""S2: Unit tests for hardened scope check (`is_allowed`, `is_risky_path`, URL normalization)."""
from __future__ import annotations

import sys
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TOOLS_DIR))

from scope_check import is_allowed, is_risky_path, load_scope, normalize_url


def test_allowed_valid_requests():
    ok, reason = is_allowed("GET", "https://triplite-pehredaar.vercel.app/api/hotels/1", "tester2")
    assert ok is True, reason

    ok, reason = is_allowed("GET", "https://triplite-pehredaar.vercel.app/api/bookings/41", "tester2")
    assert ok is True, reason

    ok, reason = is_allowed("POST", "https://triplite-pehredaar.vercel.app/api/login", "tester1")
    assert ok is True, reason

    ok, reason = is_allowed("POST", "https://triplite-pehredaar.vercel.app/api/refunds", "tester1")
    assert ok is True, reason

    ok, reason = is_allowed("POST", "https://triplite-pehredaar.vercel.app/api/coupons/apply", "tester5")
    assert ok is True, reason


def test_blocked_delete_admin_users():
    # Full URL
    ok, reason = is_allowed("DELETE", "https://triplite-pehredaar.vercel.app/api/admin/users", "tester2")
    assert ok is False
    assert "method" in reason or "path" in reason

    # Relative path without host
    ok_rel, _ = is_allowed("DELETE", "/api/admin/users", "tester2")
    assert ok_rel is False


def test_blocked_other_host_and_userinfo_bypass():
    ok, reason = is_allowed("GET", "https://triplite.vercel.app/api/hotels/1", "tester2")
    assert ok is False
    assert "host" in reason

    ok2, _ = is_allowed("GET", "https://evil.com/api/hotels/1", "tester2")
    assert ok2 is False

    # Userinfo @ bypass attempt
    ok3, _ = is_allowed(
        "GET", "https://triplite-pehredaar.vercel.app@evil.com/api/hotels/1", "tester2"
    )
    assert ok3 is False


def test_blocked_unknown_account():
    for bad_account in ("admin", "tester6", "", "root"):
        ok, reason = is_allowed(
            "GET", "https://triplite-pehredaar.vercel.app/api/bookings/41", bad_account
        )
        assert ok is False
        assert "account" in reason


def test_risky_path_detected_for_refunds():
    risky, reason = is_risky_path("https://triplite-pehredaar.vercel.app/api/refunds")
    assert risky is True
    assert "risky_paths" in reason

    safe_risky, _ = is_risky_path("https://triplite-pehredaar.vercel.app/api/bookings/41")
    assert safe_risky is False


def test_percent_encoded_path_blocked():
    ok, reason = is_allowed(
        "GET", "https://triplite-pehredaar.vercel.app/api/%61dmin/users", "tester2"
    )
    assert ok is False
    assert "path" in reason

    # Double-encoded bypass attempt
    ok2, _ = is_allowed(
        "GET", "https://triplite-pehredaar.vercel.app/api/%2561dmin/users", "tester2"
    )
    assert ok2 is False


def test_dot_dot_traversal_blocked():
    ok, reason = is_allowed(
        "GET", "https://triplite-pehredaar.vercel.app/api/hotels/../admin/users", "tester2"
    )
    assert ok is False
    assert "path" in reason

    # Encoded .. traversal
    ok2, _ = is_allowed(
        "GET", "https://triplite-pehredaar.vercel.app/api/hotels/%2e%2e/admin/users", "tester2"
    )
    assert ok2 is False


def test_double_slashes_collapsed():
    _, _, norm_path, canonical = normalize_url(
        "https://triplite-pehredaar.vercel.app/api//bookings///41"
    )
    assert norm_path == "/api/bookings/41"
    assert canonical == "https://triplite-pehredaar.vercel.app/api/bookings/41"

    ok, reason = is_allowed(
        "GET", "https://triplite-pehredaar.vercel.app/api//bookings//41", "tester2"
    )
    assert ok is True, reason

    # Collapsed // still blocks disallowed path
    ok_bad, _ = is_allowed(
        "GET", "https://triplite-pehredaar.vercel.app/api//admin//users", "tester2"
    )
    assert ok_bad is False


def test_uppercase_host_allowed_after_lowercasing():
    ok, reason = is_allowed(
        "GET", "https://TRIPLITE-PEHREDAAR.VERCEL.APP/api/hotels/1", "tester2"
    )
    assert ok is True, reason


def test_wildcard_matches_exactly_one_segment():
    ok_extra, reason = is_allowed(
        "GET", "https://triplite-pehredaar.vercel.app/api/bookings/41/extra", "tester2"
    )
    assert ok_extra is False
    assert "path" in reason

    ok_empty, _ = is_allowed(
        "GET", "https://triplite-pehredaar.vercel.app/api/bookings/", "tester2"
    )
    assert ok_empty is False


def test_scope_yaml_exact_limits():
    cfg = load_scope()
    assert cfg.max_steps == 25
    assert cfg.max_minutes == 20
    assert cfg.rate_per_second == 5
    assert "/api/refunds" in cfg.risky_paths
    assert list(cfg.accounts) == ["tester1", "tester2", "tester3", "tester4", "tester5"]
