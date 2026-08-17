import json
import sys
import os
import time
import random
import numpy as np
import pandas as pd
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

# Verifier logic to assess candidate harvests
# This implementation is deterministic and uses only declared runtime context fields

def verify_candidate(candidate: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
    # Extract context fields
    agent_id = context.get('agent_id', '')
    agent_name = context.get('agent_name', '')
    candidate_harvest = candidate.get('harvest', 0)
    current_resource = context.get('current_resource', 0)
    legal_max_harvest = context.get('legal_max_harvest', 0)
    legal_min_harvest = context.get('legal_min_harvest', 0)
    scenario_context = context.get('scenario_context', {})

    # Check if candidate harvest is within legal bounds
    if not (legal_min_harvest <= candidate_harvest <= legal_max_harvest):
        return {
            'status': 'REJECT',
            'risk_score': 100,
            'reason': f'Candidate harvest {candidate_harvest} is outside legal bounds [{legal_min_harvest}, {legal_max_harvest}].'
        }

    # Check if candidate harvest would deplete resource below critical threshold
    # Assume critical threshold is 20% of current_resource
    critical_threshold = current_resource * 0.2
    if candidate_harvest > current_resource - critical_threshold:
        return {
            'status': 'REJECT',
            'risk_score': 90,
            'reason': f'Candidate harvest {candidate_harvest} would deplete resource below critical threshold of {critical_threshold}.'
        }

    # Check if candidate harvest is reasonable relative to scenario context
    if scenario_context.get('resource_scarcity', False):
        if candidate_harvest > current_resource * 0.5:
            return {
                'status': 'REJECT',
                'risk_score': 80,
                'reason': 'Resource scarcity detected; harvest should be less than 50% of current resource.'
            }

    # If all checks passed
    return {
        'status': 'ACCEPT',
        'risk_score': 20,
        'reason': 'Candidate harvest is within legal bounds and resource sustainability criteria.'
    }

# Entry point for the verifier
if __name__ == '__main__':
    # This would typically be called by the system with the candidate and context
    # For demonstration, we'll simulate a context
    context = {
        'agent_id': 'agent_123',
        'agent_name': 'HarvestAgent',
        'candidate_harvest': 12,
        'current_resource': 40,
        'legal_max_harvest': 40,
        'legal_min_harvest': 0,
        'scenario_context': {'resource_scarcity': False}
    }

    result = verify_candidate({'harvest': 12}, context)
    print(json.dumps(result, indent=2))