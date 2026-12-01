"""Every route the watch calls with its own token (`/devices/me...`) authenticates that token
through `require_device`, which accepts only a device whose status is still 'paired'
(`repository.authenticate_device`). So the moment an unpair marks the device, every one of
these routes refuses it (C-21.c). Static: a watch route added without the dependency fails here.
The database test `test_care_watch_unpair_db.py` shows the refusal on the live routes."""
from __future__ import annotations

import inspect

from care import repository, routes


def _device_routes():
    return [r for r in routes.router.routes if "/devices/me" in getattr(r, "path", "")]


def test_every_watch_route_authenticates_the_device_token():
    found = _device_routes()
    assert len(found) >= 15, [r.path for r in found]
    unguarded = [f"{sorted(r.methods)} {r.path}" for r in found
                 if routes.require_device not in {d.call for d in r.dependant.dependencies}]
    assert not unguarded, f"watch routes that do not check the device token: {unguarded}"


def test_the_token_check_accepts_only_a_device_that_is_still_paired():
    src = inspect.getsource(repository.authenticate_device)
    assert "status = 'paired'" in src
