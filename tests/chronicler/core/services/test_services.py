"""Ticket 097: the fields of `Services` are the only list of service classes."""

import httpx
import pytest

from chronicler.core.config import Settings
from chronicler.core.database_manager import DatabaseManager
from chronicler.core.remote import RemoteServiceProxy, remote
from chronicler.core.rpc import exposed_methods, route_prefix
from chronicler.core.services import ChronicleService, TaskService
from chronicler.core.services.services import local_services, remote_services, service_classes


def test_the_classes_are_the_annotations_of_the_fields():
    classes = service_classes()

    assert classes["chronicles"] is ChronicleService
    assert classes["tasks"] is TaskService
    assert "close" not in classes


@pytest.mark.asyncio
async def test_a_local_set_finds_every_one_of_them(tmp_path):
    db_manager = DatabaseManager(tmp_path)
    services = local_services(db_manager, Settings(workspace_path=tmp_path))
    try:
        for name, cls in service_classes().items():
            assert services.of(cls) is getattr(services, name)
            assert type(services.of(cls)) is cls
        with pytest.raises(LookupError, match="Settings"):
            services.of(Settings)
    finally:
        await services.close()
        await db_manager.close_all()


@pytest.mark.asyncio
async def test_a_remote_set_has_a_proxy_of_the_right_class_in_every_field():
    asked = []

    def answer(request: httpx.Request) -> httpx.Response:
        asked.append(request.url.path)
        return httpx.Response(500)

    async with httpx.AsyncClient(transport=httpx.MockTransport(answer)) as client:
        services = remote_services("http://test", "key", client)
        for name, cls in service_classes().items():
            proxy = getattr(services, name)
            assert isinstance(proxy, RemoteServiceProxy)
            assert all(hasattr(proxy, method) for method in exposed_methods(cls))
        with pytest.raises(httpx.HTTPStatusError):
            await services.system.ping()

    assert asked == ["/system/ping"]


def test_a_proxy_is_typed_as_the_service_it_stands_for():
    proxy: TaskService = remote(TaskService, "http://test")

    assert isinstance(proxy, RemoteServiceProxy)


def test_a_route_starts_with_the_class_name_without_service():
    class Plain: ...

    assert route_prefix(ChronicleService) == "chronicle"
    assert route_prefix(Plain) == "plain"
