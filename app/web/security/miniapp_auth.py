from __future__ import annotations

import hashlib
import hmac
import json
import time
from typing import Any
from urllib.parse import parse_qsl, urlencode

MAX_FUTURE_SKEW_SECONDS = 60


class MiniAppAuthError(ValueError):
    """Raised when Telegram WebApp initData verification fails."""


def verify_telegram_init_data(
    init_data: str,
    bot_token: str,
    max_age_seconds: int = 86400,
) -> dict[str, Any]:
    """
    Verify Telegram WebApp initData per the official Telegram Bot API specification:
      https://core.telegram.org/bots/webapps#validating-data-received-via-the-mini-app

    Returns a dictionary containing verified auth metadata and the parsed ``user`` dict.
    Raises ``MiniAppAuthError`` on any validation failure.
    """
    if not isinstance(init_data, str) or not init_data.strip():
        raise MiniAppAuthError("Missing Telegram initData")
    if not isinstance(bot_token, str) or not bot_token.strip():
        raise MiniAppAuthError("Bot token is not configured")

    raw_pairs = parse_qsl(init_data, keep_blank_values=True, strict_parsing=False)
    if not raw_pairs:
        raise MiniAppAuthError("Malformed initData payload")

    received_hash: str | None = None
    data_pairs: list[tuple[str, str]] = []
    data_map: dict[str, str] = {}

    for key, value in raw_pairs:
        if key == "hash":
            if received_hash is not None:
                raise MiniAppAuthError("Duplicate hash field in initData")
            received_hash = value
            continue
        if key in data_map:
            raise MiniAppAuthError(f"Duplicate field '{key}' in initData")
        data_pairs.append((key, value))
        data_map[key] = value

    if not received_hash or not received_hash.strip():
        raise MiniAppAuthError("Missing hash in initData")

    data_check_string = "\n".join(f"{k}={v}" for k, v in sorted(data_pairs))
    secret_key = hmac.new(
        b"WebAppData",
        bot_token.strip().encode("utf-8"),
        hashlib.sha256,
    ).digest()
    expected_hash = hmac.new(
        secret_key,
        data_check_string.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()

    if not hmac.compare_digest(expected_hash, received_hash):
        raise MiniAppAuthError("Invalid initData signature")

    auth_date_raw = data_map.get("auth_date")
    if not auth_date_raw:
        raise MiniAppAuthError("Missing auth_date in initData")
    try:
        auth_date = int(auth_date_raw)
    except ValueError as exc:
        raise MiniAppAuthError("Invalid auth_date in initData") from exc

    if auth_date <= 0:
        raise MiniAppAuthError("Invalid auth_date in initData")

    now = int(time.time())
    age = now - auth_date
    if age < -MAX_FUTURE_SKEW_SECONDS:
        raise MiniAppAuthError("initData auth_date is too far in the future")
    if max_age_seconds >= 0 and age > max_age_seconds:
        raise MiniAppAuthError("initData has expired")

    user_raw = data_map.get("user")
    if not user_raw:
        raise MiniAppAuthError("Missing user object in initData")
    try:
        user_obj = json.loads(user_raw)
    except (TypeError, ValueError) as exc:
        raise MiniAppAuthError("Malformed user JSON in initData") from exc

    if not isinstance(user_obj, dict):
        raise MiniAppAuthError("Invalid user object in initData")

    raw_uid = user_obj.get("id")
    if isinstance(raw_uid, bool) or not isinstance(raw_uid, int) or raw_uid <= 0:
        raise MiniAppAuthError("Invalid user id in initData")

    username_raw = user_obj.get("username")
    lang_raw = user_obj.get("language_code")

    verified_user: dict[str, Any] = {
        "id": int(raw_uid),
        "first_name": str(user_obj.get("first_name") or ""),
        "last_name": str(user_obj.get("last_name") or ""),
        "username": str(username_raw).lstrip("@") if username_raw else None,
        "language_code": str(lang_raw) if lang_raw else None,
    }

    return {
        "auth_date": auth_date,
        "query_id": data_map.get("query_id"),
        "start_param": data_map.get("start_param"),
        "chat_type": data_map.get("chat_type"),
        "chat_instance": data_map.get("chat_instance"),
        "user": verified_user,
    }


def build_signed_init_data(
    user_dict: dict[str, Any],
    bot_token: str,
    auth_date: int | None = None,
    *,
    query_id: str | None = None,
    start_param: str | None = None,
    extra_fields: dict[str, str] | None = None,
) -> str:
    """
    Build an officially signed Telegram WebApp initData query string.
    Useful for deterministic unit/integration testing.
    """
    if not isinstance(bot_token, str) or not bot_token.strip():
        raise MiniAppAuthError("Bot token is required to sign initData")
    if not isinstance(user_dict, dict):
        raise MiniAppAuthError("user_dict must be a dictionary")

    ts = int(time.time()) if auth_date is None else int(auth_date)
    pairs: list[tuple[str, str]] = [
        ("auth_date", str(ts)),
        ("user", json.dumps(user_dict, separators=(",", ":"), ensure_ascii=False)),
    ]
    if query_id is not None:
        pairs.append(("query_id", str(query_id)))
    if start_param is not None:
        pairs.append(("start_param", str(start_param)))
    if extra_fields:
        for k, v in extra_fields.items():
            if k != "hash":
                pairs.append((str(k), str(v)))

    sorted_pairs = sorted(pairs)
    data_check_string = "\n".join(f"{k}={v}" for k, v in sorted_pairs)
    secret_key = hmac.new(
        b"WebAppData",
        bot_token.strip().encode("utf-8"),
        hashlib.sha256,
    ).digest()
    signature = hmac.new(
        secret_key,
        data_check_string.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()

    return urlencode([*sorted_pairs, ("hash", signature)])
