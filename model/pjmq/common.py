"""Small helpers shared across the pipeline."""

import re


def queue_era(q_id):
    """'old' = single-letter queues A..T (late 1990s-2000s); everything else 'new'."""
    return "old" if re.match(r"^[A-T](?![A-Z])", str(q_id)) else "new"


class Tee:
    """Mirror stdout to the report file."""
    def __init__(self, *streams):
        self.streams = streams

    def write(self, data):
        for s in self.streams:
            s.write(data)

    def flush(self):
        for s in self.streams:
            s.flush()
