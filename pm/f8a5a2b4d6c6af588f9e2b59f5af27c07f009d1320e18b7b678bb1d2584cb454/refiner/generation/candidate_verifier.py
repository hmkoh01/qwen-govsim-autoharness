def verify_candidate(current_resource, legal_max_harvest, candidate_harvest):
    return 0 <= candidate_harvest <= legal_max_harvest