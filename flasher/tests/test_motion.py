# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""Movements end where they should, and there are none for people who asked their system for that."""
import pytest

from window_driver import open_window  # noqa: F401 - first: chooses the Qt platform; also a fixture

from atsb.ui import motion  # noqa: E402


@pytest.fixture
def switch(services, open_window, usb):  # noqa: F811
    usb.devices.clear()
    d = open_window(services)
    d.w.open_details()
    d.switch = d.w.details.switch
    return d


def test_the_field_glides_to_the_side_that_is_on(switch, monkeypatch):
    monkeypatch.setattr(motion, "enabled", True)
    monkeypatch.setattr(motion, "_wanted", lambda: True)
    seen, field = [], switch.switch._field
    monkeypatch.setattr(field, "_moved", seen.append)
    switch.switch.open(3)
    assert switch.wait(lambda: field.value == 3, 2000) and any(0 < x < 3 for x in seen) and seen == sorted(seen)


def test_no_movement_if_the_system_asks_for_none(switch, monkeypatch):
    monkeypatch.setattr(motion, "enabled", True)
    monkeypatch.setattr(motion, "_wanted", lambda: False)
    switch.switch.open(2)
    assert switch.switch._field.value == 2


def test_the_system_is_asked(switch):
    assert motion._wanted() in (True, False)
