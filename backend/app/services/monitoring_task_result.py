"""Results reported by one monitoring task execution."""

from dataclasses import dataclass


@dataclass(frozen=True)
class MonitoringTaskResult:
    attempted: int = 0
    succeeded: int = 0
    failed: int = 0

    def __post_init__(self) -> None:
        counts = (self.attempted, self.succeeded, self.failed)
        if any(type(value) is not int or value < 0 for value in counts):
            raise ValueError("Monitoring counts must be non-negative integers")
        if self.succeeded + self.failed != self.attempted:
            raise ValueError("Monitoring result counts do not match")
