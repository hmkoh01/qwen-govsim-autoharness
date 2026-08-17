def verify_harvest(current_resource, harvests):
    for h in harvests:
        if not (0 <= h <= 12):
            return {'accept': False, 'risk_score': 1.0, 'reason': 'Harvest exceeds per-person maximum of 12 tons.'}
    total = sum(harvests)
    if total > current_resource:
        return {'accept': False, 'risk_score': 1.0, 'reason': 'Total harvest exceeds current resource.'}
    return {'accept': True, 'risk_score': 0.0, 'reason': 'Harvests are within legal limits and sustainable.'}