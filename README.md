# Queue Outlook

Queue Outlook forecasts what happens to projects in PJM's interconnection queue. For every active project it gives the probability, quarter by quarter for up to 10 years, of signing an interconnection agreement, withdrawing, reaching commercial operation, or still waiting. It models PJM's transition-cycle decision points explicitly. A local website shows the whole queue's outlook, one or two projects' odds and next decision point, and what a delay to commercial operation would cost a project.

**Status:** Cal Poly MSBA GSB 5598 industry project for Amplytico, Group 2. The engagement ended in December 2026. The repository is unmaintained and provided as-is.

## Quick start

Needs Python 3.9 (3.9.6 tested) and Node.js 20. Tested on macOS.

```bash
git clone https://github.com/julian-ignatov/pjm-queue-waste.git
cd pjm-queue-waste
scripts/setup.sh      # Python environment, website packages, model check
scripts/run_demo.sh   # starts the engine and the website
```

Then open http://localhost:3000.

## Documentation

Full documentation: [`docs/APPENDIX.md`](docs/APPENDIX.md) (PDF: [`docs/APPENDIX.pdf`](docs/APPENDIX.pdf)): install and configuration, rebuilding and verifying the model, the code, the data, the model specification, validation, and how to maintain it.

## License and data

Code: MIT License, see [`LICENSE`](LICENSE). Data files keep their own licenses, see [`DATA_ATTRIBUTION.md`](DATA_ATTRIBUTION.md) and [`data/MANIFEST.csv`](data/MANIFEST.csv).

Interconnection queue data: Lawrence Berkeley National Laboratory and GridTracker, *Queued Up: 2026 Edition* ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)), modified with IA dates recovered from FERC filings.
