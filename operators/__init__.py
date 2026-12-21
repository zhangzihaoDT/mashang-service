"""Keep standalone queries independent of the order registry and its dependencies."""

__all__ = (
    "run_registered_operator",
    "get_operator_catalog_md",
    "resolve_intent_from_plan",
    "get_registered_intents",
    "get_registered_operator_callables",
)


def __getattr__(name):
    if name not in __all__:
        raise AttributeError(name)
    from operators import registry

    return getattr(registry, name)
