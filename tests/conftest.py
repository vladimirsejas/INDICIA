"""Toda a suíte é executada sem conexões de rede externas."""
import socket
import pytest

@pytest.fixture(autouse=True)
def deny_outbound_network(monkeypatch):
    def blocked(*args, **kwargs):
        raise AssertionError("A suíte de testes não pode acessar a internet.")
    monkeypatch.setattr(socket, "create_connection", blocked)
