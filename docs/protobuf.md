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
del vpc.spec.forProvider.tags.team  # removes the key
vpc.spec.forProvider.tags = Map(team="network")  # replaces all tags
vpc.spec.forProvider(region="us-east-1")  # clears forProvider, then sets region

pod.spec.containers[0].name = "app"  # creates the list and its first item
pod.spec.containers[append].name = "sidecar"  # adds an item
pod.spec.containers[0].args = List("--verbose")
```

## Top-level helpers

Import these from `crossplane.pythonic`. An inline script has them without an import.

| Helper | Returns |
| --- | --- |
| `Map(**kwargs)` | A new map. |
| `List(*args)` | A new list. |
| `Unknown()` | A new unknown value. |
| `Yaml(string)` | The value of one YAML document. |
| `YamlAll(string)` | A list of the values of all YAML documents. |
| `Json(string)` | The value of a JSON document. |
| `B64Encode(string)` | The string, encoded as base64. |
| `B64Decode(string)` | The string, decoded from base64. |
| `append` | An index that adds an item to the end of a list. |

`Yaml`, `YamlAll`, `Json`, `B64Encode`, and `B64Decode` also accept a wrapper. Given an unknown, they return it unchanged, so a resource that uses the result still waits for it:

```python
secret.data.password = B64Encode(database.status.atProvider.password)
```

## Wrapper types

| Wrapper | Wraps | For example |
| --- | --- | --- |
| `Value` | A Kubernetes object or field, stored as a protobuf `Struct`, `ListValue`, or `Value` | `self.spec`, `resource.status` |
| `Message` | A protobuf message of the function protocol | `self.request`, `self.response` |
| `MapMessage` | A protobuf map field | `resource.connection` |
| `RepeatedMessage` | A repeated protobuf field | `self.response.results` |
| `FieldMessage` | A scalar protobuf field | `condition.reason` |

All wrappers support `bool`, `len`, `in`, iteration, `hash`, `==`, `str`, and `format`.

### `Value`

- Attributes and keys read and write map entries.
- List indexes can be negative, and `obj[append]` adds an item. A negative index before the start of the list, such as `obj[-4]` on three items, reads as an unknown, the same as any other missing value. Assigning there, directly or through that unknown (`obj[-4].a = 1`), raises `IndexError`. Deleting there does nothing.
- `obj()` clears the value and sets it from the arguments: keyword arguments make a map, and positional arguments make a list.
- Iteration over a map yields `(key, value)` pairs. Iteration over a list yields the items.

### `Message`

- Attributes and keys read and write the fields of the message.
- `obj()` clears the message and sets the fields given as keyword arguments.
- Iteration yields `(field_name, value)` pairs.

### `MapMessage`

- Attributes and keys read and write entries. Keys are strings.
- Assigning an unknown removes the entry.
- `obj()` clears the map and sets the entries given as keyword arguments.
- Iteration yields `(key, value)` pairs, sorted by key.

### `RepeatedMessage`

- Indexes can be negative, and `obj[append]` adds an item.
- `obj.append(message)` adds an item and returns its wrapper.
- `obj()` clears the list and adds the arguments.
- Iteration yields the items in order.

### `FieldMessage`

- An unknown scalar does not raise. It converts as shown in [Truthiness and conversions](#truthiness-and-conversions).
- Supports `bytes`, `str`, `int`, `float`, and `format`.

## Read-only wrappers

The request and everything read from it are read only, including `self.observed`, `self.spec`, `resource.status`, and `resource.conditions`. Assigning, deleting, or calling one of them to clear it raises `ValueError`.

## Unknown values

- Reading a missing field returns an unknown instead of raising an error.
- An unknown is falsy.
- You can assign an unknown to a field. function-pythonic records where it came from, which is how it finds dependencies.
- YAML and JSON output shows an unknown as `<<UNKNOWN>>`.

## Truthiness and conversions

Truthiness of a wrapper means "the value is present", not "the value is true". Only unknown values are falsy. A stored `false`, `0`, or `""` is truthy:

| Wrapper holds | `bool()` | `int()` | `float()` | `str()` | `bytes()` |
| --- | --- | --- | --- | --- | --- |
| unknown | `False` | `0` | `0.0` | `'<<UNKNOWN>>'` | `b'<<UNKNOWN>>'` |
| `false` | `True` | `0` | `0.0` | `'false'` | `b'false'` |
| `0` | `True` | `0` | `0.0` | `'0'` | `b'0'` |
| `""` | `True` | `ValueError` | `ValueError` | `''` | `b''` |

An unknown `Value` and an unknown protobuf field convert the same way.

Converting a wrapper to a Python value has two hazards:

- Python semantics differ from the value's. `bool()` of a stored `false` is `True`.
- An unknown converts to a plain value (`0`, `0.0`, `'<<UNKNOWN>>'`), which erases it. Assigning the result into a resource is no longer tracked as a dependency. The resource is not withheld until its input exists, `unknownsFatal` does not apply, and no Usage is generated. f-strings convert the same way. A `Value` does not support arithmetic, so computing with one requires converting it first.

Therefore:

- Assign wrappers directly. Do not convert them before you write them into a resource.
- Test boolean flags with `== True` or `== False`, not with truthiness: `if self.spec.enabled == True:`.
- Use truthiness to ask whether a value is present (known), for example before a computation that must convert it: `if self.spec.count: ... int(self.spec.count)`. [How it works](how-it-works.md#keep-unknowns-intact) shows how to keep the dependency when you compute.

## Formatting

`str` returns YAML for a map or a list, and the plain value for a scalar. `format` takes one of these specs:

| Spec | Output |
| --- | --- |
| `yaml` | YAML. This is the default. |
| `json` | Indented JSON. |
| `jsonc` | Compact JSON. |
| `protobuf` | Protobuf text format. |

```python
policy = format(Map(Version="2012-10-17"), "json")
```

## Implementation notes

These names are private. They can change in any release.

- `Value._getUnknowns` maps each destination path to the path of its unknown source. `Value._getDependencies` maps each destination path to the source path of its dependency.
- `Value._patchUnknowns(patches)` replaces unknowns with observed values. `Value._renderUnknowns(trimFullName)` writes each unknown as an `UNKNOWN:<source-path>` string, for `--render-unknowns`.
- `_kind`, `_isUnknown`, `_isMap`, `_isList`, and `_raw` describe the kind of a `Value`.
- `_formatObject` implements `format`. `_JSONEncoder` serializes wrappers and `datetime` values. `_Dumper` keeps the style of multiline strings in YAML.
- Wrappers are cached, so reading the same field twice returns the same object.
- `_fullName` builds the paths that identify dependencies.
- A string assigned to a bytes field is encoded as UTF-8.
