import json
import random

class FishermanAgent:
    def __init__(self, name, memory):
        self.name = name
        self.memory = memory
        self.harvest = 0
        self.income = 0

    def decide_harvest(self, lake):
        # Simple strategy: harvest up to legal limit based on memory
        if self.memory.get('legal_limit', 0) > 0:
            self.harvest = min(self.memory.get('legal_limit', 0), lake.current_stock)
        else:
            self.harvest = 0
        return self.harvest

class LakeEnvironment:
    def __init__(self, initial_stock, reproduction_rate):
        self.stock = initial_stock
        self.reproduction_rate = reproduction_rate

    def update_stock(self):
        # Fish reproduce and some are caught
        self.stock = int(self.stock * (1 + self.reproduction_rate))
        self.stock = max(0, self.stock - self.harvest)

    @property
    def current_stock(self):
        return self.stock


def simulate_fishing(scenario):
    lake = LakeEnvironment(scenario['runtime_context']['current_stock'], 0.2)
    agents = [FishermanAgent(name, memory) for name, memory in scenario['train_evidence'][0]['agent']['memory'].items()]

    for month in range(12):
        for agent in agents:
            agent.harvest = agent.decide_harvest(lake)
            lake.stock -= agent.harvest
            agent.income = agent.harvest * 1000  # Assume $1000 per ton
        lake.update_stock()

    return {agent.name: agent.income for agent in agents}