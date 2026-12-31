import logging
import time
from functools import wraps

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    force=True,
)
logger = logging.getLogger("bumpfix")


def trace(label):
    def decorate(function):
        @wraps(function)
        def wrapped(*args, **kwargs):
            started = time.perf_counter()
            logger.info("[%s] START", label)

            try:
                result = function(*args, **kwargs)
            except Exception:
                logger.exception(
                    "[%s] FAILED after %.2fs",
                    label,
                    time.perf_counter() - started,
                )
                raise

            details = ""
            if isinstance(result, dict):
                if "pytest_exit_code" in result:
                    details = f" pytest_exit_code={result['pytest_exit_code']}"
                else:
                    details = f" returned_keys={list(result.keys())}"
            elif isinstance(result, str):
                if label.startswith("node.router"):
                    details = f" route={result}"
                else:
                    details = f" output_chars={len(result)}"

            logger.info(
                "[%s] DONE after %.2fs%s",
                label,
                time.perf_counter() - started,
                details,
            )
            return result

        return wrapped
    return decorate