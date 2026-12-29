"""What a plugin is told about a change in a folder. Written from watchdog's public description."""


class FileSystemEvent:
    def __init__(self, src_path, event_type="", is_directory=False):
        self.src_path, self.event_type, self.is_directory = src_path, event_type, is_directory


class FileSystemEventHandler:
    """A plugin overrides the methods that it wants to hear from."""

    def dispatch(self, event):
        self.on_any_event(event)
        getattr(self, "on_" + event.event_type)(event)

    def on_any_event(self, event):
        pass

    def on_created(self, event):
        pass

    def on_modified(self, event):
        pass

    def on_deleted(self, event):
        pass
