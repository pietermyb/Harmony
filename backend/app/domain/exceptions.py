"""Domain exceptions — business-rule violations."""


class DomainError(Exception):
    """Base exception for all domain errors."""


class VaultNotFound(DomainError):
    def __init__(self, identifier: str) -> None:
        super().__init__(f"Vault not found: {identifier}")


class VaultAlreadyExists(DomainError):
    def __init__(self, name: str) -> None:
        super().__init__(f"Vault already exists: {name}")


class DocumentNotFound(DomainError):
    def __init__(self, identifier: str) -> None:
        super().__init__(f"Document not found: {identifier}")


class IndexingAlreadyRunning(DomainError):
    def __init__(self, vault_name: str) -> None:
        super().__init__(f"Indexing already running for vault: {vault_name}")


class IndexingCancelled(DomainError):
    def __init__(self) -> None:
        super().__init__("Indexing cancelled by user")


class IndexingPaused(DomainError):
    def __init__(self) -> None:
        super().__init__("Indexing paused by user")
