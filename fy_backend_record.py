"""What the supervisor knows about one plugin backend: its process, its calls and why it stopped."""

import collections
import itertools


class Record:
    def __init__(self, pid):
        self.pid = pid
        self.dir = self.meta = self.lim = None
        self.state = "stopped"
        self.proc = self.os_pid = self.exited = self.timer = self.stopper = None
        self.ids = itertools.count(1)
        self.pending, self.waiters = {}, collections.deque()
        self.host_tasks = set()
        self.takers = {}  # by call: who takes its answer in parts
        self.inflight = 0
        self.cut_short = False  # it last stopped early, for a plugin that had waited for room
        self.renewing = False  # Framey itself starts it again, because it ran out of memory
        self.replaced = False  # its plugin gets a new program, which takes the calls that wait
        self.checks = set()  # waiters that are only Framey's own check
        self.told = 0  # jobs no call waits for, as the worker reports
        self.program = None  # (number, name) of a program it runs, as last looked up
        self.open = 0  # jobs that run on after their call has answered, as the worker reports
        self.errors = self.short = None  # its error output; what was said when memory ran out
        self.grown = collections.deque()  # when it was given more memory lately
        self.start = None
        self.renew = False  # to be started again, because it ran out of memory
        self.starting = self.stopping = False
        self.uninstalling = False
        self.epoch = 0
        self.boot = None
        self.stop_reason = None
        self.resting = self.evicted = self.deaf = False
        self.crashes = collections.deque()
        self.crash_total = self.calls = self.used = 0
        self.last_error = self.last_used = self.limits_applied = self.limits_reason = self.why = (
            None
        )
        self.note = None  # why Framey itself rested this backend, in words

    @property
    def jobs(self):
        return self.told + (self.program is not None)  # what no call waits for: it rests last
