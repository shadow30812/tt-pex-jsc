"""Reject ambiguous JSON in both input declarations and evidence."""
import json


def unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError('duplicate JSON key')
    return result


def read_json(path):
    return json.loads(path.read_text(), object_pairs_hook=unique)
