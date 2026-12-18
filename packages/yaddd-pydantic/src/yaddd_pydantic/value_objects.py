"""Pydantic v2 value objects: VOs as first-class field types in pydantic models."""

import inspect
from collections.abc import Mapping
from typing import Annotated, Any, ClassVar, Self, cast, get_args, get_origin, overload

from pydantic import BaseModel, ConfigDict, GetCoreSchemaHandler, GetJsonSchemaHandler, TypeAdapter, create_model
from pydantic.fields import FieldInfo
from pydantic.json_schema import JsonSchemaValue
from pydantic_core import CoreSchema, core_schema

from yaddd.domain.value_object import SensitiveValueObject, ValueObject


__all__ = ["PydanticVO", "vo"]


class PydanticVO[V](ValueObject[V]):
    """``ValueObject`` validated and serialized by pydantic v2.

    Flat (single-value) VO — declare ``pydantic_type`` (the type pydantic uses
    for validation and JSON Schema)::

        class PositiveTotal(PydanticVO[int]):
            pydantic_type = Annotated[int, Gt(0)]

    For a flat one-field VO you can also use the one-liner :func:`vo`::

        PositiveTotal = vo("PositiveTotal", int, Gt(0))

    Composite (multi-field) VO — declare fields directly on the class::

        class Money(PydanticVO):
            amount: Annotated[int, Gt(0)]
            currency: Annotated[str, MinLen(3), MaxLen(3)]

        money = Money(amount=5, currency="USD")
        assert money.amount == 5
        assert money == Money({"amount": 5, "currency": "USD"})

    Behavior:

    - ``validate`` runs the ``TypeAdapter(pydantic_type)`` chain, so pydantic
      constraints double as VO validation — even outside any model;
    - a VO field in a ``BaseModel`` accepts both a raw value (validated into
      a VO instance) and an existing VO instance (kept as is);
    - serialization produces the primitive/payload: ``model_dump()`` and
      ``model_dump_json()`` contain ``vo.value``, never a VO repr;
    - JSON Schema (OpenAPI) shows the ``pydantic_type`` shape.

    Combine with ``SensitiveValueObject`` to keep masking::

        class Password(SensitiveValueObject[str], PydanticVO[str]):
            pydantic_type = Annotated[str, MinLen(8)]

    Masking is preserved: the model's ``repr`` uses the VO's masked
    ``__repr__`` and ``str`` still raises ``SensitiveValueAccessError``.
    A pydantic dump is an explicit serialization act, so ``model_dump()`` /
    ``model_dump_json()`` contain the raw value — treat dumped output as
    sensitive and keep it out of logs.
    """

    pydantic_type: ClassVar[Any]
    _payload_type: ClassVar[type[BaseModel]]

    _adapter_instance: ClassVar[TypeAdapter[Any] | None] = None

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        fields = _collect_composite_fields(cls)
        if not fields and "pydantic_type" not in cls.__dict__:
            return
        if "pydantic_type" in cls.__dict__ and not fields:
            # Flat VO: declared pydantic_type, no composite fields.
            cls._adapter_instance = None
            return
        payload_type: type[BaseModel] = create_model(
            f"{cls.__name__}Payload",
            __config__=ConfigDict(frozen=True, extra="forbid"),
            **fields,
        )
        cls._payload_type = payload_type
        cls.pydantic_type = payload_type
        cls._adapter_instance = None

    def __init__(self, *components: Any, **fields: Any) -> None:
        payload_type = getattr(type(self), "_payload_type", None)
        if payload_type is None:
            if fields or len(components) != 1:
                raise TypeError(f"{type(self).__name__}() takes a single raw value argument")
            super().__init__(components[0])
            return
        if components:
            if fields:
                raise TypeError(f"{type(self).__name__}() takes positional components or keyword fields, not both")
            if len(components) == 1 and isinstance(components[0], (Mapping, payload_type)):
                raw: Any = components[0]
            else:
                names = tuple(payload_type.model_fields)
                if len(components) > len(names):
                    raise TypeError(
                        f"{type(self).__name__}() expected at most {len(names)} components, got {len(components)}"
                    )
                raw = dict(zip(names, components))
        else:
            raw = fields
        super().__init__(raw)

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            raise AttributeError(name)
        payload_type = getattr(type(self), "_payload_type", None)
        if payload_type is None or name not in payload_type.model_fields:
            raise AttributeError(name)
        try:
            payload = self._validated_value
        except AttributeError:
            raise AttributeError(name) from None
        return getattr(payload, name)

    @classmethod
    def validate(cls, value: V) -> V:
        """Validate the raw value through the ``pydantic_type`` chain."""
        return cast("V", cls._type_adapter().validate_python(value))

    @classmethod
    def __get_pydantic_core_schema__(cls, source_type: Any, handler: GetCoreSchemaHandler) -> CoreSchema:
        """Accept raw values and VO instances; serialize to the primitive."""
        return core_schema.no_info_plain_validator_function(
            cls._accept,
            serialization=core_schema.plain_serializer_function_ser_schema(
                _serialize,
                return_schema=cls._type_adapter().core_schema,
            ),
        )

    @classmethod
    def __get_pydantic_json_schema__(cls, schema: CoreSchema, handler: GetJsonSchemaHandler) -> JsonSchemaValue:
        """JSON Schema comes from ``pydantic_type``: the primitive shape."""
        json_schema = cls._type_adapter().json_schema()
        json_schema["title"] = cls.__name__
        return json_schema

    @classmethod
    def _type_adapter(cls) -> TypeAdapter[Any]:
        """Lazily built and cached per concrete VO class."""
        adapter = cls.__dict__.get("_adapter_instance")
        if adapter is None:
            if not hasattr(cls, "pydantic_type"):
                raise TypeError(f"{cls.__name__} must define `pydantic_type` or be created with `vo(...)`")
            adapter = TypeAdapter(cls.pydantic_type)
            cls._adapter_instance = adapter
        return cast("TypeAdapter[Any]", adapter)

    @classmethod
    def _accept(cls, value: Any) -> Self:
        """Pass VO instances through; validate raw values into VOs."""
        if isinstance(value, cls):
            return value
        return cls(value)


# Composite VOs are plain PydanticVO subclasses with declared fields.


def _resolve_pydantic_type(pydantic_type: type[Any] | object, constraints: tuple[object, ...]) -> Any:
    resolved: Any = pydantic_type
    if constraints:
        annotated = cast("Any", Annotated)
        if get_origin(pydantic_type) is Annotated:
            base, *existing = get_args(pydantic_type)
            resolved = annotated[(base, *existing, *constraints)]
        else:
            resolved = annotated[(pydantic_type, *constraints)]
    return resolved


def _parse_vo_args(
    type_or_name: type[Any] | object | str,
    constraints: tuple[object, ...],
    name: str | None,
) -> tuple[str, type[Any] | object, tuple[object, ...]]:
    """Support both ``vo(name, type, *constraints)`` and legacy ``vo(type, *constraints, name=...)``."""
    if isinstance(type_or_name, str):
        if name is not None and name != type_or_name:
            raise TypeError("vo() received conflicting name arguments")
        if not constraints:
            raise TypeError("vo() missing pydantic type argument")
        return type_or_name, constraints[0], constraints[1:]
    if name is None:
        raise TypeError("vo() missing required argument: 'name'")
    return name, type_or_name, constraints


def _vo_namespace(
    *,
    name: str,
    resolved_type: Any,
    module: str | None,
    stacklevel: int,
) -> dict[str, Any]:
    if not name:
        raise ValueError("vo() requires a non-empty name")
    if module is None:
        frame = inspect.currentframe()
        for _ in range(stacklevel):
            if frame is None:
                break
            frame = frame.f_back
        module = frame.f_globals.get("__name__", __name__) if frame is not None else __name__
    return {
        "pydantic_type": resolved_type,
        "__module__": module,
        "__doc__": f"Pydantic value object wrapping {name!r}.",
        "__qualname__": name,
    }


@overload
def vo[V](
    name: str,
    pydantic_type: type[V],
    /,
    *constraints: object,
    module: str | None = None,
    sensitive: bool = False,
) -> type[PydanticVO[V]]: ...


@overload
def vo(
    name: str,
    pydantic_type: object,
    /,
    *constraints: object,
    module: str | None = None,
    sensitive: bool = False,
) -> type[PydanticVO[Any]]: ...


@overload
def vo[V](
    pydantic_type: type[V],
    /,
    *constraints: object,
    name: str,
    module: str | None = None,
    sensitive: bool = False,
) -> type[PydanticVO[V]]: ...


@overload
def vo(
    pydantic_type: object,
    /,
    *constraints: object,
    name: str,
    module: str | None = None,
    sensitive: bool = False,
) -> type[PydanticVO[Any]]: ...


def vo(
    name_or_type: str | object,
    /,
    *constraints: object,
    name: str | None = None,
    module: str | None = None,
    sensitive: bool = False,
) -> type[PydanticVO[Any]]:
    """Create a flat ``PydanticVO`` type in one line.

    Preferred (Enum-like, name first)::

        from annotated_types import Gt, Lt, MinLen

        PositiveTotal = vo("PositiveTotal", int, Gt(0))
        Percent = vo("Percent", int, Gt(0), Lt(100))
        Name = vo("Name", str, MinLen(1))

    Legacy form is also supported::

        PositiveTotal = vo(int, Gt(0), name="PositiveTotal")

    ``pydantic_type`` is the primitive type and ``constraints`` are
    ``Annotated`` metadata arguments (combined the same way as
    ``Annotated[type, *constraints]``). Pass an already-annotated type as the
    single argument to reuse it as-is.

    Constraints may be any metadata Pydantic v2 understands: ``annotated_types``
    constraints (``Gt``/``Ge``/``Lt``/``Le``, ``MinLen``/``MaxLen``, ...),
    ``pydantic.StringConstraints``, validators/serializers, ``Field(...)``, and
    other Pydantic metadata objects. Multiple constraints are passed as
    separate metadata items and keep their order; when ``pydantic_type`` is
    already ``Annotated[...]``, new constraints are appended after existing
    metadata.

    Style rule (for agents and hand-written code): prefer inline constraints so
    ``vo`` stays a concise one-liner. Use ``Field(...)`` only when a case
    requires ``Field``-specific options, such as ``pattern``::

        from pydantic import Field

        OrderReference = vo("OrderReference", str, Field(pattern=r"^ORD-[0-9A-F]{8}$"))

    For a sensitive one-value VO (token/secret) pass ``sensitive=True``::

        CardToken = vo("CardToken", str, MinLen(8), MaxLen(64), sensitive=True)

    The resulting type then also inherits ``SensitiveValueObject``: ``repr()``
    is masked and ``str()`` raises ``SensitiveValueAccessError``.

    For composite VOs with multiple fields declare a :class:`PydanticVO`
    subclass with field annotations.
    """
    vo_name, pydantic_type, constraints = _parse_vo_args(name_or_type, constraints, name)
    resolved = _resolve_pydantic_type(pydantic_type, constraints)
    namespace = _vo_namespace(name=vo_name, resolved_type=resolved, module=module, stacklevel=2)
    bases: tuple[type[Any], ...] = (SensitiveValueObject, PydanticVO) if sensitive else (PydanticVO,)
    return type(vo_name, bases, namespace)


def _collect_composite_fields(cls: type[PydanticVO[Any]]) -> dict[str, Any]:
    """Collect field annotations from a composite ``PydanticVO`` subclass."""
    fields: dict[str, Any] = {}
    mro = cast("tuple[type[Any], ...]", cls.__mro__)
    for klass in reversed(mro):
        if klass is PydanticVO or PydanticVO not in klass.__mro__:
            continue
        names = inspect.get_annotations(klass, eval_str=True)
        if not names:
            continue
        for field_name, annotation in names.items():
            if field_name.startswith("_") or field_name == "pydantic_type":
                continue
            default = klass.__dict__.get(field_name, ...)
            if isinstance(default, FieldInfo):
                # `name: Annotated[int, Field(gt=0)] = Field(description=...)`-style not expected,
                # but keep the FieldInfo as the pydantic field definition.
                pass
            elif default is ...:
                default = next(
                    (item for item in get_args(annotation)[1:] if isinstance(item, FieldInfo)),
                    ...,
                )
            fields[field_name] = (annotation, default)
            if field_name in klass.__dict__ and not isinstance(klass.__dict__[field_name], property):
                # Remove class attribute so the declared field remains annotation-driven.
                try:
                    delattr(klass, field_name)
                except AttributeError:
                    pass
    return fields


def _serialize(vo: ValueObject[Any]) -> Any:
    return vo.value
