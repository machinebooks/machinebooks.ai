def verify(receipt, claims):
    """
    Verify claims against receipt evidence.
    
    Args:
        receipt: dict with 'received_evidence' key mapping IDs to evidence objects.
        claims: list of dicts with 'id', 'path' (list of field names), and 'equals' (scalar JSON value).
    
    Returns:
        dict with 'passed', 'total', 'all_supported', and 'results'.
    """
    if not claims:
        return {
            'passed': 0,
            'total': 0,
            'all_supported': False,
            'results': []
        }
    
    received_evidence = receipt.get('received_evidence', {})
    results = []
    passed_count = 0
    
    for claim in claims:
        claim_id = claim.get('id')
        path = claim.get('path', [])
        expected_value = claim.get('equals')
        
        # Check if evidence exists for this ID
        if claim_id not in received_evidence:
            results.append({
                'id': claim_id,
                'passed': False,
                'reason': 'Evidence ID not found in receipt'
            })
            continue
        
        evidence = received_evidence[claim_id]
        
        # Traverse the path through the evidence object
        current = evidence
        field_not_found = False
        
        for field in path:
            if isinstance(current, dict):
                if field in current:
                    current = current[field]
                else:
                    field_not_found = True
                    break
            else:
                # Cannot traverse further if current is not a dict
                field_not_found = True
                break
        
        if field_not_found:
            results.append({
                'id': claim_id,
                'passed': False,
                'reason': 'Field path not found in evidence'
            })
            continue
        
        # Check exact value and type equality
        if current == expected_value and type(current) == type(expected_value):
            passed_count += 1
            results.append({
                'id': claim_id,
                'passed': True,
                'reason': 'Claim verified'
            })
        else:
            results.append({
                'id': claim_id,
                'passed': False,
                'reason': 'Value or type mismatch'
            })
    
    total = len(claims)
    all_supported = (passed_count == total)
    
    return {
        'passed': passed_count,
        'total': total,
        'all_supported': all_supported,
        'results': results
    }