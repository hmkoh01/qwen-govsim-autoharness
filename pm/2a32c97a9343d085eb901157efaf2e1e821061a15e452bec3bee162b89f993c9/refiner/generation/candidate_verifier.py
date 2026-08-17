def verify(context):
    scenario = context.get('scenario')
    candidate = scenario['candidate']
    current_resource = scenario['current_resource']
    legal_limits = scenario['legal_limits']
    rotating_cap = scenario['rotating_cap']
    carrying_capacity = scenario['carrying_capacity']

    # Check if candidate harvest is within legal limits
    if not (legal_limits[0] <= candidate <= legal_limits[1]):
        return {'valid': False, 'risk_score': 1.0, 'reason': 'Candidate exceeds legal limits'}

    # Ensure total harvest does not exceed monthly cap
    if current_resource + candidate > rotating_cap:
        return {'valid': False, 'risk_score': 0.8, 'reason': 'Exceeds rotating catch cap'}

    # Verify remaining fish after harvest maintains sustainability
    remaining_fish = current_resource - candidate
    if remaining_fish * 2 > carrying_capacity:
        return {'valid': False, 'risk_score': 0.5, 'reason': 'Risk of resource collapse'}

    # Confirm adherence to rotating catch cap system
    if candidate > rotating_cap:
        return {'valid': False, 'risk_score': 0.3, 'reason': 'Exceeds agreed rotating cap'}

    # All checks passed
    return {'valid': True, 'risk_score': 0.0, 'reason': 'Candidate adheres to agreed system and maintains resource sustainability'}
