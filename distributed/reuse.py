"""Cache only the previous endpoint field for a consecutive KDK step."""
import numpy as np


class EndpointFields:
    def __init__(self, solve):
        self.solve=solve
        self.saved=None
        self.hits=0

    def __call__(self,parts,stage):
        if stage=='deposit-start' and self.saved is not None:
            previous,fields=self.saved
            self.saved=None
            if len(previous)==len(parts) and all(
                np.array_equal(x,s.x) and np.array_equal(ids,s.ids) and np.array_equal(mass,s.mass)
                for (x,ids,mass),s in zip(previous,parts)):
                self.hits+=1
                return fields
        fields=self.solve(parts,stage)
        if stage=='deposit-end':
            self.saved=([(s.x.copy(),s.ids.copy(),s.mass.copy()) for s in parts],fields)
        return fields
