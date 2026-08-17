class Store:
    def __init__(self):
        self.data = {}

    def save_two(self, first, second, fail=False):
        original_data = self.data.copy()
        try:
            self.data["first"] = first
            if fail:
                raise RuntimeError("simulated write failure")
            self.data["second"] = second
        except Exception:
            self.data.clear()
            self.data.update(original_data)
            raise
