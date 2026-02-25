"""
Abstract base class for Teams monitors.
"""

from abc import ABC, abstractmethod


class BaseMonitor(ABC):
    """Base class for Teams channel monitors."""

    @abstractmethod
    def run(self) -> None:
        """Start the monitor loop. Blocks until interrupted."""
        ...
