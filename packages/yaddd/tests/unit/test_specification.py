from dataclasses import dataclass

from yaddd.shared.specification import Specification, spec


class IsEven(Specification[int]):
    def matches(self, candidate: int) -> bool:
        return candidate % 2 == 0


class IsOdd(Specification[int]):
    def matches(self, candidate: int) -> bool:
        return candidate % 2 == 1


@dataclass(frozen=True)
class MoreThan(Specification[int]):
    limit: int

    def matches(self, candidate: int) -> bool:
        return candidate > self.limit


def test_spec_is_satisfied():
    is_even = IsEven()
    assert is_even.matches(2)
    assert is_even(2)
    assert not is_even(3)
    assert not is_even.matches(3)


def test_invert_base():
    base_spec = IsEven()
    negated = ~base_spec
    assert negated.matches(1)
    assert negated(1)
    assert not negated(2)
    assert not negated.matches(2)


def test_and_spec():
    is_even = IsEven()
    is_odd = IsOdd()
    combined = is_even & is_odd
    assert not combined(2)
    assert not combined(1)

    more_than_one = MoreThan(1)
    assert (more_than_one & is_even)(2)
    assert (more_than_one & is_even).matches(2)


def test_and_spec_flattens_chains_and_accepts_callables():
    combined = IsEven() & MoreThan(1) & (lambda candidate: candidate < 10)

    assert combined(2)
    assert not combined(11)


def test_or_spec():
    is_even = IsEven()
    is_odd = IsOdd()
    either = is_even | is_odd

    assert either(1)
    assert either(2)
    assert not either(3.5)


def test_not_spec():
    is_even = IsEven()
    is_odd = IsOdd()
    assert (~is_odd)(2)
    assert (~is_even)(1)

    assert ((~is_even) | (~is_odd))(3)
    assert not ((~is_even) & (~is_odd))(2)


def test_xor_spec():
    more_than_five = MoreThan(5)
    is_even = IsEven()
    xor_spec = is_even ^ more_than_five

    assert xor_spec(4)
    assert xor_spec(7)
    assert not xor_spec(8)


def test_callable_composition_and_decorator():
    is_even = IsEven()
    with_limit = lambda n: lambda candidate: candidate > n

    @spec
    def positive(candidate: int) -> bool:
        return candidate > 0

    lifted = spec(lambda candidate: candidate < 10)
    assert (lifted & is_even)(4)
    assert (positive & is_even & with_limit(3))(4)
    assert not (positive & is_even & with_limit(3))(2)
    assert (~positive)(-1)
    assert isinstance(lifted, Specification)


def test_reflected_operators_accept_callables():
    def greater_than_one(candidate: int) -> bool:
        return candidate > 1

    def negative(candidate: int) -> bool:
        return candidate < 0

    is_even = IsEven()

    assert (greater_than_one & is_even)(2)
    assert not (greater_than_one & is_even)(1)
    assert (negative | is_even)(4)
    assert not (negative | is_even)(3)
    assert (greater_than_one ^ is_even)(3)
    assert not (greater_than_one ^ is_even)(4)


def test_spec_lifts_callable_and_decorator():
    positive = spec(lambda candidate: candidate > 0)

    @spec
    def non_empty(candidate: str) -> bool:
        return len(candidate) > 0

    assert positive(1)
    assert not positive(0)
    assert repr(positive) == "spec(<lambda>)"
    assert non_empty("x")
    assert not non_empty("")
    assert repr(non_empty) == "spec(non_empty)"
    assert (positive & (lambda candidate: candidate < 10))(5)


def test_spec_decorator_with_parens_and_idempotency():
    @spec()
    def is_zero(candidate: int) -> bool:
        return candidate == 0

    is_even = IsEven()

    assert is_zero(0)
    assert not is_zero(1)
    assert spec(is_even) is is_even
