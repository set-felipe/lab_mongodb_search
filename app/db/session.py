from contextlib import contextmanager
from typing import Iterator


@contextmanager
def get_session() -> Iterator[None]:
    # Placeholder session context for future DB wiring.
    yield None
