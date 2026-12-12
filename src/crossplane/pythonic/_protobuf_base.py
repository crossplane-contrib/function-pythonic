"""Pieces that both protobuf.Value and the protobuf message wrappers build on.

Import them from crossplane.pythonic.protobuf, which re-exports them.
"""

import sys
import typing

if typing.TYPE_CHECKING:
    from .protobuf import MapMessage, Message, RepeatedMessage

_Unknown = sentinel("_Unknown")
_UNKNOWN_TEXT = "<<UNKNOWN>>"
append = sys.maxsize


class TypeProtobuf:
    def __getattr__(self, key):
        if key not in self.__dict__:
            raise AttributeError(
                f"{self.__class__.__name__} attribute does not exist: {key}"
            )
        return self.__dict__[key]

    def __getitem__(self, key):
        raise ValueError(f"{self.__class__.__name__} does not have dynamic items")

    def __iter__(self):
        raise ValueError(f"{self.__class__.__name__} is not iterable")

    def __int__(self):
        raise ValueError(f"{self.__class__.__name__} is not an integer")

    def __float__(self):
        raise ValueError(f"{self.__class__.__name__} is not a float")

    def __call__(self, *args, **kwargs):
        raise ValueError(f"{self.__class__.__name__} is not callable")

    def __setattr__(self, key, value):
        self.__dict__[key] = value

    def __setitem__(self, key, value):
        raise ValueError(f"{self.__class__.__name__} does not have dynamic items")

    def __delattr__(self, key):
        raise ValueError(f"{self.__class__.__name__} does not have dynamic attributes")

    def __delitem__(self, key):
        raise ValueError(f"{self.__class__.__name__} does not have dynamic items")

    def append(self, value):
        raise ValueError(f"{self.__class__.__name__} does not have dynamic items")


class ProtobufValue:
    @property
    def _protobuf_value(self):
        return None


class FieldMessage(TypeProtobuf):
    def __init__(
        self,
        parent: Message | MapMessage | RepeatedMessage,
        key: str | int,
        kind: int,
        value: typing.Any,
    ):
        self._parent: Message | MapMessage | RepeatedMessage = parent
        self._key: str | int = key
        self._kind: int = kind
        self._value: typing.Any = value

    def __bool__(self):
        return self._value is not _Unknown

    def __len__(self):
        if self._value is _Unknown or not isinstance(self._value, (bytes, str)):
            return 0
        return len(self._value)

    def __contains__(self, key):
        if self._value is _Unknown or not isinstance(self._value, (bytes, str)):
            return False
        return key in self._value

    def __hash__(self):
        if self._value is _Unknown:
            return 0
        return hash(self._value)

    def __eq__(self, other):
        if self._value is _Unknown:
            return False
        if isinstance(other, FieldMessage):
            other = other._value
        if isinstance(self._value, str):
            if isinstance(other, bytes):
                other = other.decode("utf-8")
        elif isinstance(self._value, bytes) and isinstance(other, str):
            other = other.encode("utf-8")
        return self._value == other

    def __bytes__(self):
        if self._value is _Unknown:
            return _UNKNOWN_TEXT.encode("utf-8")
        if isinstance(self._value, str):
            return self._value.encode("utf-8")
        if isinstance(self._value, bytes):
            return self._value
        raise TypeError(f"Cannot convert {type(self._value).__name__} to bytes")

    def __str__(self):
        if self._value is _Unknown:
            return _UNKNOWN_TEXT
        if isinstance(self._value, bytes):
            return self._value.decode("utf-8")
        return str(self._value)

    def __format__(self, spec=""):
        if self._value is _Unknown:
            return _UNKNOWN_TEXT
        return format(self._value, spec)

    def __int__(self):
        if self._value is _Unknown:
            return 0
        return int(self._value)

    def __float__(self):
        if self._value is _Unknown:
            return 0.0
        return float(self._value)

    def _fullName(self, key=None):
        name = self._parent._fullName(self._key)
        if key is not None:
            if "." in key:
                name += f"[{key}]"
            else:
                name += f".{key}"
        return name
