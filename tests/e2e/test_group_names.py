"""The group name rule in the create and edit forms, held to the same examples as the server."""

import re
import sys
from uuid import uuid4

from playwright.sync_api import expect

from conftest import ROOT, SITE, Person

sys.path.insert(0, str(ROOT / "tests"))
from group_name_cases import ACCEPTED, REFUSED  # noqa: E402

# A text box drops new lines and stops at 150 characters, so those cannot be typed.
TYPEABLE = [(n, m) for _, n, m in REFUSED if "\n" not in n and len(n) <= 150]


def refuses_each(page, box, button, sent):
    for name, message in TYPEABLE:
        box.fill(name)
        button.click()
        expect(page.get_by_role("alert")).to_have_text(f"{message}." if message else "Group name is required.")
        expect(box).to_have_value(name)
    assert sent == [], "a refused name was sent to the server"


def test_create_and_edit_forms_apply_the_rule(chrome):
    org = Person("Nadia")
    with org.browser(chrome) as page:
        sent = []
        page.on("request", lambda r: sent.append(r.method) if r.method in ("POST", "PATCH") and re.search(r"/api/groups(/[0-9a-f-]{36})?$", r.url) else None)

        page.goto(f"{SITE}/groups/create")
        box, button = page.get_by_label("Group name"), page.get_by_role("button", name="Create Group")
        refuses_each(page, box, button, sent)
        name = f"Zoë गोल्फ {uuid4().hex[:6]}"
        box.fill(f"  {name}  ")
        button.click()
        page.wait_for_url(f"{SITE}/groups")

        group = next(g for g in org.get("/groups")["items"] if g["name"] == name)
        page.goto(f"{SITE}/groups/{group['id']}")
        page.get_by_role("button", name=re.compile("edit group", re.I)).click()
        box, button = page.get_by_label("Group name"), page.get_by_role("button", name="Save Changes")
        sent.clear()
        refuses_each(page, box, button, sent)
        box.fill(f"{name} 2")
        button.click()
        expect(page.get_by_role("heading", name=f"{name} 2").first).to_be_visible()
        assert sent == ["PATCH"]


def test_every_accepted_example_passes_the_form(chrome):
    org = Person("Omari")
    with org.browser(chrome) as page:
        for made, (_, name) in enumerate(ACCEPTED, 1):
            page.goto(f"{SITE}/groups/create")
            page.get_by_label("Group name").fill(name)
            page.get_by_role("button", name="Create Group").click()
            page.wait_for_url(f"{SITE}/groups")
            # Leaving while the list is still downloading is a script error to WebKit and Firefox.
            expect(page.get_by_role("link", name="View Group")).to_have_count(made)
    assert sorted(g["name"] for g in org.get("/groups")["items"]) == sorted(n for _, n in ACCEPTED)
