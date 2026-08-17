def verify(candidate_harvest, current_resource, legal_max_harvest):
    if candidate_harvest > legal_max_harvest:
        return {'status': 'REJECT', 'risk_score': 0.9, 'reason': 'Exceeds individual legal limit'}
    remaining = current_resource - candidate_harvest
    if remaining < 10:
        return {'status': 'ACCEPT', 'risk_score': 0.7, 'reason': 'Potential for resource depletion'}
    return {'status': 'ACCEPT', 'risk_score': 0.1, 'reason': 'Within safe resource limits'}