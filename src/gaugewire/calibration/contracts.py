from dataclasses import dataclass


class CalibrationError(ValueError):
    """No usable fixture calibration or statistic."""


@dataclass(frozen=True)
class Quantiles:
    low: int
    center: int
    high: int
    max: int
    population: int
    distinct: int

    def wire(self):
        return {'low': self.low, 'middle': self.center, 'high': self.high,
                'max': self.max, 'population': self.population, 'distinct_bins': self.distinct}


@dataclass(frozen=True)
class FrequencyMass:
    below: int
    at: int
    above: int

    def wire(self):
        return {'below':self.below,'equal':self.at,'above':self.above,'population':self.below+self.at+self.above}
