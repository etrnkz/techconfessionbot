import hashlib
import hmac
import json
import re
import time
from typing import List, Optional, Set
from urllib.parse import parse_qs

from config import settings

MAX_AUTH_AGE_SECONDS = 86400


def validate_telegram_webapp_data(init_data: str) -> Optional[int]:
    """Validate Telegram WebApp initData and return telegram_id if valid."""
    try:
        parsed = parse_qs(init_data)
        hash_value = parsed.get("hash", [""])[0]
        if not hash_value:
            return None

        auth_date_str = parsed.get("auth_date", [""])[0]
        if not auth_date_str:
            return None
        auth_date = int(auth_date_str)
        age = int(time.time()) - auth_date
        if age < -300 or age > MAX_AUTH_AGE_SECONDS:
            return None

        data_check_string = "\n".join(
            f"{k}={v[0]}" for k, v in sorted(parsed.items()) if k != "hash"
        )
        secret_key = hmac.new(
            b"WebAppData",
            settings.telegram_bot_token.encode(),
            hashlib.sha256,
        ).digest()
        calculated_hash = hmac.new(
            secret_key,
            data_check_string.encode(),
            hashlib.sha256,
        ).hexdigest()

        if not hmac.compare_digest(calculated_hash, hash_value):
            return None

        user_data = parsed.get("user", [""])[0]
        if user_data:
            return json.loads(user_data).get("id")
        return None
    except Exception:
        return None


def extract_mentions(text: str) -> Set[str]:
    """Extract @uuid mentions from text."""
    pattern = r"@([a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12})"
    return set(re.findall(pattern, text.lower()))


def parse_tags(text: str) -> List[str]:
    """Extract unique lowercase hashtags from text."""
    return list(set(re.findall(r"#(\w+)", text.lower())))


def remove_tags_from_text(text: str) -> str:
    """Remove hashtags and collapse extra spaces."""
    cleaned = re.sub(r"#\w+", "", text)
    return re.sub(r"[ \t]{2,}", " ", cleaned).strip()


def format_confession_text(confession_number: int, text: str, tags: List[str]) -> str:
    """Format confession for channel posting."""
    cleaned_text = remove_tags_from_text(text)
    if tags:
        tag_str = " ".join(f"#{tag}" for tag in tags)
        return f"📝 Confession #{confession_number}\n\n{cleaned_text}\n\n{tag_str}"
    return f"📝 Confession #{confession_number}\n\n{cleaned_text}"


def build_comment_tree(comments: List) -> List[dict]:
    """Build nested comment tree from flat list (handles out-of-order comments)."""
    comment_map = {
        c.id: {
            "id": c.id,
            "confession_id": c.confession_id,
            "anonymous_id": str(c.anonymous_id),
            "parent_id": c.parent_id,
            "text": c.text if not c.is_deleted else "[deleted]",
            "created_at": c.created_at.isoformat(),
            "is_deleted": c.is_deleted,
            "replies": [],
        }
        for c in comments
    }

    root_comments = []
    for c in comments:
        node = comment_map[c.id]
        parent = comment_map.get(c.parent_id) if c.parent_id is not None else None
        if parent is not None:
            parent["replies"].append(node)
        else:
            root_comments.append(node)

    return root_comments
