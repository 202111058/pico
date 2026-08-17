class Store:
    def __init__(self):
        self.data = {}

    def save_two(self, first, second, fail=False):
        if fail:
            raise RuntimeError("simulated write failure")
        self.data["first"] = first
        self.data["second"] = second
