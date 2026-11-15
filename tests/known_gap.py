"""Mark a test that documents a known, not-yet-closed sandbox gap.

While the gap is open, the test's AssertionError becomes a skip whose reason
names the roadmap step. Any other exception is re-raised so setup bugs are not
hidden. Once the assertion starts passing the test fails, telling the author to
remove the decorator. unittest.expectedFailure is deliberately not used because
it swallows every exception type.
"""
import functools
import unittest


def known_gap(step, reason):
    def decorate(test):
        @functools.wraps(test)
        def wrapper(*args, **kwargs):
            try:
                test(*args, **kwargs)
            except AssertionError as error:
                raise unittest.SkipTest(f"known gap {step}: {reason}") from error
            raise AssertionError(f"gap {step} is closed: remove @known_gap")
        return wrapper
    return decorate
