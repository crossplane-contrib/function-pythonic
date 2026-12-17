# Values and messages

Every Kubernetes field that you read or write is a wrapper from the `crossplane.pythonic.protobuf` module. Attributes and keys are the same, so these lines read one field:

```python
region = self.spec.network.region
region = self.spec["network"]["region"]
```

Use keys for names that are not Python identifiers, such as `metadata.annotations["example.org/team"]`.

A missing field reads as an unknown instead of raising an error. Writing a field creates its parents:

```python
from crossplane.pythonic import List, Map, append

vpc.spec.forProvider.tags.team = "network"  # creates forProvider and tags
vpc.spec.forProvider.tags = Map(team="network")  # replaces all tags
vpc.spec.forProvider(region="us-east-1")  # clears forProvider, then sets region

pod.spec.containers[0].name = "app"  # creates the list and its first item
pod.spec.containers[append].name = "sidecar"  # adds an item
pod.spec.containers[0].args = List("--verbose")

del vpc.spec.forProvider.tags.team
```

To get text, use `format` with `yaml`, `json`, `jsonc` (compact JSON), or `protobuf`. `str` returns YAML for a map or a list:

```python
policy = format(Map(Version="2012-10-17"), "json")
```

## Top-level helpers

- `Map(**kwargs) -> Value`
- `List(*args) -> Value`
- `Unknown() -> Value`
- `Yaml(string, readOnly=None) -> Value`
- `YamlAll(string, readOnly=None) -> Value`
- `Json(string, readOnly=None) -> Value`
- `B64Encode(string) -> str`
- `B64Decode(string) -> str`

Notes:
- `Yaml`, `YamlAll`, `Json`, `B64Encode`, and `B64Decode` accept `FieldMessage` and
  `Value` inputs and convert them via `str(...)`.
- `append` is defined as `sys.maxsize` and is used as a sentinel index for appending
  list/repeated values.

## `Message`

Wraps a protobuf message descriptor + instance.

Core behavior:
- Field access: `obj.field` and `obj['field']`.
- Missing branch reads return wrappers containing unknown values.
- Writes auto-create parents as needed.
- `obj()` clears the message and optionally sets fields via kwargs.
- Iteration yields `(field_name, wrapped_value)` over descriptor fields.
- Supports `bool`, `len`, `contains`, `iter`, `hash`, `==`, `str`, `format`.

Formatting:
- `format(obj, 'yaml')` (default), `format(obj, 'json')`, `format(obj, 'jsonc')`,
  `format(obj, 'protobuf')`.

## `MapMessage`

Wraps protobuf map fields.

Core behavior:
- Access with `obj[key]` / `obj.key` (string keys).
- `obj()` clears map and can repopulate via kwargs.
- Unknown assignments remove entries.
- Iteration yields sorted `(key, wrapped_value)`.

## `RepeatedMessage`

Wraps repeated protobuf fields.

Core behavior:
- Index access with `obj[ix]` (supports negative indices).
- Append by index sentinel: `obj[append]`.
- `obj()` clears list and repopulates from args.
- `append(message)` appends and returns wrapped element.
- Iteration yields wrapped values in index order.

## `FieldMessage`

Wraps scalar protobuf fields.

Core behavior:
- Unknown scalar values remain non-throwing placeholders.
- Supports conversions: `bytes`, `str`, `int`, `float`, `format`.
- An unknown converts as shown in [Truthiness and conversions](#truthiness-and-conversions).

## `Value`

Wraps protobuf `struct_pb2.Value`, `Struct`, and `ListValue`.

Supported kinds:
- `struct_value`, `Struct`
- `list_value`, `ListValue`
- `string_value`
- `number_value`
- `bool_value`
- `null_value`
- `Unknown`

Core behavior:
- Dynamic map/list access and mutation with unknown-safe traversal.
- Attribute access maps to key access.
- List indexes may be negative, and `obj[append]` appends. A negative index
  before the start of the list, such as `obj[-4]` on three items, reads as an
  unknown, the same as any other missing value. Assigning there, directly or
  through that unknown (`obj[-4].a = 1`), raises `IndexError`, and deleting
  there does nothing.
- `obj()` resets to empty and repopulates from args/kwargs.
- Tracks:
  - `_getUnknowns`: map from destination path to unknown source path.
  - `_getDependencies`: map from destination path to dependency source path.
- Unknown management:
  - `_patchUnknowns(patches)` applies observed values into previously unknown slots.
  - `_renderUnknowns(trimFullName)` materializes unknowns as
    `UNKNOWN:<trimmed-path>` strings and records dependencies.

Kind helpers:
- `_kind`, `_isUnknown`, `_isMap`, `_isList`, `_raw`.

## Read-only mode

Most wrappers accept or propagate `readOnly`. Mutating methods (`__setitem__`,
`__delitem__`, `__call__`, append/create helpers) raise `ValueError` when read-only.

## Unknown values

- Reading missing paths yields `Unknown` wrappers instead of errors.
- Unknown evaluates falsey in boolean contexts.
- Unknown values can be assigned into structures and tracked as dependencies.
- YAML/JSON rendering uses `<<UNKNOWN>>` markers for unknown values unless patched.

## Truthiness and conversions

Truthiness of a wrapper means "the value is present", not "the value is true".
Only unknown values are falsey; a stored `false`, `0` or `""` is truthy:

| Wrapper holds | `bool()` | `int()` | `float()` | `str()` | `bytes()` |
| --- | --- | --- | --- | --- | --- |
| unknown | `False` | `0` | `0.0` | `'<<UNKNOWN>>'` | `b'<<UNKNOWN>>'` |
| `false` | `True` | `0` | `0.0` | `'false'` | `b'false'` |
| `0` | `True` | `0` | `0.0` | `'0'` | `b'0'` |
| `""` | `True` | `ValueError` | `ValueError` | `''` | `b''` |

An unknown `Value` and an unknown protobuf field convert the same way.

Converting a wrapper to a Python value has two hazards:
- Python semantics differ from the value's: `bool()` of a stored `false` is `True`.
- An unknown converts to a plain value (`0`, `0.0`, `'<<UNKNOWN>>'`), which erases it.
  Assigning the result into a resource is no longer tracked as a dependency, so the
  resource is not withheld until its input exists, `unknownsFatal` does not apply,
  and no Usage is generated. f-strings convert the same way. A `Value` does not
  support arithmetic, so computing with one requires converting it first.

Therefore:
- Assign wrappers directly; do not convert them before writing them into a resource.
- Test boolean flags with `== True` / `== False`, not truthiness:
  `if self.spec.enabled == True:`.
- Use truthiness to ask whether a value is present (known), for example before a
  computation that must convert it: `if self.spec.count: ... int(self.spec.count)`.

## Formatting and serialization

`_formatObject` supports:
- `yaml` (default)
- `json` (pretty)
- `jsonc` (compact)
- `protobuf` (protobuf text format when wrapping protobuf-backed objects)

Custom encoders:
- `_JSONEncoder` serializes wrappers and `datetime` values.
- `_Dumper` preserves multiline string style and serializes wrapper types cleanly.

## Implementation notes

- Wrapper caches are used to preserve object identity for repeated accesses.
- Paths are tracked with `_fullName(...)` helpers to produce stable dependency keys.
- Bytes assignment to scalar protobuf fields is normalized from UTF-8 strings where
  applicable.
