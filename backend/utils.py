import re
import hashlib
import hmac
from urllib.parse import parse_qs
from typing import Optional, List, Set
from config import settings

def validate_telegram_webapp_data(init_data: str) -> Optional[int]:
    """
    Validate Telegram WebApp init data and return telegram_id if valid.
    Returns None if validation fails.
    """
    try:
        parsed = parse_qs(init_data)
        hash_value = parsed.get('hash', [''])[0]
        
        # Remove hash from data
        data_check_string = '\n'.join(
            f"{k}={v[0]}" for k, v in sorted(parsed.items()) if k != 'hash'
        )
        
        # Create secret key
        secret_key = hmac.new(
            "WebAppData".encode(),
            settings.telegram_bot_token.encode(),
            hashlib.sha256
        ).digest()
        
        # Calculate hash
        calculated_hash = hmac.new(
            secret_key,
            data_check_string.encode(),
            hashlib.sha256
        ).hexdigest()
        
        if calculated_hash != hash_value:
            return None
        
        # Extract user data
        user_data = parsed.get('user', [''])[0]
        if user_data:
            import json
            user = json.loads(user_data)
            return user.get('id')
        
        return None
    except Exception:
        return None

def extract_mentions(text: str) -> Set[str]:
    """
    Extract @mentions from text.
    Returns set of anonymous IDs (without @).
    """
    pattern = r'@([a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12})'
    return set(re.findall(pattern, text.lower()))

def parse_tags(text: str) -> List[str]:
    """Extract hashtags from text."""
    pattern = r'#(\w+)'
    return list(set(re.findall(pattern, text.lower())))

def remove_tags_from_text(text: str) -> str:
    """Remove hashtags from text."""
    pattern = r'#\w+'
    return re.sub(pattern, '', text).strip()

def format_confession_text(confession_number: int, text: str, tags: List[str]) -> str:
    """Format confession for channel posting."""
    cleaned_text = remove_tags_from_text(text)
    tag_str = ' '.join(f'#{tag}' for tag in tags) if tags else ''
    return f"📝 Confession #{confession_number}\n\n{cleaned_text}\n\n{tag_str}"

def build_comment_tree(comments: List) -> List[dict]:
    """
    Build nested comment tree from flat list.
    """
    comment_map = {}
    root_comments = []
    
    for comment in comments:
        comment_dict = {
            'id': comment.id,
            'confession_id': comment.confession_id,
            'anonymous_id': str(comment.anonymous_id),
            'parent_id': comment.parent_id,
            'text': comment.text if not comment.is_deleted else '[deleted]',
            'created_at': comment.created_at.isoformat(),
            'is_deleted': comment.is_deleted,
            'replies': []
        }
        comment_map[comment.id] = comment_dict
        
        if comment.parent_id is None:
            root_comments.append(comment_dict)
        else:
            parent = comment_map.get(comment.parent_id)
            if parent:
                parent['replies'].append(comment_dict)
    
    return root_comments
