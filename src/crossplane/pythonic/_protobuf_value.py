"""protobuf.Value: the pythonic wrapper around google.protobuf Struct, ListValue and Value.

Import it from crossplane.pythonic.protobuf, which re-exports it.
"""

import typing

import google.protobuf.struct_pb2

from ._protobuf_base import (
    _UNKNOWN_TEXT,
    FieldMessage,
    ProtobufValue,
    TypeProtobuf,
    _Unknown,
    append,
)

if typing.TYPE_CHECKING:
    from .protobuf import MapMessage, Message, RepeatedMessage


class Value(TypeProtobuf):
    def __init__(
        self,
        parent: Message | MapMessage | RepeatedMessage | Value | None,
        key: str | int | None,
        value: typing.Any | _Unknown = _Unknown,
        readOnly: str | bool = False,
    ):
        self._parent: Message | MapMessage | RepeatedMessage | Value | None = parent
        self._key: str | int | None = key
        self._dependencies: dict[str | int, FieldMessage | Value] = {}
        self._unknowns: dict[str | int, FieldMessage | Value] = {}
        self._cache: dict[str | int, Value] = {}
        self._readOnly: str | bool = False
        if (
            isinstance(
                value,
                (
                    google.protobuf.struct_pb2.Value,
                    google.protobuf.struct_pb2.Struct,
                    google.protobuf.struct_pb2.ListValue,
                ),
            )
            or value is _Unknown
        ):
            self._value: typing.Any = value
        else:
            self._value: google.protobuf.struct_pb2.Value = (
                google.protobuf.struct_pb2.Value()
            )
            if value is None:
                self._value.null_value = google.protobuf.struct_pb2.NULL_VALUE
            elif isinstance(value, dict):
                self._value.struct_value.Clear()
                for k, v in value.items():
                    self[k] = v
            elif isinstance(value, (tuple, list)):
                self._value.list_value.Clear()
                for ix, v in enumerate(value):
                    self[ix] = v
            elif isinstance(value, bool):  # Must be before number check
                self._value.bool_value = value
            elif isinstance(value, (int, float)):
                self._value.number_value = value
            elif isinstance(value, str):
                self._value.string_value = value
            else:
                raise ValueError(f"Unexpected Value type: {value.__class__}")
        self._setReadOnly(readOnly)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        pass

    def __getattr__(self, key):
        return self[key]

    def __getitem__(self, key):
        key = self._validate_key(key)
        if isinstance(key, int) and key < 0 and (self._isList or self._isUnknown):
            index = self._resolveIndex(key)
            if index < 0:
                # Before the start of the list: an unknown that no write can create.
                return Value(self, key, _Unknown, self._readOnly)
            key = index
        if key != append:
            if key in self._cache:
                return self._cache[key]
            if key in self._unknowns:
                return self._unknowns[key]
        if self._isUnknown:
            value = _Unknown
        elif isinstance(key, str) and self._isMap:
            value = self._raw.fields.get(key, _Unknown)
        elif isinstance(key, int) and self._isList:
            values = self._raw.values
            if key == append:
                key = len(self)
            value = values[key] if key < len(values) else _Unknown
        else:
            raise ValueError(f'Invalid key "{key}" for kind: {self._kind}')
        value = Value(self, key, value, self._readOnly)
        self._cache[key] = value
        return value

    def __bool__(self):
        return not self._isUnknown

    def __len__(self):
        if self._isMap:
            return len(self._raw.fields) + len(self._unknowns)
        if self._isList:
            return max(
                len(self._raw.values),
                *(typing.cast(int, ix) + 1 for ix in self._unknowns),
                0,
            )
        match self._kind:
            case "string_value":
                return len(self._value.string_value)
            case "bool_value":
                return 1 if self._value.bool_value else 0
        return 0

    def __contains__(self, item):
        if self._isMap:
            item = self._validate_key(item)
            return item in self._raw.fields or item in self._unknowns
        if self._isList:
            return any(item == value for value in self)
        return False

    def __iter__(self):
        if self._isMap:
            for key in sorted(set(self._raw.fields) | set(self._unknowns)):
                yield key, self[key]
        elif self._isList:
            for ix in range(len(self)):
                yield self[ix]

    def __hash__(self):
        match self._kind:
            case "struct_value" | "Struct":
                return hash(
                    tuple(
                        hash(item)
                        for item in sorted(iter(self), key=lambda item: item[0])
                    )
                )
            case "list_value" | "ListValue":
                return hash(tuple(hash(item) for item in self))
            case "string_value":
                return hash(self._value.string_value)
            case "null_value":
                return hash(None)
            case "number_value":
                return hash(self._value.number_value)
            case "bool_value":
                return hash(self._value.bool_value)
        return 0

    def __eq__(self, other):
        kind = self._kind
        if isinstance(other, Value) and other._kind != kind:
            return False
        match kind:
            case "struct_value" | "Struct":
                if not isinstance(other, (Value, dict)):
                    return False
                if len(self) != len(other):
                    return False
                for key, value in self:
                    if key not in other:
                        return False
                    if value != other[key]:
                        return False
                return True
            case "list_value" | "ListValue":
                if not isinstance(other, (Value, tuple, list)):
                    return False
                if len(self) != len(other):
                    return False
                for ix, value in enumerate(self):
                    if value != other[ix]:
                        return False
                return True
            case "Unknown":
                if isinstance(other, Value):
                    return other._isUnknown
                return False
            case "string_value":
                if isinstance(other, Value):
                    return self._value.string_value == other._value.string_value
                if isinstance(other, str):
                    return self._value.string_value == other
                return False
            case "null_value":
                if isinstance(other, Value):
                    return True
                return other is None
            case "number_value":
                if isinstance(other, Value):
                    return self._value.number_value == other._value.number_value
                if isinstance(other, (int, float)):
                    return self._value.number_value == other
                return False
            case "bool_value":
                if isinstance(other, Value):
                    return self._value.bool_value == other._value.bool_value
                if isinstance(other, bool):
                    return self._value.bool_value == other
                return False
        return False

    def __or__(self, other):
        kind = self._kind
        if kind not in ("struct_value", "Struct"):
            return NotImplemented
        if not isinstance(other, (Value, dict)):
            return NotImplemented
        result = Value(None, None, {})
        for key, value in self:
            result[key] = value
        items = other.items() if isinstance(other, dict) else iter(other)
        for key, value in items:
            result[key] = value
        return result

    def __ror__(self, other):
        if not isinstance(other, dict):
            return NotImplemented
        result = Value(None, None, {})
        for key, value in other.items():
            result[key] = value
        if self._kind not in ("struct_value", "Struct"):
            return NotImplemented
        for key, value in self:
            result[key] = value
        return result

    def __str__(self):
        return format(self, "")

    def __format__(self, spec="yaml"):
        if not spec:
            match self._kind:
                case "Unknown":
                    return _UNKNOWN_TEXT
                case "string_value":
                    return self._value.string_value
                case "null_value":
                    return "null"
                case "number_value":
                    value = self._value.number_value
                    if value.is_integer():
                        value = int(value)
                    return str(value)
                case "bool_value":
                    return "true" if self._value.bool_value else "false"
        from .protobuf import _formatObject  # Formats every wrapper type.

        return _formatObject(self, spec)

    def __bytes__(self):
        kind = self._kind
        match kind:
            case (
                "string_value"
                | "number_value"
                | "bool_value"
                | "null_value"
                | "Unknown"
            ):
                return format(self, "").encode("utf-8")
        raise TypeError(f"Cannot convert kind to bytes: {kind}")

    def __int__(self):
        kind = self._kind
        match kind:
            case "string_value":
                return int(self._value.string_value)
            case "number_value":
                return int(self._value.number_value)
            case "bool_value":
                return int(self._value.bool_value)
            case "Unknown":
                return 0
        raise TypeError(f"Cannot convert kind to integer: {kind}")

    def __float__(self):
        kind = self._kind
        match kind:
            case "string_value":
                return float(self._value.string_value)
            case "number_value":
                return float(self._value.number_value)
            case "bool_value":
                return float(self._value.bool_value)
            case "Unknown":
                return 0.0
        raise TypeError(f"Cannot convert kind to float: {kind}")

    def _fullName(self, key=None):
        if self._key is not None:
            if self._parent is not None:
                name = self._parent._fullName(self._key)
            else:
                name = str(self._key)
            if key is not None:
                if self._isMap:
                    if key.isidentifier():
                        name += f".{key}"
                    else:
                        name += f"['{key}']"
                elif self._isList:
                    name += f"[{key}]"
                else:
                    if isinstance(key, int):
                        name += f"[{key}]"
                    else:
                        if "." in key:
                            name += f"[{key}]"
                        else:
                            name += f".{key}"
            return name
        if key is not None:
            return str(key)
        return ""

    def __call__(self, *args, **kwargs):
        if self._readOnly:
            raise ValueError(f"{self._readOnly} is read only")
        self.__dict__["_value"] = google.protobuf.struct_pb2.Value()
        self._cache.clear()
        self._dependencies.clear()
        self._unknowns.clear()
        if len(kwargs):
            if len(args):
                raise ValueError("Connect specify both kwargs and args")
            for key, value in kwargs.items():
                self[key] = value
        elif len(args):
            for key in range(len(args)):
                self[key] = args[key]
        else:
            self._ensure_map()
        return self

    def __setattr__(self, key, value):
        if key in (
            "_parent",
            "_key",
            "_value",
            "_dependencies",
            "_unknowns",
            "_cache",
            "_readOnly",
        ):
            self.__dict__[key] = value
        else:
            self[key] = value

    def __setitem__(self, key, value):
        if self._readOnly:
            raise ValueError(f"{self._readOnly} is read only")
        key = self._validate_key(key)
        if isinstance(key, str):
            self._ensure_map()
            values = self._raw.fields
        else:
            self._ensure_list()
            values = self._raw.values
            key = self._resolveIndex(key)
            if key < 0:
                raise IndexError("list assignment index out of range")
            while key >= len(values):
                values.add()
        self._cache.pop(key, None)
        self._dependencies.pop(key, None)
        self._unknowns.pop(key, None)
        if isinstance(value, ProtobufValue):
            value = value._protobuf_value
        if value is None:
            values[key].null_value = 0
        elif isinstance(value, bool):  # Must be before int check
            values[key].bool_value = value
        elif isinstance(value, bytes):
            values[key].string_value = value.decode("utf-8")
        elif isinstance(value, str):
            values[key].string_value = value
        elif isinstance(value, (int, float)):
            values[key].number_value = value
        elif isinstance(value, dict):
            values[key].struct_value.Clear()
            for k, v in value.items():
                self[key][k] = v
        elif isinstance(value, (list, tuple)):
            values[key].list_value.Clear()
            for ix, v in enumerate(value):
                self[key][ix] = v
        elif isinstance(value, FieldMessage):
            self._dependencies[key] = value
            if isinstance(value._value, str):
                values[key].string_value = value._value
            elif isinstance(value._value, bytes):
                values[key].string_value = value._value.decode("utf-8")
            elif value._value is None:
                values[key].null_value = value._value.null_value
            elif isinstance(value._value, bool):  # Must be before number check
                values[key].bool_value = value._value
            elif isinstance(value._value, (int, float)):
                values[key].number_value = value._value
            elif value._value is _Unknown:
                self._setUnknown(key, value)
            else:
                raise ValueError(f"Unexpected field type: {value._value.__class__}")
        elif isinstance(value, Value):
            self._dependencies[key] = value
            match value._kind:
                case "struct_value" | "Struct":
                    values[key].struct_value.Clear()
                    for k, v in value:
                        self[key][k] = v
                case "list_value" | "ListValue":
                    values[key].list_value.Clear()
                    for ix, v in enumerate(value):
                        self[key][ix] = v
                case "string_value":
                    values[key].string_value = value._value.string_value
                case "null_value":
                    values[key].null_value = value._value.null_value
                case "number_value":
                    values[key].number_value = value._value.number_value
                case "bool_value":
                    values[key].bool_value = value._value.bool_value
                case "Unknown":
                    self._setUnknown(key, value)
                case _:
                    raise ValueError(f"Unexpected value kind: {value._kind}")
        else:
            raise ValueError(f"Unexpected type: {value.__class__}")

    @property
    def _raw(self):
        match self._kind:
            case "struct_value":
                return self._value.struct_value
            case "list_value":
                return self._value.list_value
            case "string_value":
                return self._value.string_value
            case "null_value":
                return self._value.null_value
            case "number_value":
                if self._value.number_value.is_integer():
                    return int(self._value.number_value)
                return self._value.number_value
            case "bool_value":
                return self._value.bool_value
            case "Struct" | "ListValue":
                return self._value
            case "Unknown":
                return _Unknown

    def _setUnknown(self, key, value):
        self._dependencies.pop(key, None)
        self._unknowns[key] = value
        if self._isMap:
            fields = self._raw.fields
            if key in fields:
                del fields[key]
        elif self._isList:
            values = self._raw.values
            if key < len(values):
                values[key].Clear()
            self._trimTrailingUnknowns()

    def _resolveIndex(self, key: int) -> int:
        """Resolve append and negative indexes against the list's len()."""
        if key == append:
            return len(self)
        if key < 0:
            return key + len(self)
        return key

    def _trimTrailingUnknowns(self):
        values = self._raw.values
        while values and len(values) - 1 in self._unknowns:
            del values[-1]

    def _shiftDown(self, key: int):
        """Drop list index key from the bookkeeping and renumber the indexes above it."""
        _dropIndex(self._cache, key)
        _dropIndex(self._dependencies, key)
        _dropIndex(self._unknowns, key)
        for ix, child in self._cache.items():
            child._key = ix

    def __delattr__(self, key):
        del self[key]

    def __delitem__(self, key):
        if self._readOnly:
            raise ValueError(f"{self._readOnly} is read only")
        if self._isUnknown:
            return
        key = self._validate_key(key)
        if isinstance(key, str) and self._isMap:
            fields = self._raw.fields
            if key in fields:
                del fields[key]
            for entries in (self._cache, self._dependencies, self._unknowns):
                entries.pop(key, None)
        elif isinstance(key, int) and self._isList:
            key = self._resolveIndex(key)
            if key < 0:
                return
            values = self._raw.values
            if key < len(values):
                del values[key]
            self._shiftDown(key)
            self._trimTrailingUnknowns()
        else:
            raise ValueError(f'Invalid key "{key}" for kind: {self._kind}')

    def _create_child(self, key):
        if self._readOnly:
            raise ValueError(f"{self._readOnly} is read only")
        key = self._validate_key(key)
        if isinstance(key, str):
            self._ensure_map()
            fields = self._raw.fields
            fields[key].Clear()
            return fields[key]
        if key < 0:
            # __getitem__ resolves every negative index it can, so this one
            # came from a read before the start of the list.
            raise IndexError("list assignment index out of range")
        self._ensure_list()
        values = self._raw.values
        key = self._resolveIndex(key)
        while key >= len(values):
            values.add()
        values[key].Clear()
        return values[key]

    def _validate_key(self, key):
        if isinstance(key, FieldMessage):
            key = key._value
        elif isinstance(key, Value):
            key = key._raw
        if not isinstance(key, (str, int)):
            raise TypeError(f"Unexpected key type: {key.__class__}")
        return key

    def _ensure_map(self):
        kind = self._kind
        if kind == "Unknown":
            if self._parent is None:
                self.__dict__["_value"] = google.protobuf.struct_pb2.Value()
            else:
                self.__dict__["_value"] = self._parent._create_child(self._key)
            if (
                isinstance(self._value, google.protobuf.struct_pb2.Value)
                and self._value.WhichOneof("kind") is None
            ):
                self._value.struct_value.Clear()
            kind = self._kind
        if kind not in ("struct_value", "Struct"):
            raise ValueError(f"Invalid map kind: {kind}")
        return kind

    def _ensure_list(self):
        kind = self._kind
        if kind == "Unknown":
            if self._parent is None:
                self.__dict__["_value"] = google.protobuf.struct_pb2.Value()
            else:
                self.__dict__["_value"] = self._parent._create_child(self._key)
            if (
                isinstance(self._value, google.protobuf.struct_pb2.Value)
                and self._value.WhichOneof("kind") is None
            ):
                self._value.list_value.Clear()
            kind = self._kind
        if kind not in ("list_value", "ListValue"):
            raise ValueError(f"Invalid list kind: {kind}")
        return kind

    @property
    def _kind(self):
        if isinstance(self._value, google.protobuf.struct_pb2.Value):
            return self._value.WhichOneof("kind") or "Unknown"
        if isinstance(self._value, google.protobuf.struct_pb2.Struct):
            return "Struct"
        if isinstance(self._value, google.protobuf.struct_pb2.ListValue):
            return "ListValue"
        if self._value is _Unknown:
            return "Unknown"
        raise ValueError(f"Unexpected value type: {self._value.__class__}")

    @property
    def _isUnknown(self):
        return self._kind == "Unknown"

    @property
    def _isMap(self):
        return self._kind in ("struct_value", "Struct")

    @property
    def _isList(self):
        return self._kind in ("list_value", "ListValue")

    @property
    def _getUnknowns(self):
        unknowns = {}
        for key, unknown in self._unknowns.items():
            unknowns[self._fullName(key)] = unknown._fullName()
        for _, value in self._children():
            if isinstance(value, Value):
                unknowns.update(value._getUnknowns)
        return unknowns

    @property
    def _getDependencies(self) -> dict[str, str]:
        dependencies: dict[str, str] = {}
        for key, dependency in self._dependencies.items():
            dependencies[self._fullName(key)] = dependency._fullName()
        for key, unknown in self._unknowns.items():
            dependencies[self._fullName(key)] = unknown._fullName()
        for _, value in self._children():
            if isinstance(value, Value):
                dependencies.update(value._getDependencies)
        return dependencies

    def _setReadOnly(self, readOnly: bool | str):
        self._readOnly = readOnly
        for _, value in self._children():
            if isinstance(value, Value):
                value._setReadOnly(readOnly)

    def _patchUnknowns(self, patches):
        for key in list(self._unknowns.keys()):
            self[key] = patches[key]
        for key, value in self._children():
            if isinstance(value, Value) and len(value):
                patch = patches[key]
                if (
                    isinstance(patch, Value)
                    and patch._kind == value._kind
                    and len(patch)
                ):
                    value._patchUnknowns(patch)

    def _renderUnknowns(self, trimFullName):
        for key, unknown in list(self._unknowns.items()):
            self[key] = f"UNKNOWN:{trimFullName(unknown._fullName())}"
            self._dependencies[key] = unknown
        for _, value in self._children():
            if isinstance(value, Value) and len(value):
                value._renderUnknowns(trimFullName)

    def _children(self):
        """Yield (key, child) for a map and (index, child) for a list."""
        if self._isMap:
            yield from self
        elif self._isList:
            yield from enumerate(self)


def _dropIndex[T](entries: dict[str | int, T], key: int) -> None:
    entries.pop(key, None)
    for ix in sorted(typing.cast(int, ix) for ix in entries):
        if ix > key:
            entries[ix - 1] = entries.pop(ix)
