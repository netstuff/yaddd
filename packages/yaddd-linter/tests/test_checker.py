"""Tests for yaddd_linter checker rules."""

from pathlib import Path

from yaddd_linter.checker import (
    AggregateBaseChecker,
    AggregateModuleChecker,
    AggregateMutationChecker,
    ApplicationBaseChecker,
    ApplicationSerializationChecker,
    DomainClassRoleChecker,
    EntityPlacementChecker,
    LayerIsolationChecker,
    ModuleShapeChecker,
    PresentationSchemaChecker,
    collect_aggregate_names,
)
from yaddd_linter.config import LayerPolicy


def _tmp_file(tmp_path: Path, name: str, source: str) -> Path:
    path = tmp_path / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(source, encoding="utf-8")
    return path


class TestLayerIsolationChecker:
    def test_domain_imports_application(self, tmp_path: Path) -> None:
        path = _tmp_file(
            tmp_path,
            "packages/yaddd/src/yaddd/domain/order.py",
            "from yaddd.application.commands import CreateOrder\n",
        )
        violations = LayerIsolationChecker().check(path, path.read_text())
        assert len(violations) == 1
        assert violations[0].code == "YDDD003"
        assert "domain layer imports from application layer" in violations[0].message

    def test_application_imports_domain(self, tmp_path: Path) -> None:
        path = _tmp_file(
            tmp_path,
            "packages/yaddd/src/yaddd/application/service.py",
            "from yaddd.domain.order import Order\n",
        )
        violations = LayerIsolationChecker().check(path, path.read_text())
        assert len(violations) == 0

    def test_stdlib_import_allowed(self, tmp_path: Path) -> None:
        path = _tmp_file(
            tmp_path,
            "packages/yaddd/src/yaddd/domain/order.py",
            "from dataclasses import dataclass\nfrom uuid import UUID\n",
        )
        violations = LayerIsolationChecker().check(path, path.read_text())
        assert len(violations) == 0

    def test_infrastructure_imports_application(self, tmp_path: Path) -> None:
        path = _tmp_file(
            tmp_path,
            "packages/yaddd/src/yaddd/infrastructure/repo.py",
            "from yaddd.application.uow import UnitOfWork\n",
        )
        violations = LayerIsolationChecker().check(path, path.read_text())
        assert len(violations) == 0

    def test_domain_imports_third_party(self, tmp_path: Path) -> None:
        path = _tmp_file(
            tmp_path,
            "packages/yaddd/src/yaddd/domain/order.py",
            "import sqlalchemy\n",
        )
        violations = LayerIsolationChecker().check(path, path.read_text())
        assert len(violations) == 1
        assert violations[0].code == "YDDD004"
        assert "Domain layer imports third-party module" in violations[0].message

    def test_application_imports_third_party_allowed(self, tmp_path: Path) -> None:
        path = _tmp_file(
            tmp_path,
            "packages/yaddd/src/yaddd/application/service.py",
            "import sqlalchemy\n",
        )
        violations = LayerIsolationChecker().check(path, path.read_text())
        assert len(violations) == 0

    def test_plugin_imports_another_plugin(self, tmp_path: Path) -> None:
        path = _tmp_file(
            tmp_path,
            "packages/yaddd-sqlalchemy/src/yaddd_sqlalchemy/repo.py",
            "from yaddd_pydantic.value_objects import PydanticVO\n",
        )
        violations = LayerIsolationChecker().check(path, path.read_text())
        assert len(violations) == 1
        assert violations[0].code == "YDDD005"
        assert "yaddd_sqlalchemy" in violations[0].message
        assert "yaddd_pydantic" in violations[0].message

    def test_plugin_imports_core_allowed(self, tmp_path: Path) -> None:
        path = _tmp_file(
            tmp_path,
            "packages/yaddd-sqlalchemy/src/yaddd_sqlalchemy/repo.py",
            "from yaddd.domain.entities import AggregateRoot\n",
        )
        violations = LayerIsolationChecker().check(path, path.read_text())
        assert len(violations) == 0

    def test_src_layout_with_any_package_name_is_recognised(self, tmp_path: Path) -> None:
        path = _tmp_file(
            tmp_path,
            "apps/orders/src/orders/domain/order.py",
            "from orders.application.commands import CreateOrder\n",
        )

        violations = LayerIsolationChecker().check(path, path.read_text())

        assert len(violations) == 1
        assert violations[0].code == "YDDD003"

    def test_domain_imports_serialization_plugin_allowed(self, tmp_path: Path) -> None:
        path = _tmp_file(
            tmp_path,
            "packages/yaddd/src/yaddd/domain/order.py",
            "from yaddd_pydantic import PydanticVO\n",
        )

        violations = LayerIsolationChecker().check(path, path.read_text())

        assert len(violations) == 0

    def test_domain_imports_pydantic_for_constraints_allowed(self, tmp_path: Path) -> None:
        path = _tmp_file(
            tmp_path,
            "packages/yaddd/src/yaddd/domain/order.py",
            "from pydantic import Field\n",
        )

        violations = LayerIsolationChecker().check(path, path.read_text())

        assert len(violations) == 0

    def test_domain_imports_persistence_plugin_flagged(self, tmp_path: Path) -> None:
        path = _tmp_file(
            tmp_path,
            "packages/yaddd/src/yaddd/domain/order.py",
            "from yaddd_sqlalchemy import SqlCrudRepository\n",
        )

        violations = LayerIsolationChecker().check(path, path.read_text())

        assert len(violations) == 1
        assert violations[0].code == "YDDD004"

    def test_src_layout_infrastructure_imports_domain(self, tmp_path: Path) -> None:
        path = _tmp_file(
            tmp_path,
            "apps/orders/src/orders/infrastructure/db.py",
            "from orders.domain.order import Order\n",
        )

        violations = LayerIsolationChecker().check(path, path.read_text())

        assert len(violations) == 0

    def test_flat_layout_domain_imports_application(self, tmp_path: Path) -> None:
        path = _tmp_file(
            tmp_path,
            "app/domain/order.py",
            "from app.application.commands import CreateOrder\n",
        )

        violations = LayerIsolationChecker().check(path, path.read_text())

        assert len(violations) == 1
        assert violations[0].code == "YDDD003"

    def test_flat_layout_domain_imports_own_package(self, tmp_path: Path) -> None:
        path = _tmp_file(
            tmp_path,
            "app/domain/order.py",
            "from app.domain.value_objects import Money\n",
        )

        violations = LayerIsolationChecker().check(path, path.read_text())

        assert len(violations) == 0

    def test_flat_layout_domain_imports_third_party(self, tmp_path: Path) -> None:
        path = _tmp_file(
            tmp_path,
            "app/domain/order.py",
            "import sqlalchemy\n",
        )

        violations = LayerIsolationChecker().check(path, path.read_text())

        assert len(violations) == 1
        assert violations[0].code == "YDDD004"

    def test_flat_layout_domain_imports_foreign_top_level_package(self, tmp_path: Path) -> None:
        path = _tmp_file(
            tmp_path,
            "app/domain/order.py",
            "from lib.util import helper\n",
        )

        violations = LayerIsolationChecker().check(path, path.read_text())

        assert len(violations) == 1
        assert violations[0].code == "YDDD004"

    def test_test_file_imports_project_package(self, tmp_path: Path) -> None:
        _tmp_file(tmp_path, "app/domain/order.py", "class Order: ...\n")
        path = _tmp_file(
            tmp_path,
            "tests/test_order.py",
            "from app.domain.order import Order\n",
        )

        violations = LayerIsolationChecker().check(path, path.read_text())

        assert violations == []

    def test_typeshed_import_is_not_third_party(self, tmp_path: Path) -> None:
        path = _tmp_file(
            tmp_path,
            "apps/orders/src/orders/application/service.py",
            "from _typeshed import DataclassInstance\n",
        )

        violations = LayerIsolationChecker().check(path, path.read_text())

        assert violations == []

    def test_slice_first_layout_own_package_is_first_party(self, tmp_path: Path) -> None:
        path = _tmp_file(
            tmp_path,
            "app/orders/domain/order.py",
            "from app.orders.domain.value_objects import Money\n",
        )

        violations = LayerIsolationChecker().check(path, path.read_text())

        assert violations == []

    def test_slice_first_layout_domain_imports_application(self, tmp_path: Path) -> None:
        path = _tmp_file(
            tmp_path,
            "app/orders/domain/order.py",
            "from app.orders.application.commands import CreateOrder\n",
        )

        violations = LayerIsolationChecker().check(path, path.read_text())

        assert len(violations) == 1
        assert violations[0].code == "YDDD003"

    def test_slice_first_layout_domain_imports_other_slice_domain(self, tmp_path: Path) -> None:
        path = _tmp_file(
            tmp_path,
            "app/orders/domain/order.py",
            "from app.billing.domain.invoice import Invoice\n",
        )

        violations = LayerIsolationChecker().check(path, path.read_text())

        assert violations == []

    def test_slice_first_layout_domain_imports_other_slice_application(self, tmp_path: Path) -> None:
        path = _tmp_file(
            tmp_path,
            "app/orders/domain/order.py",
            "from app.billing.application.commands import IssueInvoice\n",
        )

        violations = LayerIsolationChecker().check(path, path.read_text())

        assert len(violations) == 1
        assert violations[0].code == "YDDD003"

    def test_slice_first_layout_domain_imports_third_party(self, tmp_path: Path) -> None:
        path = _tmp_file(
            tmp_path,
            "app/orders/domain/order.py",
            "import sqlalchemy\n",
        )

        violations = LayerIsolationChecker().check(path, path.read_text())

        assert len(violations) == 1
        assert violations[0].code == "YDDD004"

    def test_slice_first_layout_application_imports_domain(self, tmp_path: Path) -> None:
        path = _tmp_file(
            tmp_path,
            "app/orders/application/service.py",
            "from app.orders.domain.order import Order\n",
        )

        violations = LayerIsolationChecker().check(path, path.read_text())

        assert violations == []

    def test_slice_first_src_layout_is_recognised(self, tmp_path: Path) -> None:
        path = _tmp_file(
            tmp_path,
            "src/app/orders/domain/order.py",
            "from app.orders.application.commands import CreateOrder\n",
        )

        violations = LayerIsolationChecker().check(path, path.read_text())

        assert len(violations) == 1
        assert violations[0].code == "YDDD003"


class TestLayerPolicy:
    def test_application_third_party_denied_with_policy(self, tmp_path: Path) -> None:
        path = _tmp_file(
            tmp_path,
            "apps/orders/src/orders/application/service.py",
            "import sqlalchemy\n",
        )
        policy = {"application": LayerPolicy(imports=frozenset({"domain", "application"}))}

        violations = LayerIsolationChecker(policy).check(path, path.read_text())

        assert len(violations) == 1
        assert violations[0].code == "YDDD004"

    def test_domain_pydantic_allowed_with_policy(self, tmp_path: Path) -> None:
        path = _tmp_file(
            tmp_path,
            "apps/orders/src/orders/domain/order.py",
            "from pydantic import Field\n",
        )
        policy = {
            "domain": LayerPolicy(
                imports=frozenset({"domain"}),
                third_party=frozenset({"pydantic"}),
            )
        }

        violations = LayerIsolationChecker(policy).check(path, path.read_text())

        assert violations == []

    def test_infrastructure_sqlalchemy_allowed_with_policy(self, tmp_path: Path) -> None:
        path = _tmp_file(
            tmp_path,
            "apps/orders/src/orders/infrastructure/db.py",
            "import sqlalchemy\n",
        )
        policy = {
            "infrastructure": LayerPolicy(
                imports=frozenset({"domain", "application", "infrastructure"}),
                third_party=frozenset({"sqlalchemy"}),
            )
        }

        violations = LayerIsolationChecker(policy).check(path, path.read_text())

        assert violations == []

    def test_policy_imports_replace_legacy_layers(self, tmp_path: Path) -> None:
        path = _tmp_file(
            tmp_path,
            "apps/orders/src/orders/domain/order.py",
            "from orders.application.commands import CreateOrder\n",
        )
        policy = {"domain": LayerPolicy(imports=frozenset({"domain", "application"}))}

        violations = LayerIsolationChecker(policy).check(path, path.read_text())

        assert violations == []

    def test_dotted_third_party_entry_allows_exact_module(self, tmp_path: Path) -> None:
        path = _tmp_file(
            tmp_path,
            "apps/orders/src/orders/application/sessions.py",
            "from sqlalchemy.ext.asyncio import AsyncSession\n",
        )
        policy = {
            "application": LayerPolicy(
                imports=frozenset({"domain", "application"}),
                third_party=frozenset({"sqlalchemy.ext.asyncio"}),
            )
        }

        violations = LayerIsolationChecker(policy).check(path, path.read_text())

        assert violations == []

    def test_dotted_third_party_entry_allows_submodules(self, tmp_path: Path) -> None:
        path = _tmp_file(
            tmp_path,
            "apps/orders/src/orders/application/sessions.py",
            "from sqlalchemy.ext.asyncio.session import AsyncSession\n",
        )
        policy = {
            "application": LayerPolicy(
                imports=frozenset({"domain", "application"}),
                third_party=frozenset({"sqlalchemy.ext.asyncio"}),
            )
        }

        violations = LayerIsolationChecker(policy).check(path, path.read_text())

        assert violations == []

    def test_dotted_third_party_entry_does_not_allow_parent_package(self, tmp_path: Path) -> None:
        path = _tmp_file(
            tmp_path,
            "apps/orders/src/orders/application/service.py",
            "import sqlalchemy\n",
        )
        policy = {
            "application": LayerPolicy(
                imports=frozenset({"domain", "application"}),
                third_party=frozenset({"sqlalchemy.ext.asyncio"}),
            )
        }

        violations = LayerIsolationChecker(policy).check(path, path.read_text())

        assert len(violations) == 1
        assert violations[0].code == "YDDD004"

    def test_top_level_third_party_entry_allows_submodules(self, tmp_path: Path) -> None:
        path = _tmp_file(
            tmp_path,
            "apps/orders/src/orders/presentation/router.py",
            "from fastapi.responses import JSONResponse\n",
        )
        policy = {
            "presentation": LayerPolicy(
                imports=frozenset({"domain", "application", "presentation"}),
                third_party=frozenset({"fastapi"}),
            )
        }

        violations = LayerIsolationChecker(policy).check(path, path.read_text())

        assert violations == []


class TestAggregateMutationChecker:
    def test_mutation_outside_aggregate(self, tmp_path: Path) -> None:
        source = """
from yaddd.domain.entities import AggregateRoot
from uuid import UUID

class Order(AggregateRoot):
    id: UUID
    status: str

    def pay(self) -> None:
        self.status = "paid"

async def bad_handler(order: Order) -> None:
    order.status = "shipped"
"""
        path = _tmp_file(tmp_path, "app.py", source)
        aggregates = collect_aggregate_names([path])
        violations = AggregateMutationChecker(aggregates).check(path, source)
        assert len(violations) == 1
        assert violations[0].code == "YDDD001"
        assert "status" in violations[0].message
        assert "order" in violations[0].message

    def test_self_mutation_inside_aggregate_allowed(self, tmp_path: Path) -> None:
        source = """
from yaddd.domain.entities import AggregateRoot
from uuid import UUID

class Order(AggregateRoot):
    id: UUID
    status: str

    def pay(self) -> None:
        self.status = "paid"
"""
        path = _tmp_file(tmp_path, "app.py", source)
        aggregates = collect_aggregate_names([path])
        violations = AggregateMutationChecker(aggregates).check(path, source)
        assert len(violations) == 0

    def test_mutation_of_constructed_aggregate(self, tmp_path: Path) -> None:
        source = """
from yaddd.domain.entities import AggregateRoot
from uuid import UUID

class Order(AggregateRoot):
    id: UUID
    status: str

def create() -> None:
    order = Order(id=UUID(int=0), status="new")
    order.status = "paid"
"""
        path = _tmp_file(tmp_path, "app.py", source)
        aggregates = collect_aggregate_names([path])
        violations = AggregateMutationChecker(aggregates).check(path, source)
        assert len(violations) == 1
        assert violations[0].code == "YDDD001"

    def test_mutating_call_on_aggregate_attribute(self, tmp_path: Path) -> None:
        source = """
from yaddd.domain.entities import AggregateRoot
from uuid import UUID

class Order(AggregateRoot):
    id: UUID
    items: list[str]

def bad_handler(order: Order) -> None:
    order.items.append("new")
"""
        path = _tmp_file(tmp_path, "app.py", source)
        aggregates = collect_aggregate_names([path])
        violations = AggregateMutationChecker(aggregates).check(path, source)
        assert len(violations) == 1
        assert violations[0].code == "YDDD002"


class TestAggregateBaseChecker:
    def test_bare_dataclass_in_aggregates(self, tmp_path: Path) -> None:
        source = """
from dataclasses import dataclass
from uuid import UUID


@dataclass
class Order:
    id: UUID
    status: str
"""
        path = _tmp_file(tmp_path, "app/domain/orders/aggregates/order.py", source)
        violations = AggregateBaseChecker().check(path, source)
        assert len(violations) == 1
        assert violations[0].code == "YDDD006"
        assert "Order" in violations[0].message

    def test_aggregate_root_subclass_allowed(self, tmp_path: Path) -> None:
        source = """
from uuid import UUID

from yaddd import AggregateRoot


class Order(AggregateRoot):
    id: UUID
    status: str
"""
        path = _tmp_file(tmp_path, "app/domain/orders/aggregates/order.py", source)
        violations = AggregateBaseChecker().check(path, source)
        assert len(violations) == 0

    def test_entity_subclass_allowed(self, tmp_path: Path) -> None:
        source = """
from uuid import UUID

from yaddd.domain import Entity


class OrderLine(Entity):
    id: UUID
"""
        path = _tmp_file(tmp_path, "app/domain/orders/aggregates/order_line.py", source)
        violations = AggregateBaseChecker().check(path, source)
        assert len(violations) == 0

    def test_abstract_class_allowed(self, tmp_path: Path) -> None:
        source = """
from abc import ABC


class OrderBase(ABC):
    pass
"""
        path = _tmp_file(tmp_path, "app/domain/orders/aggregates/order_base.py", source)
        violations = AggregateBaseChecker().check(path, source)
        assert len(violations) == 0

    def test_class_outside_aggregates_dir_allowed(self, tmp_path: Path) -> None:
        source = """
from uuid import UUID

from yaddd_pydantic import PydanticVO


class Money(PydanticVO):
    amount: int
"""
        path = _tmp_file(tmp_path, "app/domain/orders/value_objects.py", source)
        violations = AggregateBaseChecker().check(path, source)
        assert len(violations) == 0

    def test_class_outside_domain_layer_allowed(self, tmp_path: Path) -> None:
        source = """
class OrderRow:
    pass
"""
        path = _tmp_file(tmp_path, "app/infrastructure/database/aggregates/order.py", source)
        violations = AggregateBaseChecker().check(path, source)
        assert len(violations) == 0


class TestAggregateModuleChecker:
    def test_clean_aggregate_module_allowed(self, tmp_path: Path) -> None:
        source = '''"""The Order aggregate."""

from uuid import UUID

from yaddd import AggregateRoot

__all__ = ["Order"]


class Order(AggregateRoot):
    id: UUID
    status: str
'''
        path = _tmp_file(tmp_path, "app/domain/orders/aggregates/order.py", source)
        violations = AggregateModuleChecker().check(path, source)
        assert len(violations) == 0

    def test_second_class_flagged(self, tmp_path: Path) -> None:
        source = """
from yaddd import AggregateRoot


class Order(AggregateRoot):
    status: str


class Payment(AggregateRoot):
    amount: int
"""
        path = _tmp_file(tmp_path, "app/domain/orders/aggregates/order.py", source)
        violations = AggregateModuleChecker().check(path, source)
        assert len(violations) == 1
        assert violations[0].code == "YDDD008"
        assert "Payment" in violations[0].message

    def test_module_level_function_flagged(self, tmp_path: Path) -> None:
        source = """
from yaddd import AggregateRoot


class Order(AggregateRoot):
    status: str


def helper() -> None:
    pass
"""
        path = _tmp_file(tmp_path, "app/domain/orders/aggregates/order.py", source)
        violations = AggregateModuleChecker().check(path, source)
        assert len(violations) == 1
        assert violations[0].code == "YDDD008"
        assert "helper" in violations[0].message

    def test_module_level_constant_flagged(self, tmp_path: Path) -> None:
        source = """
from yaddd import AggregateRoot

MAX_TOTAL = 1000


class Order(AggregateRoot):
    status: str
"""
        path = _tmp_file(tmp_path, "app/domain/orders/aggregates/order.py", source)
        violations = AggregateModuleChecker().check(path, source)
        assert len(violations) == 1
        assert violations[0].code == "YDDD008"
        assert "constants.py" in violations[0].message

    def test_module_name_mismatch_flagged(self, tmp_path: Path) -> None:
        source = """
from yaddd import AggregateRoot


class Order(AggregateRoot):
    status: str
"""
        path = _tmp_file(tmp_path, "app/domain/orders/aggregates/payment.py", source)
        violations = AggregateModuleChecker().check(path, source)
        assert len(violations) == 1
        assert violations[0].code == "YDDD008"
        assert "payment" in violations[0].message

    def test_snake_case_module_name_allowed(self, tmp_path: Path) -> None:
        source = """
from yaddd import AggregateRoot


class OrderLine(AggregateRoot):
    sku: str
"""
        path = _tmp_file(tmp_path, "app/domain/orders/aggregates/order_line.py", source)
        violations = AggregateModuleChecker().check(path, source)
        assert len(violations) == 0

    def test_init_module_skipped(self, tmp_path: Path) -> None:
        source = "MAX_TOTAL = 1000\n"
        path = _tmp_file(tmp_path, "app/domain/orders/aggregates/__init__.py", source)
        violations = AggregateModuleChecker().check(path, source)
        assert len(violations) == 0

    def test_module_outside_aggregates_dir_skipped(self, tmp_path: Path) -> None:
        source = """
MAX_TOTAL = 1000


def helper() -> None:
    pass
"""
        path = _tmp_file(tmp_path, "app/domain/orders/constants.py", source)
        violations = AggregateModuleChecker().check(path, source)
        assert len(violations) == 0


class TestApplicationBaseChecker:
    def test_bare_dataclass_command(self, tmp_path: Path) -> None:
        source = """
from dataclasses import dataclass


@dataclass
class PlaceOrder:
    reference: str
    total: int
"""
        path = _tmp_file(tmp_path, "app/application/commands.py", source)
        violations = ApplicationBaseChecker().check(path, source)
        assert len(violations) == 1
        assert violations[0].code == "YDDD007"
        assert "PlaceOrder" in violations[0].message

    def test_pydantic_command(self, tmp_path: Path) -> None:
        source = """
from pydantic import BaseModel


class PlaceOrder(BaseModel):
    reference: str
"""
        path = _tmp_file(tmp_path, "app/application/commands.py", source)
        violations = ApplicationBaseChecker().check(path, source)
        assert len(violations) == 1
        assert violations[0].code == "YDDD007"

    def test_command_subclass_allowed(self, tmp_path: Path) -> None:
        source = """
from yaddd import Command


class PlaceOrder(Command):
    reference: str
"""
        path = _tmp_file(tmp_path, "app/application/commands.py", source)
        violations = ApplicationBaseChecker().check(path, source)
        assert len(violations) == 0

    def test_query_subclass_allowed(self, tmp_path: Path) -> None:
        source = """
from uuid import UUID

from yaddd import Query


class GetOrder(Query):
    order_id: UUID
"""
        path = _tmp_file(tmp_path, "app/application/commands.py", source)
        violations = ApplicationBaseChecker().check(path, source)
        assert len(violations) == 0

    def test_bare_dataclass_dto(self, tmp_path: Path) -> None:
        source = """
from dataclasses import dataclass


@dataclass
class OrderDTO:
    order_id: int
"""
        path = _tmp_file(tmp_path, "app/application/dto.py", source)
        violations = ApplicationBaseChecker().check(path, source)
        assert len(violations) == 1
        assert violations[0].code == "YDDD007"

    def test_dto_subclass_allowed(self, tmp_path: Path) -> None:
        source = """
from yaddd import DTO


class OrderDTO(DTO):
    order_id: int
"""
        path = _tmp_file(tmp_path, "app/application/dto.py", source)
        violations = ApplicationBaseChecker().check(path, source)
        assert len(violations) == 0

    def test_constants_holder_allowed(self, tmp_path: Path) -> None:
        source = """
class OrderPayloadKey:
    ORDER_ID = "order_id"
    REFERENCE = "reference"
"""
        path = _tmp_file(tmp_path, "app/application/dto.py", source)
        violations = ApplicationBaseChecker().check(path, source)
        assert len(violations) == 0

    def test_abstract_class_allowed(self, tmp_path: Path) -> None:
        source = """
from abc import ABC


class BaseCommand(ABC):
    reference: str
"""
        path = _tmp_file(tmp_path, "app/application/commands.py", source)
        violations = ApplicationBaseChecker().check(path, source)
        assert len(violations) == 0

    def test_commands_module_outside_application_allowed(self, tmp_path: Path) -> None:
        source = """
from dataclasses import dataclass


@dataclass
class CliOptions:
    verbose: bool
"""
        path = _tmp_file(tmp_path, "app/presentation/commands.py", source)
        violations = ApplicationBaseChecker().check(path, source)
        assert len(violations) == 0


class TestPresentationSchemaChecker:
    def test_request_without_to_message(self, tmp_path: Path) -> None:
        source = """
from pydantic import BaseModel


class PlaceOrderRequest(BaseModel):
    reference: str
"""
        path = _tmp_file(tmp_path, "app/presentation/api/schemas.py", source)
        violations = PresentationSchemaChecker().check(path, source)
        assert len(violations) == 1
        assert violations[0].code == "YDDD009"
        assert "to_message" in violations[0].message

    def test_request_with_to_message_allowed(self, tmp_path: Path) -> None:
        source = """
from yaddd_pydantic import PydanticRequestSchema


class PlaceOrderRequest(PydanticRequestSchema):
    reference: str

    def to_message(self):
        return None
"""
        path = _tmp_file(tmp_path, "app/presentation/api/schemas.py", source)
        violations = PresentationSchemaChecker().check(path, source)
        assert len(violations) == 0

    def test_application_response_without_from_dto(self, tmp_path: Path) -> None:
        source = """
from yaddd_pydantic import PydanticApplicationResponse


class OrderResponse(PydanticApplicationResponse):
    reference: str
"""
        path = _tmp_file(tmp_path, "app/presentation/api/schemas.py", source)
        violations = PresentationSchemaChecker().check(path, source)
        assert len(violations) == 1
        assert violations[0].code == "YDDD009"
        assert "from_dto" in violations[0].message

    def test_application_response_with_from_dto_allowed(self, tmp_path: Path) -> None:
        source = """
from yaddd_pydantic import PydanticApplicationResponse


class OrderResponse(PydanticApplicationResponse):
    reference: str

    @classmethod
    def from_dto(cls, dto):
        return cls(reference=dto.reference)
"""
        path = _tmp_file(tmp_path, "app/presentation/api/schemas.py", source)
        violations = PresentationSchemaChecker().check(path, source)
        assert len(violations) == 0

    def test_plain_response_allowed(self, tmp_path: Path) -> None:
        source = """
from pydantic import BaseModel


class ErrorResponse(BaseModel):
    code: str
    message: str
"""
        path = _tmp_file(tmp_path, "app/presentation/api/schemas.py", source)
        violations = PresentationSchemaChecker().check(path, source)
        assert len(violations) == 0

    def test_abstract_request_allowed(self, tmp_path: Path) -> None:
        source = """
from abc import ABC


class BaseRequest(ABC):
    pass
"""
        path = _tmp_file(tmp_path, "app/presentation/api/schemas.py", source)
        violations = PresentationSchemaChecker().check(path, source)
        assert len(violations) == 0

    def test_schemas_outside_presentation_skipped(self, tmp_path: Path) -> None:
        source = """
class PlaceOrderRequest:
    reference: str
"""
        path = _tmp_file(tmp_path, "app/application/schemas.py", source)
        violations = PresentationSchemaChecker().check(path, source)
        assert len(violations) == 0

    def test_non_schemas_file_skipped(self, tmp_path: Path) -> None:
        source = """
class PlaceOrderRequest:
    reference: str
"""
        path = _tmp_file(tmp_path, "app/presentation/api/orders.py", source)
        violations = PresentationSchemaChecker().check(path, source)
        assert len(violations) == 0

    def test_schemas_package_module_checked(self, tmp_path: Path) -> None:
        source = """
from pydantic import BaseModel


class PlaceOrderRequest(BaseModel):
    reference: str
"""
        path = _tmp_file(tmp_path, "app/presentation/api/schemas/orders.py", source)
        violations = PresentationSchemaChecker().check(path, source)
        assert len(violations) == 1
        assert violations[0].code == "YDDD009"


class TestDomainClassRoleChecker:
    def test_enum_allowed_only_in_constants(self, tmp_path: Path) -> None:
        source = """
from enum import StrEnum

class Status(StrEnum):
    NEW = "new"
"""
        path = _tmp_file(tmp_path, "app/domain/orders/constants.py", source)
        assert DomainClassRoleChecker().check(path, source) == []

        bad = _tmp_file(tmp_path, "app/domain/orders/value_objects.py", source)
        violations = DomainClassRoleChecker().check(bad, source)
        assert len(violations) == 1
        assert violations[0].code == "YDDD012"

    def test_value_object_must_use_sanctioned_base(self, tmp_path: Path) -> None:
        source = """
class Money:
    amount: int
"""
        path = _tmp_file(tmp_path, "app/domain/orders/value_objects.py", source)
        violations = DomainClassRoleChecker().check(path, source)
        assert len(violations) == 1
        assert violations[0].code == "YDDD012"

    def test_pydantic_vo_allowed(self, tmp_path: Path) -> None:
        source = """
from yaddd_pydantic import PydanticVO

class Money(PydanticVO[int]):
    pass
"""
        path = _tmp_file(tmp_path, "app/domain/orders/value_objects.py", source)
        assert DomainClassRoleChecker().check(path, source) == []

    def test_rule_protocol_allowed_plain_class_forbidden(self, tmp_path: Path) -> None:
        allowed = """
from typing import Protocol

class OrderState(Protocol):
    total: int
"""
        path = _tmp_file(tmp_path, "app/domain/orders/rules.py", allowed)
        assert DomainClassRoleChecker().check(path, allowed) == []

        bad = """
class RandomHelper:
    pass
"""
        path = _tmp_file(tmp_path, "app/domain/orders/rules.py", bad)
        violations = DomainClassRoleChecker().check(path, bad)
        assert len(violations) == 1
        assert violations[0].code == "YDDD012"

    def test_constants_plain_class_with_methods_forbidden(self, tmp_path: Path) -> None:
        source = """
class Status:
    NEW = "new"

    def bad(self) -> str:
        return self.NEW
"""
        path = _tmp_file(tmp_path, "app/domain/orders/constants.py", source)
        violations = DomainClassRoleChecker().check(path, source)
        assert len(violations) == 1
        assert violations[0].code == "YDDD012"

    def test_entity_in_entities_package_allowed(self, tmp_path: Path) -> None:
        source = """
from yaddd import Entity


class OrderLine(Entity):
    quantity: int
"""
        path = _tmp_file(tmp_path, "app/domain/orders/entities/order_line.py", source)
        assert DomainClassRoleChecker().check(path, source) == []

    def test_random_domain_module_class_forbidden(self, tmp_path: Path) -> None:
        source = """
class Something:
    pass
"""
        path = _tmp_file(tmp_path, "app/domain/orders/misc_model.py", source)
        violations = DomainClassRoleChecker().check(path, source)
        assert len(violations) == 1
        assert violations[0].code == "YDDD012"


class TestModuleShapeChecker:
    def test_grab_bag_module_name_flagged(self, tmp_path: Path) -> None:
        path = _tmp_file(tmp_path, "app/application/helpers.py", "X = 1\n")
        violations = ModuleShapeChecker().check(path, "X = 1\n")
        assert len(violations) == 1
        assert violations[0].code == "YDDD010"
        assert "Grab-bag" in violations[0].message

    def test_too_many_lines_flagged(self, tmp_path: Path) -> None:
        source = "X = 1\n" * 301
        path = _tmp_file(tmp_path, "app/application/orders.py", source)
        violations = ModuleShapeChecker().check(path, source)
        assert any("lines" in v.message for v in violations)

    def test_too_many_public_names_flagged(self, tmp_path: Path) -> None:
        source = "\n".join(f"VALUE_{index} = {index}" for index in range(11))
        path = _tmp_file(tmp_path, "app/application/orders.py", source)
        violations = ModuleShapeChecker().check(path, source)
        assert any("public names" in v.message for v in violations)

    def test_private_and_dunder_names_not_counted(self, tmp_path: Path) -> None:
        source = "\n".join([f"_{index} = {index}" for index in range(15)] + ['__all__ = ["A"]', "A = 1"])
        path = _tmp_file(tmp_path, "app/application/orders.py", source)
        violations = ModuleShapeChecker().check(path, source)
        assert len(violations) == 0

    def test_small_module_allowed(self, tmp_path: Path) -> None:
        source = """
class OrderService:
    pass


def place_order() -> None:
    pass
"""
        path = _tmp_file(tmp_path, "app/application/orders.py", source)
        violations = ModuleShapeChecker().check(path, source)
        assert len(violations) == 0

    def test_init_module_skipped(self, tmp_path: Path) -> None:
        source = "\n".join(f"from app.application.m{index} import X{index}" for index in range(20))
        path = _tmp_file(tmp_path, "app/application/__init__.py", source)
        violations = ModuleShapeChecker().check(path, source)
        assert len(violations) == 0

    def test_test_module_size_not_checked(self, tmp_path: Path) -> None:
        source = "def test_x() -> None:\n    pass\n" * 100
        path = _tmp_file(tmp_path, "tests/unit/test_orders.py", source)
        violations = ModuleShapeChecker().check(path, source)
        assert len(violations) == 0

    def test_custom_thresholds(self, tmp_path: Path) -> None:
        source = "A = 1\nB = 2\n"
        path = _tmp_file(tmp_path, "app/application/orders.py", source)
        violations = ModuleShapeChecker(max_lines=300, max_public_names=1).check(path, source)
        assert any("public names" in v.message for v in violations)


class TestApplicationSerializationChecker:
    def test_to_payload_in_application_flagged(self, tmp_path: Path) -> None:
        source = """
class HealthReport:
    def to_payload(self) -> dict:
        return {}
"""
        path = _tmp_file(tmp_path, "app/application/health.py", source)
        violations = ApplicationSerializationChecker().check(path, source)
        assert len(violations) == 1
        assert violations[0].code == "YDDD011"
        assert "to_payload" in violations[0].message

    def test_to_json_in_application_flagged(self, tmp_path: Path) -> None:
        source = """
class OrderDTO:
    def to_json(self) -> str:
        return ""
"""
        path = _tmp_file(tmp_path, "app/application/dto.py", source)
        violations = ApplicationSerializationChecker().check(path, source)
        assert len(violations) == 1
        assert violations[0].code == "YDDD011"

    def test_plain_application_class_allowed(self, tmp_path: Path) -> None:
        source = """
class HealthReport:
    @property
    def ready(self) -> bool:
        return True
"""
        path = _tmp_file(tmp_path, "app/application/health.py", source)
        violations = ApplicationSerializationChecker().check(path, source)
        assert len(violations) == 0

    def test_to_payload_in_presentation_allowed(self, tmp_path: Path) -> None:
        source = """
class HealthRenderer:
    def to_payload(self) -> dict:
        return {}
"""
        path = _tmp_file(tmp_path, "app/presentation/worker/health.py", source)
        violations = ApplicationSerializationChecker().check(path, source)
        assert len(violations) == 0


class TestEntityPlacementChecker:
    def test_entity_in_aggregates_flagged(self, tmp_path: Path) -> None:
        source = """
from yaddd import Entity


class OrderLine(Entity):
    quantity: int
"""
        path = _tmp_file(tmp_path, "app/domain/orders/aggregates/order_line.py", source)
        violations = EntityPlacementChecker().check(path, source)
        assert len(violations) == 1
        assert violations[0].code == "YDDD013"
        assert "OrderLine" in violations[0].message
        assert "aggregates package holds only aggregates" in violations[0].message

    def test_entity_outside_entities_package_flagged(self, tmp_path: Path) -> None:
        source = """
from yaddd import Entity


class OrderLine(Entity):
    quantity: int
"""
        path = _tmp_file(tmp_path, "app/domain/orders/models.py", source)
        violations = EntityPlacementChecker().check(path, source)
        assert len(violations) == 1
        assert violations[0].code == "YDDD013"

    def test_entity_in_entities_module_allowed(self, tmp_path: Path) -> None:
        source = """
from yaddd import Entity


class OrderLine(Entity):
    quantity: int
"""
        path = _tmp_file(tmp_path, "app/domain/orders/entities.py", source)
        violations = EntityPlacementChecker().check(path, source)
        assert len(violations) == 0

    def test_entity_in_deeply_nested_entities_module_flagged(self, tmp_path: Path) -> None:
        source = """
from yaddd import Entity


class OrderLine(Entity):
    quantity: int
"""
        path = _tmp_file(tmp_path, "app/domain/orders/sub/entities.py", source)
        violations = EntityPlacementChecker().check(path, source)
        assert len(violations) == 1
        assert violations[0].code == "YDDD013"
        assert "next to aggregates/" in violations[0].message

    def test_entity_in_deeply_nested_entities_package_flagged(self, tmp_path: Path) -> None:
        source = """
from yaddd import Entity


class OrderLine(Entity):
    quantity: int
"""
        path = _tmp_file(tmp_path, "app/domain/orders/sub/entities/order_line.py", source)
        violations = EntityPlacementChecker().check(path, source)
        assert len(violations) == 1
        assert violations[0].code == "YDDD013"

    def test_entity_in_slice_first_layout_allowed(self, tmp_path: Path) -> None:
        source = """
from yaddd import Entity


class OrderLine(Entity):
    quantity: int
"""
        path = _tmp_file(tmp_path, "app/orders/domain/entities.py", source)
        violations = EntityPlacementChecker().check(path, source)
        assert len(violations) == 0

    def test_entity_in_entities_package_allowed(self, tmp_path: Path) -> None:
        source = """
from yaddd import Entity


class OrderLine(Entity):
    quantity: int
"""
        path = _tmp_file(tmp_path, "app/domain/orders/entities/order_line.py", source)
        violations = EntityPlacementChecker().check(path, source)
        assert len(violations) == 0

    def test_aggregate_root_in_aggregates_allowed(self, tmp_path: Path) -> None:
        source = """
from yaddd import AggregateRoot


class Order(AggregateRoot):
    status: str
"""
        path = _tmp_file(tmp_path, "app/domain/orders/aggregates/order.py", source)
        violations = EntityPlacementChecker().check(path, source)
        assert len(violations) == 0

    def test_entity_subclass_of_aggregate_root_allowed(self, tmp_path: Path) -> None:
        source = """
from yaddd import AggregateRoot, Entity


class Order(Entity, AggregateRoot):
    status: str
"""
        path = _tmp_file(tmp_path, "app/domain/orders/aggregates/order.py", source)
        violations = EntityPlacementChecker().check(path, source)
        assert len(violations) == 0

    def test_abstract_entity_base_allowed(self, tmp_path: Path) -> None:
        source = """
from abc import ABC

from yaddd import Entity


class BaseEntity(Entity, ABC):
    pass
"""
        path = _tmp_file(tmp_path, "app/domain/shared/base.py", source)
        violations = EntityPlacementChecker().check(path, source)
        assert len(violations) == 0

    def test_non_domain_layer_skipped(self, tmp_path: Path) -> None:
        source = """
from yaddd import Entity


class OrderLine(Entity):
    quantity: int
"""
        path = _tmp_file(tmp_path, "app/application/orders.py", source)
        violations = EntityPlacementChecker().check(path, source)
        assert len(violations) == 0

    def test_plain_class_in_domain_skipped(self, tmp_path: Path) -> None:
        source = """
class Money:
    amount: int
"""
        path = _tmp_file(tmp_path, "app/domain/orders/value_objects.py", source)
        violations = EntityPlacementChecker().check(path, source)
        assert len(violations) == 0
