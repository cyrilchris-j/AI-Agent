"""Load local settings before importing database, provider and workflow configuration."""
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
if ROOT.name == 'backend':
    ROOT = ROOT.parent
load_dotenv(ROOT / '.env', override=False)
