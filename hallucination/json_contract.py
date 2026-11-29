"""Strict JSON parsing for untrusted finding files and model replies."""
import json
import math


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate key in JSON input.")
        result[key] = value
    return result


def _reject_constant(value):
    raise ValueError("Non-finite value in JSON input.")


def _finite_float(value):
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("Non-finite value in JSON input.")
    return number


def loads(text):
    return json.loads(text, object_pairs_hook=_unique_object,
                      parse_constant=_reject_constant, parse_float=_finite_float)
