from dataclasses import dataclass


MAX_BODY = 6_000_000


@dataclass(frozen=True)
class Reply:
    status: int
    body: dict
