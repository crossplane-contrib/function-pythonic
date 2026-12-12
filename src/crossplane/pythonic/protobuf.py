##################################################################################
#
# Pythonic class wrappers around protobuf classes that enables traversing
# and modifying the protobuf message structure much like one can in JavaScript.
# For example, to get a region value from the composite's spec:
#
#   region = request.observed.composite.resource.spec.region
#
# If any item in the path to the field does not exist an "Unknown" object is returned.
# To set a field in the composite status:
#
#   response.desired.composite.resource.status.homepage.url = 'https://for.example.com'
#
# Here all items in the path to the field that do not exist will be created.
#
##################################################################################

import base64
import datetime
import json
import typing

import google.protobuf.descriptor
import google.protobuf.message
import google.protobuf.struct_pb2
import yaml
from google.protobuf.internal.containers import (
    MessageMap,
    RepeatedCompositeFieldContainer,
    RepeatedScalarFieldContainer,
    ScalarMap,
)

from ._protobuf_base import (
    _UNKNOWN_TEXT,
    FieldMessage,
    ProtobufValue,  # noqa: F401  Re-exported: composite.Condition subclasses it.
    TypeProtobuf,
    _Unknown,
    append,
)
from ._protobuf_value import Value

type TypeString = str | Value | FieldMessage


def Map(**kwargs) -> Value:
    return Value(None, None, kwargs)


def List(*args) -> Value:
    return Value(None, None, args)


def Unknown() -> Value:
    return Value(None, None)


def Yaml(string: TypeString, readOnly: str | bool = False) -> Value | FieldMessage:
    if isinstance(string, (FieldMessage, Value)):
        if not string:
            return string
        string = str(string)
    return Value(None, None, yaml.safe_load(string), readOnly)


def YamlAll(string: TypeString, readOnly: str | bool = False) -> Value | FieldMessage:
    if isinstance(string, (FieldMessage, Value)):
        if not string:
            return string
        string = str(string)
    return Value(
        None, None, [document for document in yaml.safe_load_all(string)], readOnly
    )


def Json(string: TypeString, readOnly: str | bool = False) -> Value | FieldMessage:
    if isinstance(string, (FieldMessage, Value)):
        if not string:
            return string
        string = str(string)
    return Value(None, None, json.loads(string), readOnly)


def B64Encode(string: TypeString) -> TypeString:
    if isinstance(string, (FieldMessage, Value)):
        if not string:
            return string
        string = str(string)
    return base64.b64encode(string.encode("utf-8")).decode("utf-8")


def B64Decode(string: TypeString) -> TypeString:
    if isinstance(string, (FieldMessage, Value)):
        if not string:
            return string
        string = str(string)
    return base64.b64decode(string.encode("utf-8")).decode("utf-8")


class Message(TypeProtobuf):
    def __init__(
        self,
        parent: Message | MapMessage | RepeatedMessage | None,
        key: str | int | Value | FieldMessage | None,
        descriptor: google.protobuf.descriptor.Descriptor,
        message: google.protobuf.message.Message | _Unknown = _Unknown,
        readOnly: str | bool = False,
    ):
        self._parent: Message | MapMessage | RepeatedMessage | None = parent
        self._key = key
        self._descriptor: google.protobuf.descriptor.Descriptor = descriptor
        self._message: google.protobuf.message.Message | _Unknown = message
        self._readOnly: str | bool = readOnly
        self._cache: dict[str, typing.Any] = {}

    def _ensure_message(self):
        if self._message is _Unknown:
            if self._parent is None:
                raise ValueError(
                    "Messages does not have parent to create internal message"
                )
            self._message: google.protobuf.message.Message = self._parent._create_child(
                self._key
            )

    def __getattr__(
        self, key
    ) -> Message | MapMessage | RepeatedMessage | FieldMessage | Value:
        return self[key]

    def __getitem__(
        self, key
    ) -> Message | MapMessage | RepeatedMessage | FieldMessage | Value:
        key = self._validate_key(key)
        if key in self._cache:
            return self._cache[key]
        field = self._descriptor.fields_by_name.get(key)
        if field is None:
            raise AttributeError(obj=self, name=key)
        if self._message is _Unknown:
            value = _Unknown
        else:
            value = getattr(self._message, key)
        if value is _Unknown and field.has_default_value:
            value = field.default_value
        if field.is_repeated:
            if (
                field.type == field.TYPE_MESSAGE
                and field.message_type
                and field.message_type.GetOptions().map_entry
            ):
                value = MapMessage(
                    self,
                    key,
                    field.message_type.fields_by_name["value"],
                    value,
                    self._readOnly,
                )
            else:
                value = RepeatedMessage(self, key, field, value, self._readOnly)
        elif field.type == field.TYPE_MESSAGE and field.message_type:
            if field.message_type.name in ("Struct", "ListValue"):
                value = Value(self, key, value, self._readOnly)
            else:
                value = Message(self, key, field.message_type, value, self._readOnly)
        else:
            value = FieldMessage(self, key, field.type, value)
        self._cache[key] = value
        return value

    def __bool__(self):
        return self._message is not _Unknown

    def __len__(self):
        return len(self._descriptor.fields)

    def __contains__(self, key):
        return key in self._descriptor.fields_by_name

    def __iter__(self):
        for key in sorted(self._descriptor.fields_by_name):
            yield key, self[key]

    def __hash__(self):
        if self._message is not _Unknown:
            return hash(
                tuple(
                    hash(item) for item in sorted(iter(self), key=lambda item: item[0])
                )
            )
        return 0

    def __eq__(self, other):
        if not isinstance(other, Message):
            return False
        if self._descriptor.full_name != other._descriptor.full_name:
            return False
        if self._message is _Unknown:
            return other._message is _Unknown
        elif other._message is _Unknown:
            return False
        if len(self) != len(other):
            return False
        for key, value in self:
            if key not in other:
                return False
            if value != other[key]:
                return False
        return True

    def __str__(self):
        return format(self)

    def __format__(self, spec="yaml"):
        return _formatObject(self, spec)

    def _fullName(self, key=None):
        if self._key is not None:
            if self._parent is not None:
                name = self._parent._fullName(self._key)
            else:
                name = str(self._key)
            if key is not None:
                if "." in key:
                    name += f"[{key}]"
                else:
                    name += f".{key}"
            return name
        if key is not None:
            return str(key)
        return ""

    def _create_child(self, key):
        if self._readOnly:
            raise ValueError(f"{self._readOnly} is read only")
        key = self._validate_key(key)
        self._ensure_message()
        return getattr(self._message, key)

    def __call__(self, **kwargs):
        if self._readOnly:
            raise ValueError(f"{self._readOnly} is read only")
        self._ensure_message()
        typing.cast(google.protobuf.message.Message, self._message).Clear()
        self._cache.clear()
        for key, value in kwargs.items():
            self[key] = value
        return self

    def __setattr__(self, key, value):
        if key in ("_parent", "_key", "_descriptor", "_message", "_readOnly", "_cache"):
            self.__dict__[key] = value
        else:
            self[key] = value

    def __setitem__(self, key, value):
        if self._readOnly:
            raise ValueError(f"{self._readOnly} is read only")
        key = self._validate_key(key)
        if key not in self._descriptor.fields_by_name:
            raise AttributeError(obj=self, name=key)
        if isinstance(value, (Message, MapMessage)):
            for k, v in value:
                self[key][k] = v
            return
        if isinstance(value, dict):
            for k, v in value.items():
                self[key][k] = v
            return
        if isinstance(value, (RepeatedMessage, list, tuple)):
            for ix, v in enumerate(value):
                self[key][ix] = v
            return
        if isinstance(value, FieldMessage):
            value = value._value
        elif isinstance(value, Value):
            if value._isMap:
                for k, v in value:
                    self[key][k] = v
                return
            if value._isList:
                for ix, v in enumerate(value):
                    self[key][ix] = v
                return
            value = value._raw
        field = self._descriptor.fields_by_name[key]
        if field.type == field.TYPE_BYTES and isinstance(value, str):
            value = value.encode("utf-8")
        self._ensure_message()
        setattr(self._message, key, value)
        self._cache.pop(key, None)

    def __delattr__(self, key):
        del self[key]

    def __delitem__(self, key):
        if self._readOnly:
            raise ValueError(f"{self._readOnly} is read only")
        key = self._validate_key(key)
        if key not in self._descriptor.fields_by_name:
            raise AttributeError(obj=self, name=key)
        if self._message is not _Unknown:
            self._message.ClearField(key)
            self._cache.pop(key, None)

    def _validate_key(self, key):
        if isinstance(key, FieldMessage):
            key = key._value
        elif isinstance(key, Value):
            key = key._raw
        if not isinstance(key, str):
            raise TypeError(f"Unexpected key type: {key.__class__}")
        return key


class MapMessage(TypeProtobuf):
    def __init__(
        self,
        parent: Message,
        key: str,
        field: google.protobuf.descriptor.FieldDescriptor,
        messages: ScalarMap | MessageMap | _Unknown = _Unknown,
        readOnly: str | bool = False,
    ):
        self._parent: Message = parent
        self._key: str = key
        self._field: google.protobuf.descriptor.FieldDescriptor = field
        self._messages: ScalarMap | MessageMap | _Unknown = messages
        self._readOnly = readOnly
        self._cache: dict[str, typing.Any] = {}

    def __getattr__(self, key):
        return self[key]

    def __getitem__(self, key):
        key = self._validate_key(key)
        if key in self._cache:
            return self._cache[key]
        if self._messages is _Unknown or key not in self._messages:
            value = _Unknown
        else:
            value = self._messages[key]
        if value is None and self._field.has_default_value:
            value = self._field.default_value
        if self._field.type == self._field.TYPE_MESSAGE and self._field.message_type:
            if str(self._field.message_type.name) in ("Struct", "ListValue"):
                value = Value(self, key, value, self._readOnly)
            else:
                value = Message(
                    self, key, self._field.message_type, value, self._readOnly
                )
        else:
            value = FieldMessage(self, key, self._field.type, value)
        self._cache[key] = value
        return value

    def __bool__(self):
        return self._messages is not _Unknown

    def __len__(self):
        return 0 if self._messages is _Unknown else len(self._messages)

    def __contains__(self, key):
        return (
            self._messages is not _Unknown and self._validate_key(key) in self._messages
        )

    def __iter__(self):
        if self._messages is not _Unknown:
            for key in sorted(self._messages):
                yield key, self[key]

    def __hash__(self):
        if self._messages is not _Unknown:
            return hash(
                tuple(
                    hash(item) for item in sorted(iter(self), key=lambda item: item[0])
                )
            )
        return 0

    def __eq__(self, other):
        if not isinstance(other, MapMessage):
            return False
        if self._field.type != other._field.type:
            return False
        if (
            self._field.type == self._field.TYPE_MESSAGE
            and self._field.message_type
            and self._field.message_type.full_name
            != other._field.message_type.full_name
        ):
            return False
        if self._messages is _Unknown:
            return other._messages is _Unknown
        elif other._messages is _Unknown:
            return False
        if len(self) != len(other):
            return False
        for key, value in self:
            if key not in other:
                return False
            if value != other[key]:
                return False
        return True

    def __str__(self):
        return format(self)

    def __format__(self, spec="yaml"):
        return _formatObject(self, spec)

    def _fullName(self, key=None):
        name = self._parent._fullName(self._key)
        if key is not None:
            if "." in key:
                name += f"[{key}]"
            else:
                name += f".{key}"
        return name

    def _create_child(self, key):
        if self._readOnly:
            raise ValueError(f"{self._readOnly} is read only")
        key = self._validate_key(key)
        if self._messages is _Unknown:
            self._messages = self._parent._create_child(self._key)
        return self._messages[key]

    def __call__(self, **kwargs):
        if self._readOnly:
            raise ValueError(f"{self._readOnly} is read only")
        if self._messages is _Unknown:
            self._messages: ScalarMap | MessageMap = self._parent._create_child(
                self._key
            )
        self._messages.clear()
        self._cache.clear()
        for key, value in kwargs.items():
            self[key] = value
        return self

    def __setattr__(self, key, value):
        if key in ("_parent", "_key", "_field", "_messages", "_readOnly", "_cache"):
            self.__dict__[key] = value
        else:
            self[key] = value

    def __setitem__(self, key, value):
        if self._readOnly:
            raise ValueError(f"{self._readOnly} is read only")
        key = self._validate_key(key)
        if self._messages is _Unknown:
            self._messages: ScalarMap | MessageMap = self._parent._create_child(
                self._key
            )
        if isinstance(value, Message):
            value = value._message
        elif isinstance(value, (MapMessage, RepeatedMessage)):
            value = value._messages
        elif isinstance(value, FieldMessage):
            value = value._value
        elif isinstance(value, Value):
            value = value._raw
        if value is _Unknown:
            self._messages.pop(key, None)
        else:
            if self._field.type == self._field.TYPE_BYTES and isinstance(value, str):
                value = value.encode("utf-8")
            self._messages[key] = value
        self._cache.pop(key, None)

    def __delattr__(self, key):
        del self[key]

    def __delitem__(self, key):
        if self._readOnly:
            raise ValueError(f"{self._readOnly} is read only")
        key = self._validate_key(key)
        if self._messages is not _Unknown:
            if key in self._messages:
                del self._messages[key]
            self._cache.pop(key, None)

    def _validate_key(self, key):
        if isinstance(key, FieldMessage):
            key = key._value
        elif isinstance(key, Value):
            key = key._raw
        if not isinstance(key, str):
            raise TypeError(f"Unexpected key type: {key.__class__}")
        return key


class RepeatedMessage(TypeProtobuf):
    def __init__(
        self,
        parent: Message,
        key: str,
        field: google.protobuf.descriptor.FieldDescriptor,
        messages: RepeatedCompositeFieldContainer
        | RepeatedScalarFieldContainer
        | _Unknown = _Unknown,
        readOnly: str | bool = False,
    ):
        self._parent: Message = parent
        self._key: str = key
        self._field: google.protobuf.descriptor.FieldDescriptor = field
        self._messages: (
            RepeatedCompositeFieldContainer | RepeatedScalarFieldContainer | _Unknown
        ) = messages
        self._readOnly: str | bool = readOnly
        self._cache: dict[int, typing.Any] = {}

    def __getitem__(self, key):
        key = self._validate_key(key)
        if key == append:
            if self._messages is _Unknown:
                key = 0
            else:
                key = len(self._messages)
            value = _Unknown
        else:
            if key < 0:
                if self._messages is _Unknown:
                    key = 0
                else:
                    key = len(self._messages) + key
                    key = max(key, 0)
            if key in self._cache:
                return self._cache[key]
            if self._messages is _Unknown or key >= len(self._messages):
                value = _Unknown
            else:
                value = self._messages[key]
        if value is None and self._field.has_default_value:
            value = self._field.default_value
        if self._field.type == self._field.TYPE_MESSAGE and self._field.message_type:
            if self._field.message_type.name in ("Struct", "ListValue"):
                value = Value(self, key, value, self._readOnly)
            else:
                value = Message(
                    self, key, self._field.message_type, value, self._readOnly
                )
        else:
            value = FieldMessage(self, key, self._field.type, value)
        self._cache[key] = value
        return value

    def __bool__(self):
        return self._messages is not _Unknown

    def __len__(self):
        return 0 if self._messages is _Unknown else len(self._messages)

    def __contains__(self, value):
        if self._messages is not _Unknown:
            for message in self:
                if value == message:
                    return True
        return False

    def __iter__(self):
        if self._messages is not _Unknown:
            for ix in range(len(self._messages)):
                yield self[ix]

    def __hash__(self):
        if self._messages is not _Unknown:
            return hash(tuple(hash(item) for item in self))
        return 0

    def __eq__(self, other):
        if not isinstance(other, RepeatedMessage):
            return False
        if self._field.type != other._field.type:
            return False
        if (
            self._field.type == self._field.TYPE_MESSAGE
            and self._field.message_type
            and self._field.message_type.full_name
            != other._field.message_type.full_name
        ):
            return False
        if self._messages is _Unknown:
            return other._messages is _Unknown
        elif other._messages is _Unknown:
            return False
        if len(self) != len(other):
            return False
        for ix, value in enumerate(self):
            if value != other[ix]:
                return False
        return True

    def __str__(self):
        return format(self)

    def __format__(self, spec="yaml"):
        return _formatObject(self, spec)

    def _fullName(self, key=None):
        if self._key is not None:
            if self._parent is not None:
                name = self._parent._fullName(self._key)
            else:
                name = str(self._key)
            if key is not None:
                name += f"[{key}]"
            return name
        if key is not None:
            return str(key)
        return ""

    def _create_child(self, key):
        if self._readOnly:
            raise ValueError(f"{self._readOnly} is read only")
        key = self._validate_key(key)
        if self._messages is _Unknown:
            self._messages: (
                RepeatedCompositeFieldContainer | RepeatedScalarFieldContainer
            ) = self._parent._create_child(self._key)
        if key == append:
            key = len(self._messages)
        elif key < 0:
            key = len(self._messages) + key
        while key >= len(self._messages):
            typing.cast(RepeatedCompositeFieldContainer, self._messages).add()
        return self._messages[key]

    def __call__(self, *args):
        if self._readOnly:
            raise ValueError(f"{self._readOnly} is read only")
        if self._messages is _Unknown:
            self._messages: (
                RepeatedCompositeFieldContainer | RepeatedScalarFieldContainer
            ) = self._parent._create_child(self._key)
        self._messages.clear()
        self._cache.clear()
        for arg in args:
            self.append(arg)
        return self

    def __setitem__(self, key, value):
        if self._readOnly:
            raise ValueError(f"{self._readOnly} is read only")
        key = self._validate_key(key)
        if self._messages is _Unknown:
            self._messages = self._parent._create_child(self._key)
        if key < 0:
            key = len(self._messages) + key
        if isinstance(value, Message):
            value = value._message
        elif isinstance(value, (MapMessage, RepeatedMessage)):
            value = value._messages
        elif isinstance(value, FieldMessage):
            value = value._value
        elif isinstance(value, Value):
            value = value._raw
        if value is _Unknown:
            if key < len(self._messages):
                self._messages.pop(key)
                self._cache.clear()
        else:
            if self._field.type == self._field.TYPE_BYTES and isinstance(value, str):
                value = value.encode("utf-8")
            if key >= len(self._messages):
                self._messages.append(value)
            else:
                self._messages[key] = value
            self._cache.pop(key, None)

    def __delitem__(self, key):
        if self._readOnly:
            raise ValueError(f"{self._readOnly} is read only")
        key = self._validate_key(key)
        if self._messages is not _Unknown:
            del self._messages[key]
            self._cache.pop(key, None)

    def append(self, value=_Unknown) -> TypeProtobuf:
        if self._readOnly:
            raise ValueError(f"{self._readOnly} is read only")
        if self._messages is _Unknown:
            self._messages: RepeatedCompositeFieldContainer = (
                self._parent._create_child(self._key)
            )
        if isinstance(value, Message):
            value = value._message
        elif isinstance(value, (MapMessage, RepeatedMessage)):
            value = value._messages
        elif isinstance(value, FieldMessage):
            value = value._value
        elif isinstance(value, Value):
            value = value._raw
        if value is _Unknown:
            typing.cast(RepeatedCompositeFieldContainer, self._messages).add()
        else:
            if self._field.type == self._field.TYPE_BYTES and isinstance(value, str):
                value = value.encode("utf-8")
            self._messages.append(value)
        return self[len(self._messages) - 1]

    def _validate_key(self, key):
        if isinstance(key, FieldMessage):
            key = key._value
        elif isinstance(key, Value):
            key = key._raw
        if not isinstance(key, int):
            raise TypeError(f"Unexpected key type: {key.__class__}")
        return key


def _formatObject(object, spec="yaml"):
    match spec:
        case "json":
            return json.dumps(object, indent=2, cls=_JSONEncoder)
        case "jsonc":
            return json.dumps(object, separators=(",", ":"), cls=_JSONEncoder)
        case "protobuf":
            if isinstance(object, Message):
                return str(object._message)
            if isinstance(object, (MapMessage, RepeatedMessage)):
                return str(object._messages)
            if isinstance(object, Value):
                return str(object._value)
            return format(object)
        case _:
            return yaml.dump(object, Dumper=_Dumper)


class _JSONEncoder(json.JSONEncoder):
    def default(self, o):
        if isinstance(o, (Message, MapMessage)):
            if o:
                return {key: value for key, value in o}
            return None
        if isinstance(o, RepeatedMessage):
            if o:
                return [value for value in o]
            return None
        if isinstance(o, FieldMessage):
            return o._value
        if isinstance(o, Value):
            match o._kind:
                case "struct_value" | "Struct":
                    return {key: value for key, value in o}
                case "list_value" | "ListValue":
                    return [value for value in o]
                case "string_value":
                    return o._value.string_value
                case "null_value":
                    return None
                case "number_value":
                    value = o._value.number_value
                    if value.is_integer():
                        value = int(value)
                    return value
                case "bool_value":
                    return o._value.bool_value
                case "Unknown":
                    return _UNKNOWN_TEXT
                case _:
                    return "<<UNEXPECTED>>"
        if isinstance(o, datetime.datetime):
            return o.isoformat()
        if isinstance(o, bytes):
            return o.decode("utf-8")
        return super().default(o)


class _Dumper(yaml.SafeDumper):
    def represent_str(self, data):
        return self.represent_scalar(
            "tag:yaml.org,2002:str", data, "|" if "\n" in data else None
        )

    def represent_message_dict(self, message: Message | MapMessage):
        return self.represent_dict({key: value for key, value in message})

    def represent_message_list(self, messages: RepeatedMessage):
        return self.represent_list([value for value in messages])

    def represent_message_field(self, field: FieldMessage):
        if isinstance(field._value, str):
            return self.represent_str(field._value)
        if isinstance(field._value, bytes):
            return self.represent_binary(field._value)
        if field._value is None:
            return self.represent_none(field._value)
        if isinstance(field._value, bool):  # Must be before number check
            return self.represent_bool(bool(field._value))
        if isinstance(field._value, int):
            return self.represent_int(field._value)
        if isinstance(field._value, float):
            if field._value.is_integer():
                return self.represent_int(int(field._value))
            return self.represent_float(field._value)
        if field._value is _Unknown:
            return self.represent_str(_UNKNOWN_TEXT)
        return self.represent_str("<<UNEXPECTED>>")

    def represent_value(self, value: Value):
        match value._kind:
            case "struct_value" | "Struct":
                return self.represent_dict({k: v for k, v in value})
            case "list_value" | "ListValue":
                return self.represent_list([v for v in value])
            case "string_value":
                return self.represent_str(value._value.string_value)
            case "null_value":
                return self.represent_none(None)
            case "number_value":
                value = value._value.number_value
                if value.is_integer():
                    return self.represent_int(int(value))
                return self.represent_float(value)
            case "bool_value":
                return self.represent_bool(bool(value._value.bool_value))
            case "Unknown":
                return self.represent_str(_UNKNOWN_TEXT)
            case _:
                return self.represent_str("<<UNEXPECTED>>")


_Dumper.add_representer(str, _Dumper.represent_str)
_Dumper.add_representer(Message, _Dumper.represent_message_dict)
_Dumper.add_representer(MapMessage, _Dumper.represent_message_dict)
_Dumper.add_representer(RepeatedMessage, _Dumper.represent_message_list)
_Dumper.add_representer(FieldMessage, _Dumper.represent_message_field)
_Dumper.add_representer(Value, _Dumper.represent_value)
