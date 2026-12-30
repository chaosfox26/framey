"""The bounded queue of events that plugin backends send to their pages."""

import collections
import itertools
import time

import fy_proto

EVENT_QUEUE = 256  # More than two seconds of what a worker sends: they can come together.
EVENT_RATE = 250  # The worker itself sends fewer. This holds one that does not keep to it.
EVENT_BYTES = 2 << 20  # What may wait for one plugin, as JSON. The newest event is always kept.
LONG = 16384  # From here on an event waits as JSON, which takes much less memory.


class EventHub:
    def __init__(self, notify, clock=time.monotonic):
        self.notify, self._clock = notify, clock
        self._queues, self._dropped, self._rate, self._bytes = {}, {}, {}, {}
        self._seq = itertools.count()
        self._size = 0
        self._told = False  # Somebody was told that events wait, and has not looked since.

    def _of(self, only, but):
        return [p for p in self._queues if (only is None or p in only) and p not in but]

    def pending(self, only=None, but=()):
        """How many events are waiting to be delivered, of all plugins or `only` of these, and of none in `but`."""
        return sum(len(self._queues[p]) for p in self._of(only, but))

    def put(self, pid, name, payload, dropped=0):
        if not isinstance(dropped, int) or isinstance(dropped, bool) or dropped < 0:
            self._dropped[pid] = self._dropped.get(pid, 0) + 1
            return False
        if dropped:
            self._dropped[pid] = self._dropped.get(pid, 0) + dropped
        text = fy_proto.event_text(name, payload)
        if text is None:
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
        held = self._bytes.get(pid, 0) + len(text)
        while queue and (len(queue) >= EVENT_QUEUE or held > EVENT_BYTES):
            held -= queue.popleft()[3]
            self._size -= 1
            self._dropped[pid] = self._dropped.get(pid, 0) + 1
        self._bytes[pid] = held
        kept = text if len(text) > LONG else payload
        queue.append((next(self._seq), name, kept, len(text)))
        self._size += 1
        if not self._told:
            self._told = True
            self.notify()
        return True

    def take(self, limit=10, only=None, but=()):
        """The oldest ones first, of the same plugins as in pending()."""
        out, self._told = [], False
        while len(out) < limit and self.pending(only, but):
            pid = min(
                (p for p in self._of(only, but) if self._queues[p]),
                key=lambda p: self._queues[p][0][0],
            )
            _, name, payload, size = self._queues[pid].popleft()
            if size > LONG:
                payload = fy_proto.loads(payload)
            self._size -= 1
            self._bytes[pid] -= size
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

    def clear(self, pid=None, keep=()):
        """Of one plugin, or of all but those to `keep`."""
        self._told = False
        if pid is None and keep:
            for it in {*self._queues, *self._dropped, *self._rate} - {*keep}:
                self.clear(it)
            return
        if pid is None:
            self._queues.clear()
            self._dropped.clear()
            self._rate.clear()
            self._bytes.clear()
            self._size = 0
            return
        self._size -= len(self._queues.pop(pid, ()))
        self._dropped.pop(pid, None)
        self._rate.pop(pid, None)
        self._bytes.pop(pid, None)
