class Store:
    def __init__(self):
        self.data = {}

    def save_two(self, first, second, fail=False):
        previous = self.data.copy()
        try:
            self.data["first"] = first
            if fail:
                raise RuntimeError("simulated write failure")
            self.data["second"] = second
        except Exception:
            self.data.clear()
            self.data.update(previous)
            raise
