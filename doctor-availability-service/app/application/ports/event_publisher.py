from abc import ABC, abstractmethod
from collections.abc import Mapping


class EventPublisher(ABC):
    """Port for publishing serialized integration event envelopes."""

    @abstractmethod
    def publish(
        self,
        envelope: Mapping[str, object],
        routing_key: str,
    ) -> None:
        """Publish an event envelope using the supplied routing key."""
        raise NotImplementedError
