"""Configuration and presets for synthetic dataset generation."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class GenerationConfig:
    """Controls dataset scale, distribution skew, and batching."""

    branches: int = 50
    products: int = 1_000
    orders: int = 100_000
    min_items_per_order: int = 2
    max_items_per_order: int = 5
    days_back: int = 180
    seed: int = 42
    batch_size: int = 10_000
    promo_fraction: float = 0.08
    truncate: bool = False

    def __post_init__(self) -> None:
        if self.branches < 1 or self.products < 1 or self.orders < 0:
            raise ValueError("branches and products must be >= 1; orders must be >= 0")
        if self.min_items_per_order < 1 or self.max_items_per_order < self.min_items_per_order:
            raise ValueError("invalid items-per-order range")
        if self.batch_size < 1:
            raise ValueError("batch_size must be >= 1")


PRESETS: dict[str, GenerationConfig] = {
    "small": GenerationConfig(branches=5, products=50, orders=500, batch_size=250),
    "medium": GenerationConfig(branches=20, products=300, orders=10_000, batch_size=2_500),
    "full": GenerationConfig(branches=50, products=1_000, orders=100_000, batch_size=10_000),
}
