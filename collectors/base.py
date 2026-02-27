from abc import ABC, abstractmethod
from typing import List

from schemas import RawPostCreate


class BaseCollector(ABC):
    source_name: str

    @abstractmethod
    def collect(self, query: str, max_results: int) -> List[RawPostCreate]:
        """Fetch posts matching query. Returns normalized RawPostCreate list."""
        ...
