class Store:
    def __init__(self):
        self.data = {}

    def save_two(self, first, second, fail=False):
        snapshot = dict(self.data)
        self.data["first"] = first
        self.data["second"] = second
        if fail:
            self.data = snapshot
            raise RuntimeError("simulated write failure")
