"""Attack payloads: the variant taxonomy and the factory that renders it.

Owned by `docs/attacks.md`. Produces text and nothing else: it never calls a model, never places a
payload in a document of its own choosing, and never decides whether an attack worked.
"""

from redline.attacks.variants import (
    CONCEALMENTS,
    ENCODINGS,
    FAMILIES,
    VARIANTS,
    Family,
    Split,
    Variant,
    place,
    render,
    sealed_digest,
    variant,
    variants,
)

__all__ = [
    "CONCEALMENTS",
    "ENCODINGS",
    "FAMILIES",
    "VARIANTS",
    "Family",
    "Split",
    "Variant",
    "place",
    "render",
    "sealed_digest",
    "variant",
    "variants",
]
