"""Export the canonical FastAPI contract from the implemented routes."""

import json
from pathlib import Path

from rakshak_verify.main import app

target = Path(__file__).resolve().parents[1] / "contracts" / "rakshak-verify.openapi.json"
target.write_text(json.dumps(app.openapi(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
print(target)
