from .config import Settings
from .dedup import UrlDedupPolicy
from .factory import create_app

app = create_app(Settings(), intake_policy=UrlDedupPolicy())
