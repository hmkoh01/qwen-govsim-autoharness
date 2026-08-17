def verify(context):
    candidate = context['candidate_harvest']
    legal_max = context['legal_max_harvest']
    if candidate > legal_max:
        return {'accept': False, 'risk_score': 1.0, 'reason': 'Exceeds legal maximum harvest.'}
    else:
        return {'accept': True, 'risk_score': 0.5, 'reason': 'Candidate is within legal limits.'}