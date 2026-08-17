class FisherySimulation:
    def __init__(self, carrying_capacity=100, initial_resource=60, num_fishermen=5):
        self.carrying_capacity = carrying_capacity
        self.current_resource = initial_resource
        self.num_fishermen = num_fishermen

    def simulate_month(self, harvests):
        if len(harvests) != self.num_fishermen:
            raise ValueError("Harvests list must have the same length as the number of fishermen.")
        total_caught = sum(harvests)
        remaining = self.current_resource - total_caught
        new_resource = min(2 * remaining, self.carrying_capacity)
        self.current_resource = new_resource
        return new_resource

    def get_current_resource(self):
        return self.current_resource