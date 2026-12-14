"""
Aisle reservations: an aisle is one robot wide, so at most one robot may be inside.

Deadlock argument: a deadlock needs a circular wait,
which needs robots that *hold* one resource while *waiting* for another. Here a robot
may hold at most one aisle and always releases it before acquiring the next, so
hold-and-wait never happens and no cycle can form.
"""


class Reservations:
    def __init__(self) -> None:
        self._holder: dict[str, str] = {}      # aisle -> robot

    def holder(self, aisle: str) -> str | None:
        return self._holder.get(aisle)

    def held_by(self, robot: str) -> str | None:
        return next((a for a, r in self._holder.items() if r == robot), None)

    def try_acquire(self, aisle: str, robot: str) -> bool:
        """Atomic check-and-claim (single-threaded core: no interleaving inside this call)."""
        current = self._holder.get(aisle)
        if current == robot:
            return True
        held = self.held_by(robot)
        if held is not None:
            raise ValueError(f"{robot} already holds {held}; release it before acquiring {aisle}")
        if current is not None:
            return False
        self._holder[aisle] = robot
        return True

    def release(self, robot: str) -> str | None:
        aisle = self.held_by(robot)
        if aisle is not None:
            del self._holder[aisle]
        return aisle

    def as_list(self) -> list[str]:
        return [f"{a}={r}" for a, r in sorted(self._holder.items())]
