import logging
import sys
import re

_SENSITIVE_PATTERNS = (
    re.compile(r"(?i)(authorization|password|client_secret|secret|token|cookie)\s*[:=]\s*[^\s,;]+"),
    re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._~-]+"),
)


class RedactingFilter(logging.Filter):
    def filter(self, record):
        message = str(record.getMessage())
        for pattern in _SENSITIVE_PATTERNS:
            message = pattern.sub("[REDACTED]", message)
        record.msg = message
        record.args = ()
        return True

def setup_logger(name: str = "deepguard"):
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.addFilter(RedactingFilter())
        formatter = logging.Formatter(
            '[%(asctime)s] [%(levelname)s] [%(name)s]: %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)
    return logger

logger = setup_logger()
