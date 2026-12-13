"""Factory: maps a biller code to its adapter.

Adding a biller means adding one adapter and one `register` line here (Hard Case 8).
"""

from app.modules.biller_integration.adapters.aquaco import AquaCoAdapter
from app.modules.biller_integration.adapters.electroco import ElectroCoAdapter
from app.modules.biller_integration.adapters.topupnet import TopUpNetAdapter
from app.modules.biller_integration.interfaces import BillerAdapter


class UnsupportedBillerError(Exception):
    pass


class BillerAdapterFactory:
    _registry: dict[str, type[BillerAdapter]] = {}

    @classmethod
    def register(cls, code: str, adapter_class: type[BillerAdapter]) -> None:
        cls._registry[code.upper()] = adapter_class

    @classmethod
    def create(cls, code: str) -> BillerAdapter:
        adapter_class = cls._registry.get(code.upper())
        if adapter_class is None:
            raise UnsupportedBillerError(f"No adapter registered for biller {code}")
        return adapter_class()


BillerAdapterFactory.register("ELECTROCO", ElectroCoAdapter)
BillerAdapterFactory.register("AQUACO", AquaCoAdapter)
BillerAdapterFactory.register("TOPUPNET", TopUpNetAdapter)
