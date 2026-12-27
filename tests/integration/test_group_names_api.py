"""The group name rule when the API is called directly, without the web form."""

from uuid import uuid4

import pytest

from app.database.models import Group
from group_name_cases import ACCEPTED, REFUSED
from trip_api_fixtures import trip_api_client  # noqa: F401
from world import world  # noqa: F401


@pytest.mark.parametrize("name", [n for _, n in ACCEPTED], ids=[why for why, _ in ACCEPTED])
def test_create_and_rename_accept_the_name(world, name):
    made = world.call("POST", "org", "/api/groups", 201, json={"name": name}).json()
    assert made["name"] == name
    assert world.call("PATCH", "org", f"/api/groups/{world.group.id}", 200, json={"name": name}).json()["name"] == name


@pytest.mark.parametrize("name", [n for _, n, _ in REFUSED], ids=[why for why, _, _ in REFUSED])
def test_create_and_rename_refuse_the_name_and_change_nothing(world, name):
    groups, before = world.db.query(Group).count(), world.group.name
    world.call("POST", "org", "/api/groups", 422, json={"name": name})
    world.call("PATCH", "org", f"/api/groups/{world.group.id}", 422, json={"name": name})
    world.db.expire_all()
    assert world.db.query(Group).count() == groups and world.db.get(Group, world.group.id).name == before


@pytest.mark.parametrize("body", [{}, {"name": None}, {"name": 2027}, {"name": ["Club"]}])
def test_create_refuses_a_missing_or_non_text_name(world, body):
    world.call("POST", "org", "/api/groups", 422, json=body)


def test_rename_refuses_null(world):
    world.call("PATCH", "org", f"/api/groups/{world.group.id}", 422, json={"name": None})


def test_a_group_named_before_the_rule_still_opens_and_keeps_its_name(world):
    old = f"Old: {uuid4().hex} *"
    world.group.name = old
    world.db.commit()
    url = f"/api/groups/{world.group.id}"
    assert world.call("GET", "org", url, 200).json()["name"] == old
    assert world.call("PATCH", "org", url, 200, json={"description": "Still editable"}).json()["name"] == old
    world.call("PATCH", "org", url, 422, json={"name": old})  # saving the name again has to follow the rule
