import os
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))
# default env for collection
os.environ.setdefault("DATA_DIR", str(Path.cwd() / "data_test"))
os.environ.setdefault("APP_USERNAME", "your-username")
os.environ.setdefault("APP_PASSWORD", "change-me")
os.environ.setdefault("LLM_API_KEY", "")
