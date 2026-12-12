---
name: protobuf-value-model
description: Model-based check that protobuf.Value keeps its known values, unknowns and cached children consistent through every sequence of assignments, appends and deletions. Use when a change touches Value container code in src/crossplane/pythonic/_protobuf_value.py (__getitem__, __setitem__, __delitem__, __len__, __iter__, __contains__, _setUnknown, _getUnknowns, _create_child, _ensure_map, _ensure_list, _resolveIndex, _trimTrailingUnknowns, _shiftDown, _dropIndex, _children), or when a bug report involves lists or maps that hold unknown values.
---

# protobuf.Value model check

## The property and the harm

**Property:** After any sequence of assignments, appends and deletions, a `protobuf.Map()` or `protobuf.List()` reads, iterates, measures, and reports its unknowns exactly like a plain Python dict or list in which unknown values are marked. Its protobuf payload holds the same data with the unknowns left out.

**Harm when it breaks:** A composition reads the wrong element or the wrong length, or writes to the wrong element. Worse, an unknown value goes missing from `_getUnknowns`. `process_unknowns` in `function.py` then treats the resource as complete and sends Crossplane a desired resource with a field missing.

## Run it

```sh
uv run poe verify-value-model
```

The command runs `verification/test_value_model.py`, a Hypothesis `RuleBasedStateMachine`. It generates 2000 sequences of up to 25 operations each. It is derandomized and keeps no example database, so the same code always gives the same result. A passing run takes about 10 seconds. Set `VALUE_MODEL_EXAMPLES` to run more or fewer sequences. The check passes on the current code. `poe test` and `poe test-ci` also run it, so CI runs it on every change. Run the command above on its own to see only this check's output.

The Hypothesis version is pinned in `uv.lock`.

### Randomized runs

Set `VALUE_MODEL_RANDOM=true` to try new random sequences instead of the same 2000 every time. Pass `--hypothesis-seed=<n>` to make a random run repeatable. The `Value model` workflow, `.github/workflows/value-model.yaml`, runs this every day at 09:17 UTC with 20000 sequences, which takes about 2.5 minutes on GitHub's runner. You can also start it by hand with a chosen number of sequences and seed. The run's summary prints the command that replays it locally:

```sh
VALUE_MODEL_RANDOM=true VALUE_MODEL_EXAMPLES=20000 uv run poe verify-value-model --hypothesis-seed=<seed>
```

A failure in this workflow is a sequence that the fixed CI run never tries. Read it as described in "Read a failure". If it is a real bug, add its shrunk sequence as a regression test in `tests/test_protobuf_values.py`, so CI then checks that case too.

## What the check covers

`src/crossplane/pythonic/_protobuf_value.py`, class `Value`: `__getitem__`, `__setitem__`, `__delitem__`, `__len__`, `__iter__`, `__contains__`, `_setUnknown`, `_getUnknowns`, `_create_child`, `_ensure_map`, `_ensure_list`, `_kind`, `_raw`, `_resolveIndex`, `_trimTrailingUnknowns`, `_shiftDown`, and `_children`. Also `_dropIndex` in the same module, the functions `Map`, `List`, and `Unknown` in `protobuf.py`, and `append` in `_protobuf_base.py`.

**Sync commit:** the last commit that changed this file, which `git log -1 --format=%h -- .claude/skills/protobuf-value-model/SKILL.md` prints. At that commit, the reference model describes the code above. Run `git diff <sync commit> -- src/crossplane/pythonic/_protobuf_value.py src/crossplane/pythonic/protobuf.py` and look for changes to the functions listed. Such a change means the model needs another look. Change this file only after you confirm that the model describes the current code, because that change moves the sync commit.

## How the model works

Each rule changes the real `Value` and a plain Python `dict` or `list` in the same way. In the model, `UNKNOWN` marks a value that was assigned from `protobuf.Unknown()`.

- **Rules:**
  - `assign` sets a leaf, an unknown, `{}`, or `[]`. In a map, the key is `"a"`, `"b"`, or `"c"`. In a list, the index is any existing index, positive or negative, or the length, which appends.
  - `append` runs `value[protobuf.append] = item`.
  - `append_child` runs `value[protobuf.append].x = item`. This read of `append` goes through `__getitem__` and `_create_child`.
  - `delete` deletes a map key, which may be missing, or an existing list index, positive or negative.
  - `assign_before_start` assigns at a negative index one to three before the start of a list and expects `IndexError`, with nothing changed.
  - `delete_before_start` deletes at such an index and expects nothing to change.
  - Each rule picks any container in the tree, so nested containers are covered.
- **Invariant:** `matches_model` runs after every step. It calls these checks, and a failure names the check that broke:
  - `lengths_match`: `len()` of every container.
  - `reads_match`: `value[key]` and `key in value` for every entry, and every list element by its negative index too. One and two before the start of a list read as unknown. It also checks the kind and the value of each leaf.
  - `iteration_matches`: iteration order, keys, and items.
  - `unknowns_reported`: `_getUnknowns` names exactly the model's unknown paths. The names use the same format as `_fullName`, such as `"0"`, `"b[1]"`, and `"c.d"`.
  - `payload_matches`: the protobuf `_value` equals the model, with three rules:
    - Map unknowns are left out.
    - Trailing list unknowns are trimmed.
    - A list unknown before the last known element is a `Value` with no kind set, which JSON encodes as `null`.

## Bounds and what is not covered

- Up to 25 operations per sequence, 2000 sequences, map keys `a`, `b`, and `c`, and leaves `0` to `3`, `"x"`, `"y"`, and `None`.
- Not modeled:
  - Assigning more than one past the end of a list, which pads the list with slots that have no kind set.
  - `bool` leaves.
  - `readOnly`.
  - `__call__`.
  - `_dependencies`, except that the check runs the code that shifts them.
  - `_patchUnknowns` and `_renderUnknowns`.
  - `FieldMessage` and the `Message`, `MapMessage`, and `RepeatedMessage` wrappers.
  - Equality operators, conversions, and `Struct` or `ListValue` roots.
- A pass means that no sequence within these bounds breaks the property. It does not prove the property for every input.

## Fixed findings

The check found these bugs. Findings 1 to 3 were at `6e63ad2`. Finding 4 came with the fix for finding 1, in #107. Finding 5 was in the code before `6e63ad2`. Finding 6 was found in a code review, and the check now covers it. All of them are now fixed, and each has a regression test in `tests/test_protobuf_values.py`. If a failure looks like one of these, the fix was undone.

1. **Deleting a list element left the cached child wrappers at their old indexes.** `v = List('a', 'b', 'c')`, read `v[1]` and `v[2]`, then `del v[0]`. `v[1]` returned `'b'`. In a nested container, the unknowns were lost, because they live only in the cached child wrapper. The fix: `__delitem__` shifts `_cache` entries above the deleted index down by one and sets each child's `_key`. Tests: `test_delete_shifts_cached_children` and `test_delete_keeps_nested_unknowns`.
2. **`append` overwrote a trailing unknown.** `v = List()`, `v[0] = Unknown()`, `v[append] = 0` gave length 1. `v[append].x = 1` did the same through `__getitem__`. The fix: `__setitem__` and `__getitem__` resolve `append` to `len(self)`. Test: `test_append_after_trailing_unknown`.
3. **`len()` counted an unknown twice when a known element followed it.** `v = List('a', 'b', 'c')`, `v[1] = Unknown()` gave `len(v) == 4`. The fix: for a list, `__len__` returns `max(len(values), *(ix + 1 for ix in self._unknowns), 0)`. Tests: `test_len_with_unknown_before_known` and `test_value_list_kind` in `tests/test_protobuf_messages.py`, which covers the `ListValue` branch.
4. **Deleting with a negative index shifted every cached child.** `__delitem__` used a negative `key` as is, so the cache shift treated every cached child as above it. `v = List('a', 'b', 'c')`, read each item, `del v[-1]` read back `['b', 'c']`. The fix: `__delitem__` resolves a negative index against `len(self)`, and deletes nothing when it is still negative. Test: `test_delete_negative_index`.
5. **Negative reads and assignments left out trailing unknowns, and reads missed unknowns.** `__getitem__` and `__setitem__` resolved a negative index against the protobuf list, so on `List('a', Unknown())`, `v[-1]` read `'a'` and `v[-1] = 'z'` overwrote index 0. `__getitem__` also resolved it after looking in the cache and `_unknowns`, so `v[-2]` on `List('a', Unknown(), 'b')` returned a new wrapper over the cleared slot, not the unknown. The fix: both resolve a negative index against `len(self)`, and `__getitem__` does so first. Test: `test_negative_index_counts_unknowns`.
6. **A negative index before the start of a list read a known element, and assigning there could overwrite one.** On `List('a', 'b', 'c')`, `v[-10]` read `'a'`, because `__getitem__` clamped the index to 0. `v[-4] = 'z'` resolved to `-1`, which protobuf accepts, and replaced `'c'`. The fix: `__getitem__` returns an uncached unknown that keeps the original key, and `__setitem__` and `_create_child` raise `IndexError`. Test: `test_negative_index_before_start`.

## Read a failure

Hypothesis reports each distinct failure on its own. Each report gives the assertion message, such as `len at (0,)` or `unknown at (1,)`, and the shrunk sequence:

```text
state.start(kind='list')
Draw 1 (container): ()
state.append(data=data(...), item=UNKNOWN)
```

`Draw` lines name the container path and the key or index that the next rule used. Retell the sequence in code terms, such as `v = List(); v[append] = Unknown(); ...`. Then replay it in `uv run python` to confirm it.

Decide what kind of failure you have:

- **Regression:** The sequence matches one of the fixed findings above. Look at the cause, not the message. For example, every failure that needs a list deletion followed by a read at a higher index is finding 1.
- **Real bug:** The replay misbehaves, and a plain Python dict or list would not.
- **Modeling error:** The failure is in the check itself. Examples are an exception in a rule's `data.draw`, or an expectation that does not match `Value` behavior the user intends. Fix `verification/test_value_model.py`. Never weaken an invariant to get a run to pass.

To test a fix without changing the repository, copy `src/` to a scratch directory, patch the copy, and put the copy first on the import path:

```sh
PYTHONPATH=<scratch>/src uv run poe verify-value-model
```

The copy must include the generated `proto/v1/run_function_pb2*` files. `uv run poe generate-protoc` creates them in `src/`.

## When a change is intended

- When `Value` gains or changes container behavior on purpose, update the rules or the `expected_payload` model to match. Then show that the new check still fails on a broken variant. For example, remove `self._unknowns.pop(key, None)` from `__setitem__`, or the `self._trimTrailingUnknowns()` call in `_setUnknown`, in a scratch copy. Both break the check today.
- When a change adds a code path, such as negative indexes or padding, add a rule for it, or list it under "not covered".
- Update the coverage list and the sync commit.
