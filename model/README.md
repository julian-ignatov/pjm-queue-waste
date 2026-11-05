# Model pipeline

Stubs for now. The real code arrives in a later ticket.

Run order:

    build_panel → stage_model → export

Inputs:

- **LBNL "Queued Up" xlsx:** the path is set with a CLI argument. The file is not committed (see the root README for the download).
- **FERC IA patch CSV:** interconnection agreement dates that patch the LBNL data.

`export.py` writes the JSON files the site reads to `../data/`.

## Setup

    python3 -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt
