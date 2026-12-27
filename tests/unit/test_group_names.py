import pytest
from pydantic import ValidationError

from app.modules.groups.schemas import GroupCreate, GroupUpdate
from group_name_cases import ACCEPTED, REFUSED


@pytest.mark.parametrize("schema", [GroupCreate, GroupUpdate])
@pytest.mark.parametrize("name", [n for _, n in ACCEPTED], ids=[why for why, _ in ACCEPTED])
def test_an_accepted_group_name(schema, name):
    assert schema(name=name).name == name
    assert schema(name=f"  {name}  ").name == name  # outer spaces are trimmed, not refused


@pytest.mark.parametrize("schema", [GroupCreate, GroupUpdate])
@pytest.mark.parametrize("name, message", [(n, m) for _, n, m in REFUSED], ids=[why for why, _, _ in REFUSED])
def test_a_refused_group_name(schema, name, message):
    with pytest.raises(ValidationError) as refused:
        schema(name=name)
    errors = refused.value.errors()
    assert [e["loc"] for e in errors] == [("name",)]
    assert message is None or message in errors[0]["msg"]


def test_changing_only_the_description_needs_no_name():
    assert GroupUpdate(description="New").model_dump(exclude_unset=True) == {"description": "New"}
