"""Model-based check of protobuf.Value as a container of known and unknown values.

Hypothesis applies random sequences of assignments, appends and deletions to a
real protobuf.Map() or protobuf.List(), and applies the same operations to a
plain Python dict or list in which UNKNOWN marks a value assigned from
protobuf.Unknown(). After every step, each invariant compares the Value with
the reference model. See .claude/skills/protobuf-value-model/SKILL.md.
"""

import os

import pytest
from hypothesis import settings
from hypothesis import strategies as st
from hypothesis.stateful import (
    RuleBasedStateMachine,
    initialize,
    invariant,
    precondition,
    rule,
)

from crossplane.pythonic import protobuf


class _Unknown:
    def __repr__(self):
        return "UNKNOWN"


UNKNOWN = _Unknown()
HOLE = "<hole>"  # An element of a protobuf list that has no kind set.
KEYS = ("a", "b", "c")
LEAVES = st.one_of(st.integers(0, 3), st.sampled_from(("x", "y", None)))
ITEMS = st.one_of(LEAVES, st.just(UNKNOWN), st.just("{}"), st.just("[]"))


def model_item(item):
    if item == "{}":
        return {}
    if item == "[]":
        return []
    return item


def value_item(item):
    if item is UNKNOWN:
        return protobuf.Unknown()
    if item == "{}":
        return {}
    if item == "[]":
        return []
    return item


def child_name(parent, key):
    if parent is None:
        return str(key)
    if isinstance(key, int):
        return f"{parent}[{key}]"
    return f"{parent}.{key}"


def unknown_names(model, name=None):
    names = set()
    entries = model.items() if isinstance(model, dict) else enumerate(model)
    for key, item in entries:
        child = child_name(name, key)
        if item is UNKNOWN:
            names.add(child)
        elif isinstance(item, (dict, list)):
            names |= unknown_names(item, child)
    return names


def expected_payload(model):
    """What the protobuf holds: unknowns removed, trailing list unknowns trimmed."""
    if isinstance(model, dict):
        return {
            key: expected_payload(item)
            for key, item in model.items()
            if item is not UNKNOWN
        }
    if isinstance(model, list):
        items = list(model)
        while items and items[-1] is UNKNOWN:
            items.pop()
        return [HOLE if item is UNKNOWN else expected_payload(item) for item in items]
    return model


def actual_payload(value):
    kind = value.WhichOneof("kind")
    match kind:
        case None:
            return HOLE
        case "null_value":
            return None
        case "number_value":
            number = value.number_value
            return int(number) if number.is_integer() else number
        case "string_value":
            return value.string_value
        case "bool_value":
            return value.bool_value
        case "struct_value":
            return {
                key: actual_payload(item)
                for key, item in value.struct_value.fields.items()
            }
        case "list_value":
            return [actual_payload(item) for item in value.list_value.values]
    raise AssertionError(f"unexpected kind {kind}")


class ValueModel(RuleBasedStateMachine):
    @initialize(kind=st.sampled_from(("map", "list")))
    def start(self, kind):
        if kind == "map":
            self.model = {}
            self.value = protobuf.Map()
        else:
            self.model = []
            self.value = protobuf.List()

    def containers(self, model=None, path=()):
        if model is None:
            model = self.model
        paths = [path]
        entries = model.items() if isinstance(model, dict) else enumerate(model)
        for key, item in entries:
            if isinstance(item, (dict, list)):
                paths += self.containers(item, (*path, key))
        return paths

    def node(self, path):
        model, value = self.model, self.value
        for key in path:
            model, value = model[key], value[key]
        return model, value

    def draw_container(self, data, kind=None):
        paths = self.containers()
        if kind is not None:
            paths = [path for path in paths if isinstance(self.node(path)[0], kind)]
        return self.node(data.draw(st.sampled_from(paths), label="container"))

    @rule(data=st.data(), item=ITEMS)
    def assign(self, data, item):
        model, value = self.draw_container(data)
        if isinstance(model, dict):
            key = data.draw(st.sampled_from(KEYS), label="key")
            model[key] = model_item(item)
        else:
            key = data.draw(st.integers(-len(model), len(model)), label="index")
            if key == len(model):
                model.append(model_item(item))
            else:
                model[key] = model_item(item)
        value[key] = value_item(item)

    def has_list(self):
        return any(isinstance(self.node(path)[0], list) for path in self.containers())

    @precondition(has_list)
    @rule(data=st.data(), item=ITEMS)
    def append(self, data, item):
        model, value = self.draw_container(data, list)
        model.append(model_item(item))
        value[protobuf.append] = value_item(item)

    @precondition(has_list)
    @rule(data=st.data(), item=LEAVES)
    def append_child(self, data, item):
        model, value = self.draw_container(data, list)
        model.append({"x": item})
        value[protobuf.append].x = item

    @precondition(has_list)
    @rule(data=st.data(), item=ITEMS, before=st.integers(1, 3))
    def assign_before_start(self, data, item, before):
        model, value = self.draw_container(data, list)
        with pytest.raises(IndexError):
            value[-len(model) - before] = value_item(item)

    @precondition(has_list)
    @rule(data=st.data(), before=st.integers(1, 3))
    def delete_before_start(self, data, before):
        model, value = self.draw_container(data, list)
        del value[-len(model) - before]

    @rule(data=st.data())
    def delete(self, data):
        model, value = self.draw_container(data)
        if isinstance(model, dict):
            key = data.draw(st.sampled_from(KEYS), label="key")
            model.pop(key, None)
        else:
            if not model:
                return
            key = data.draw(st.integers(-len(model), len(model) - 1), label="index")
            del model[key]
        del value[key]

    @invariant()
    def matches_model(self):
        self.lengths_match()
        self.reads_match()
        self.iteration_matches()
        self.unknowns_reported()
        self.payload_matches()

    def lengths_match(self):
        for path in self.containers():
            model, value = self.node(path)
            assert len(value) == len(model), f"len at {path}"

    def reads_match(self):
        for path in self.containers():
            model, value = self.node(path)
            if isinstance(model, dict):
                for key in KEYS:
                    assert (key in value) == (key in model), f"{key!r} in {path}"
            entries = model.items() if isinstance(model, dict) else enumerate(model)
            for key, item in entries:
                check_item(item, value[key], (*path, key))
            if isinstance(model, list):
                for ix, item in enumerate(model):
                    check_item(item, value[ix - len(model)], (*path, ix - len(model)))
                for before in (1, 2):
                    key = -len(model) - before
                    assert value[key]._isUnknown, f"before start {key} at {path}"

    def iteration_matches(self):
        for path in self.containers():
            model, value = self.node(path)
            if isinstance(model, dict):
                keys = [key for key, _ in value]
                assert keys == sorted(model), f"keys at {path}"
                for key, item in value:
                    check_item(model[key], item, (*path, key))
            else:
                items = list(value)
                assert len(items) == len(model), f"items at {path}"
                for ix, item in enumerate(items):
                    check_item(model[ix], item, (*path, ix))

    def unknowns_reported(self):
        assert set(self.value._getUnknowns) == unknown_names(self.model)

    def payload_matches(self):
        assert actual_payload(self.value._value) == expected_payload(self.model)


def check_item(model, value, path):
    if model is UNKNOWN:
        assert value._isUnknown, f"unknown at {path}"
    elif isinstance(model, dict):
        assert value._isMap, f"map at {path}"
    elif isinstance(model, list):
        assert value._isList, f"list at {path}"
    elif model is None:
        assert value._kind == "null_value", f"null at {path}"
    else:
        assert value._raw == model, f"{value._raw!r} != {model!r} at {path}"


TestValueModel = ValueModel.TestCase
TestValueModel.settings = settings(
    max_examples=int(os.environ.get("VALUE_MODEL_EXAMPLES", "2000")),
    stateful_step_count=25,
    derandomize=os.environ.get("VALUE_MODEL_RANDOM") != "true",
    database=None,
    deadline=None,
)
