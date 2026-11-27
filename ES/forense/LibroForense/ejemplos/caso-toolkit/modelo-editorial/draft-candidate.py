def normalize(text):
    """
    Normalize a forensic teaching log string into structured data.
    
    Args:
        text (str): A string containing log lines separated by newlines.
        
    Returns:
        dict: A dictionary with keys 'physical_lines', 'accepted', and 'rejected'.
    """
    physical_lines = text.splitlines()
    accepted = []
    rejected = []
    
    for line_num, line in enumerate(physical_lines, start=1):
        # Skip empty lines if any, though spec implies exactly 5 fields per line
        if not line.strip():
            rejected.append({
                'line': line_num,
                'reason': 'Empty line'
            })
            continue
            
        parts = line.split('|')
        
        # Check if we have exactly 5 fields
        if len(parts) != 5:
            rejected.append({
                'line': line_num,
                'reason': f'Expected 5 fields, got {len(parts)}'
            })
            continue
            
        id_val, time_val, actor_val, action_val, object_val = parts
        
        # Basic validation: ensure no field is empty
        if not all([id_val, time_val, actor_val, action_val, object_val]):
            rejected.append({
                'line': line_num,
                'reason': 'One or more fields are empty'
            })
            continue
            
        accepted.append({
            'id': id_val,
            'time': time_val,
            'actor': actor_val,
            'action': action_val,
            'object': object_val,
            'line': line_num
        })
        
    return {
        'physical_lines': physical_lines,
        'accepted': accepted,
        'rejected': rejected
    }