"""Backends for the supported router families."""

import time

from ..i18n import tr


def not_this_router(brand):
    return tr('The device at this address did not answer like a {brand} router. Check the model and the address.', brand=brand)


def toggle_mobile_data(switch, wait_for_drop, fatal):
    """Mobile data off, then on. The "on" half always runs, with retries: an error in between must not
    leave the house without internet. Errors in fatal (a dead or refused session) go to the caller at once."""
    off_error = None
    try:
        switch('0')
    except fatal:
        raise
    except Exception as e:
        off_error = e  # a timed-out "off" may still have reached the router
    else:
        try:
            wait_for_drop()
        except Exception:
            pass
    for attempt in range(4):
        try:
            switch('1')
            break
        except fatal:
            raise
        except Exception:
            if attempt == 3:
                raise
            time.sleep(2)
    if off_error is not None:
        raise off_error
