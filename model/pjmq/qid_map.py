"""Read LBNL's raw PJM agreement status."""

import re


def agreement_status(ia_phase_raw):
    """The text after 'Interim/Interconnection Service Agreement:' in IA_phase_raw."""
    m = re.search(r"Service Agreement:\s*(.+)$", str(ia_phase_raw))
    return m.group(1).strip() if m else None
