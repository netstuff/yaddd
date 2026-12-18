"""Value objects of the orders slice.

Simple (one value) VOs use the ``vo(...)`` one-liner with inline constraints;
``pydantic.Field`` is reserved for cases that need field-specific options
(such as ``pattern``). Constraints double as domain validation *and* as the
pydantic schema, so the same object can be used as a domain value and as a
request field.
"""

from annotated_types import Ge, Le, MaxLen, MinLen
from pydantic import Field
from yaddd_pydantic import vo


__all__ = ["CardToken", "Money", "OrderReference"]


OrderReference = vo("OrderReference", str, Field(pattern=r"^ORD-[0-9A-F]{8}$"))
Money = vo("Money", int, Ge(0), Le(999_999_999))
CardToken = vo("CardToken", str, MinLen(8), MaxLen(64), sensitive=True)
