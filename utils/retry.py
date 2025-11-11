import time
import logging
from functools import wraps

logger = logging.getLogger('retry')

def retry(
    max_tries=3,
    delay_seconds=1,
    backoff_factor=2,
    exceptions=(Exception,),
    logger=logger
):
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            mtries, mdelay = max_tries, delay_seconds
            last_exception = None
            while mtries > 0:
                try:
                    return func(*args, **kwargs)
                except exceptions as e:
                    last_exception = e
                    mtries -= 1
                    if mtries == 0:
                        raise
                    logger.warning(
                        f"Retrying {func.__name__} in {mdelay} seconds... "
                        f"({max_tries - mtries}/{max_tries}) due to {str(e)}"
                    )
                    time.sleep(mdelay)
                    mdelay *= backoff_factor
            raise last_exception
        return wrapper
    return decorator 