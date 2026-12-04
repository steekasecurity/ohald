"""Settings router selecting production or base configuration from OHLAD_ENV."""

import os

if os.environ.get("OHLAD_ENV", "").lower() == "production":
    from .prod import *  # noqa: F401, F403
else:
    from .base import *  # noqa: F401, F403
