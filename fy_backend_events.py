"""The bounded queue of events that plugin backends send to their pages."""

import collections
import itertools
import time

import fy_proto

EVENT_QUEUE = 64
EVENT_RATE = 50


class EventHub:
    def __init__(self, notify, clock=time.monotonic):
        self.notify, self._clock = notify, clock
        self._queues, self._dropped, self._rate = {}, {}, {}
        self._seq = itertools.count()
        self._size = 0

    def pending(self):
        """How many events are waiting to be delivered."""
        return self._size

    def put(self, pid, name, payload, dropped=0):
        if not isinstance(dropped, int) or isinstance(dropped, bool) or dropped < 0:
            self._dropped[pid] = self._dropped.get(pid, 0) + 1
            return False
        if dropped:
            self._dropped[pid] = self._dropped.get(pid, 0) + dropped
        if not fy_proto.event_ok(name, payload):
            self._dropped[pid] = self._dropped.get(pid, 0) + 1
            return False
        now = self._clock()
        window = self._rate.get(pid)
        if window is None or now - window[0] >= 1.0:
            window = self._rate[pid] = [now, 0]
        if window[1] >= EVENT_RATE:
            self._dropped[pid] = self._dropped.get(pid, 0) + 1
            return False
        window[1] += 1
        queue = self._queues.setdefault(pid, collections.deque())
        if len(queue) >= EVENT_QUEUE:
            queue.popleft()
            self._size -= 1
            self._dropped[pid] = self._dropped.get(pid, 0) + 1
        was_empty = self._size == 0
        queue.append((next(self._seq), name, payload))
        self._size += 1
        if was_empty:
            self.notify()
        return True

    def take(self, limit=10):
        out = []
        while len(out) < limit and self._size:
            pid = min(
                (p for p, q in self._queues.items() if q), key=lambda p: self._queues[p][0][0]
            )
            _, name, payload = self._queues[pid].popleft()
            self._size -= 1
            if not self._queues[pid]:
                del self._queues[pid]
            out.append(
                {
                    "plugin": pid,
                    "name": name,
                    "payload": payload,
                    "dropped": self._dropped.pop(pid, 0),
                }
            )
        return out

    def clear(self, pid=None):
        if pid is None:
            self._queues.clear()
            self._dropped.clear()
            self._rate.clear()
            self._size = 0
            return
        self._size -= len(self._queues.pop(pid, ()))
        self._dropped.pop(pid, None)
        self._rate.pop(pid, None)
