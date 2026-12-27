"""Run four synthetic reconnects offline. No credentials, model or channel needed."""
from pathlib import Path
import json
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from weflow.orchestration.reconnect_trace import sample_reconnect
    print(json.dumps(sample_reconnect(), indent=2))
