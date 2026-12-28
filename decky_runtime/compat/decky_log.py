"""Gives Decky plugins a standard Python logger that writes to the plugin's Framey log."""

import logging


class _FrameyHandler(logging.Handler):
    def __init__(self, log):
        super().__init__()
        self._log = log
        self.setFormatter(logging.Formatter("%(message)s"))

    def emit(self, record):
        try:
            # Framey's log knows four levels, so critical is kept as an error.
            if record.levelno >= logging.ERROR:
                write = self._log.error
            elif record.levelno >= logging.WARNING:
                write = self._log.warning
            elif record.levelno >= logging.INFO:
                write = self._log.info
            else:
                write = self._log.debug
            write("%s", self.format(record))
        except Exception:
            self.handleError(record)


def plugin_logger(plugin, log):
    """Registered by name, so the plugin's own child loggers reach the same log."""
    logger = logging.getLogger("framey.decky." + plugin)
    logger.handlers[:] = [_FrameyHandler(log)]
    logger.propagate = False
    logger.setLevel(logging.DEBUG)
    return logger
