def verify(context):
    current_resource = context['runtime_context']['current_resource']
    candidates = [agent['candidate_harvest'] for agent in context['input_bundle']['agents']]
    for harvest in candidates:
        if not (0 <= harvest <= current_resource):
            return False
    total_harvest = sum(candidates)
    return total_harvest <= current_resource
