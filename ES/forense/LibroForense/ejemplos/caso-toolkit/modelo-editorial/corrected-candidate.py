import re
from datetime import datetime, timedelta, timezone

# Constants for valid actions
VALID_ACTIONS = {'read', 'export_requested', 'export_completed'}

# Regex for ID: T followed by at least two digits
ID_PATTERN = re.compile(r'^T\d{2,}$')

# Regex for timestamp components
# YYYY-MM-DDTHH:MM:SS followed by Z or +/-HH:MM
TIMESTAMP_PATTERN = re.compile(
    r'^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(Z|[+-]\d{2}:\d{2})$'
)

def _parse_timestamp(ts_str):
    """
    Parses a timestamp string into a UTC datetime object.
    Returns (datetime_utc, error_reason) tuple.
    error_reason is None if successful.
    """
    match = TIMESTAMP_PATTERN.match(ts_str)
    if not match:
        return None, 'explicit_timezone_required'
    
    year, month, day = int(match.group(1)), int(match.group(2)), int(match.group(3))
    hour, minute, second = int(match.group(4)), int(match.group(5)), int(match.group(6))
    tz_str = match.group(7)
    
    # Validate date components
    try:
        dt_naive = datetime(year, month, day, hour, minute, second)
    except ValueError:
        return None, 'invalid_time'
    
    # Handle timezone
    if tz_str == 'Z':
        dt_utc = dt_naive.replace(tzinfo=timezone.utc)
    else:
        # Parse offset +HH:MM or -HH:MM
        sign = 1 if tz_str[0] == '+' else -1
        tz_hours, tz_minutes = map(int, tz_str[1:].split(':'))
        offset = timedelta(hours=tz_hours, minutes=tz_minutes)
        tz_info = timezone(offset * sign)
        
        # Check if offset is valid (though standard library handles most, we check for sanity)
        if abs(tz_hours) > 23 or abs(tz_minutes) > 59:
            return None, 'invalid_time'
            
        dt_local = dt_naive.replace(tzinfo=tz_info)
        dt_utc = dt_local.astimezone(timezone.utc)
        
    return dt_utc, None

def _split_fields(line):
    """
    Splits a line by '|' respecting backslash escapes.
    Returns (list_of_fields, error_reason) tuple.
    error_reason is None if successful.
    """
    fields = []
    current_field = []
    i = 0
    n = len(line)
    
    while i < n:
        char = line[i]
        if char == '\\':
            if i + 1 >= n:
                return None, 'trailing_escape'
            next_char = line[i + 1]
            if next_char == '|' or next_char == '\\':
                current_field.append(next_char)
                i += 2
            else:
                return None, 'invalid_escape'
        elif char == '|':
            fields.append(''.join(current_field))
            current_field = []
            i += 1
        else:
            current_field.append(char)
            i += 1
    
    # Add the last field
    fields.append(''.join(current_field))
    
    return fields, None

def normalize(text):
    """
    Parses the synthetic log format.
    
    Args:
        text (str): The input text containing log records.
        
    Returns:
        dict: A dictionary with keys 'physical_lines', 'accepted', and 'rejected'.
    """
    lines = text.splitlines()
    physical_lines = len(lines)
    
    accepted = []
    rejected = []
    seen_ids = set()
    
    for line_num, line in enumerate(lines, start=1):
        # Skip empty lines? The spec says "one physical line per record" and "exactly five nonempty fields".
        # If a line is empty, it likely fails field count or empty value checks.
        # Let's process it through the parser.
        
        # 1. Split fields
        fields, split_error = _split_fields(line)
        if split_error:
            rejected.append({'line': line_num, 'reason': split_error})
            continue
            
        # 2. Check field count
        if len(fields) != 5:
            rejected.append({'line': line_num, 'reason': 'field_count'})
            continue
            
        id_str, time_str, actor_str, action_str, object_str = fields
        
        # 3. Check for empty values (actor/object specifically mentioned, but id/time/action also nonempty per spec)
        # Spec: "exactly five nonempty fields"
        if not id_str or not time_str or not actor_str or not action_str or not object_str:
            rejected.append({'line': line_num, 'reason': 'empty_value'})
            continue
            
        # 4. Validate ID
        if not ID_PATTERN.match(id_str):
            rejected.append({'line': line_num, 'reason': 'invalid_id'})
            continue
            
        # 5. Check for duplicate ID
        if id_str in seen_ids:
            rejected.append({'line': line_num, 'reason': 'duplicate_id'})
            continue
            
        # 6. Validate Action
        if action_str not in VALID_ACTIONS:
            rejected.append({'line': line_num, 'reason': 'unknown_action'})
            continue
            
        # 7. Validate and Normalize Timestamp
        dt_utc, time_error = _parse_timestamp(time_str)
        if time_error:
            rejected.append({'line': line_num, 'reason': time_error})
            continue
            
        # 8. All checks passed
        seen_ids.add(id_str)
        
        # Format timestamp as ISO8601 UTC ending with Z
        normalized_time = dt_utc.strftime('%Y-%m-%dT%H:%M:%SZ')
        
        accepted.append({
            'id': id_str,
            'time': normalized_time,
            'actor': actor_str,
            'action': action_str,
            'object': object_str,
            'line': line_num
        })
        
    return {
        'physical_lines': physical_lines,
        'accepted': accepted,
        'rejected': rejected
    }