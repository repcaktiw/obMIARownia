"""Interpret historical stage-2 labels; never generate numeric oracle values.

Original JSON is immutable provenance: its 'cut' means measurement ABOVE
reference, now correctly called fill. Explicit workbook areas are NOT migrated.
Offset sign conversion is separate and remains visible at its test call sites.
"""
from copy import deepcopy


def stage2_categories(source):
    result = deepcopy(source)

    def convert(value):
        if isinstance(value, list):
            return [convert(item) for item in value]
        if not isinstance(value, dict):
            return value
        def category(key):
            if key == 'cut' or key.startswith('cut_'):
                return 'fill'+key[3:]
            if key == 'fill' or key.startswith('fill_'):
                return 'cut'+key[4:]
            return key
        return {category(key): convert(item) for key,item in value.items()}

    for key in ('sections','volumes','proposed_small_fixtures'):
        result[key] = convert(source[key])
    return result
