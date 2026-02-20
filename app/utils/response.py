from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List, Optional

BEIJING_TZ = timezone(timedelta(hours=8))

def format_datetime(dt: Optional[datetime]) -> Optional[str]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(BEIJING_TZ).strftime('%Y-%m-%d %H:%M:%S')

def format_response(data: Dict[str, Any]) -> Dict[str, Any]:
    datetime_fields = [
        'created_at', 'updated_at', 'last_login', 'used_at', 
        'expires_at', 'last_attempt_at', 'locked_until',
        'vip_expire_time', 'expire_time'
    ]
    
    result = {}
    for key, value in data.items():
        if key in datetime_fields and isinstance(value, datetime):
            result[key] = format_datetime(value)
        else:
            result[key] = value
    return result

def format_list_response(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [format_response(item) for item in items]
