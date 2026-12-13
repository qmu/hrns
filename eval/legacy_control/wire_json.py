"""Unambiguous JSON parsing hooks for controller wire protocols."""


def unique_keys(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def reject_constant(_value):
    raise ValueError("nonfinite JSON")
