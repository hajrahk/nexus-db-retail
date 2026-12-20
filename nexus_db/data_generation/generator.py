"""Reproducible synthetic dataset generator using Faker and NumPy."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import numpy as np
from faker import Faker

from nexus_db.data_generation.config import GenerationConfig

REGIONS: dict[str, tuple[str, ...]] = {
    "North": ("Lahore", "Islamabad", "Rawalpindi", "Faisalabad", "Gujranwala"),
    "South": ("Karachi", "Hyderabad", "Sukkur"),
    "Central": ("Multan", "Bahawalpur", "Sargodha", "Sahiwal"),
    "West": ("Peshawar", "Quetta", "Abbottabad", "Mardan"),
    "East": ("Sialkot", "Kasur", "Sheikhupura"),
}

CATEGORIES: dict[str, tuple[tuple[str, ...], float, float]] = {
    "Electronics": (("Wireless Earbuds", "USB-C Hub", "Mechanical Keyboard", "Power Bank", "Smart Watch"), 25.0, 350.0),
    "Groceries": (("Basmati Rice 5kg", "Olive Oil 1L", "Organic Honey", "Whole Wheat Flour", "Almond Pack"), 3.0, 45.0),
    "Beverages": (("Green Tea Box", "Roasted Coffee Beans", "Sparkling Water 6pk", "Mango Nectar", "Matcha Tin"), 2.5, 35.0),
    "Apparel": (("Cotton Polo", "Denim Jacket", "Running Socks", "Linen Shirt", "Fleece Hoodie"), 12.0, 120.0),
    "Home & Kitchen": (("Steel Kettle", "Ceramic Mug Set", "Nonstick Pan", "Air Fryer", "Storage Jars"), 10.0, 180.0),
    "Beauty": (("Vitamin C Serum", "Hydrating Cleanser", "Sunscreen SPF50", "Hair Oil", "Lip Balm"), 5.0, 65.0),
    "Sports": (("Yoga Mat", "Resistance Bands", "Water Bottle 1L", "Skipping Rope", "Dumbbell Pair"), 8.0, 110.0),
    "Stationery": (("Gel Pen Pack", "Hardcover Notebook", "Desk Organizer", "Highlighter Set", "Sticky Notes"), 1.5, 28.0),
}

ORDER_STATUSES = ("pending", "paid", "shipped", "delivered", "cancelled")


@dataclass
class BranchRecord:
    branch_id: int
    branch_code: str
    name: str
    city: str
    region: str
    opened_on: date
    is_active: bool
    traffic_weight: float


@dataclass
class ProductMeta:
    product_id: int
    unit_price: Decimal
    demand_weight: float
    is_promo: bool


class RetailDatasetGenerator:
    """Generates branches, products, inventory, and batched orders/order_items."""

    def __init__(self, cfg: GenerationConfig) -> None:
        self.cfg = cfg
        self.rng = np.random.default_rng(cfg.seed)
        self.fake = Faker()
        self.fake.seed_instance(cfg.seed)

        self._now = datetime.now(timezone.utc).replace(microsecond=0)
        self._promo_windows = self._build_promo_windows()
        self._customer_pool: list[tuple[str, str]] = []

    def _build_promo_windows(self) -> list[tuple[int, int]]:
        """Return (start_day_offset, end_day_offset) windows inside days_back."""
        span = max(self.cfg.days_back, 30)
        return [
            (max(5, span // 6), max(19, span // 6 + 14)),
            (max(25, (span * 2) // 3), max(39, (span * 2) // 3 + 14)),
        ]

    def _is_promo_day(self, day_offset: int) -> bool:
        return any(start <= day_offset <= end for start, end in self._promo_windows)

    def generate_branches(self) -> list[BranchRecord]:
        region_names = list(REGIONS.keys())
        suffixes = ("Central", "Mall", "Plaza", "Express", "Hub", "Market")
        # Skewed traffic weights so a few flagship branches handle heavier load
        raw_weights = self.rng.lognormal(mean=0.0, sigma=0.65, size=self.cfg.branches)
        weights = raw_weights / raw_weights.sum()

        branches: list[BranchRecord] = []
        for idx in range(1, self.cfg.branches + 1):
            region = region_names[(idx - 1) % len(region_names)]
            cities = REGIONS[region]
            city = cities[int(self.rng.integers(0, len(cities)))]
            opened_days_ago = int(self.rng.integers(180, 3650))
            branches.append(
                BranchRecord(
                    branch_id=idx,
                    branch_code=f"BR-{idx:04d}",
                    name=f"NEXUS {city} {suffixes[idx % len(suffixes)]} #{idx}",
                    city=city,
                    region=region,
                    opened_on=(self._now - timedelta(days=opened_days_ago)).date(),
                    is_active=bool(self.rng.random() > 0.04),
                    traffic_weight=float(weights[idx - 1]),
                )
            )
        return branches

    def generate_products(self) -> tuple[list[tuple], np.ndarray, np.ndarray]:
        """Return (product_rows, demand_weights, is_promo_mask)."""
        categories = list(CATEGORIES.keys())
        # Zipf/Pareto-like demand skew across products
        raw_demand = self.rng.pareto(a=1.6, size=self.cfg.products) + 0.2
        demand_weights = raw_demand / raw_demand.sum()

        promo_count = max(1, int(round(self.cfg.products * self.cfg.promo_fraction)))
        promo_indices = set(self.rng.choice(self.cfg.products, size=min(promo_count, self.cfg.products), replace=False).tolist())
        is_promo = np.array([i in promo_indices for i in range(self.cfg.products)], dtype=bool)

        rows: list[tuple] = []
        adjectives = ("Prime", "Classic", "Ultra", "Eco", "Pro", "Smart", "Daily", "Select")
        for idx in range(self.cfg.products):
            cat = categories[idx % len(categories)]
            items, low, high = CATEGORIES[cat]
            base_name = items[int(self.rng.integers(0, len(items)))]
            adj = adjectives[int(self.rng.integers(0, len(adjectives)))]
            price = Decimal(f"{self.rng.uniform(low, high):.2f}")
            rows.append(
                (
                    f"SKU-{idx + 1:06d}",
                    f"{adj} {base_name} {idx + 1}",
                    cat,
                    price,
                    bool(self.rng.random() > 0.03),
                )
            )
        return rows, demand_weights, is_promo

    def generate_inventory_rows(
        self,
        branches: list[BranchRecord],
        products: list[ProductMeta],
    ) -> list[tuple]:
        """Generate one inventory row for every (branch_id, product_id) pair."""
        rows: list[tuple] = []
        total_branches = len(branches)
        total_products = len(products)
        # Vectorized stock draw for speed
        n = total_branches * total_products
        regimes = self.rng.random(n)
        reorder_levels = self.rng.integers(5, 26, size=n)
        quantities = np.empty(n, dtype=int)

        out_mask = regimes < 0.04
        low_mask = (regimes >= 0.04) & (regimes < 0.16)
        ok_mask = regimes >= 0.16

        quantities[out_mask] = 0
        quantities[low_mask] = self.rng.integers(1, 11, size=int(low_mask.sum()))
        quantities[ok_mask] = self.rng.integers(15, 250, size=int(ok_mask.sum()))

        idx = 0
        for branch in branches:
            scale = 1.3 if branch.traffic_weight > (1.2 / total_branches) else 1.0
            for prod in products:
                qty = int(round(quantities[idx] * scale))
                reorder = int(reorder_levels[idx])
                updated = self._now - timedelta(hours=int(self.rng.integers(0, 720)))
                rows.append((branch.branch_id, prod.product_id, qty, reorder, updated))
                idx += 1
        return rows

    def _ensure_customer_pool(self) -> None:
        if self._customer_pool:
            return
        pool_size = min(5_000, max(200, self.cfg.orders // 10))
        self._customer_pool = [(self.fake.name(), self.fake.email()) for _ in range(pool_size)]

    def generate_order_batch(
        self,
        count: int,
        branches: list[BranchRecord],
        products: list[ProductMeta],
    ) -> tuple[list[tuple], list[list[tuple]]]:
        """Generate `count` orders and matching item templates (without order_id yet)."""
        self._ensure_customer_pool()
        branch_ids = np.array([b.branch_id for b in branches])
        branch_probs = np.array([b.traffic_weight for b in branches])
        branch_probs /= branch_probs.sum()

        prod_ids = np.array([p.product_id for p in products])
        base_probs = np.array([p.demand_weight for p in products])
        base_probs /= base_probs.sum()

        promo_boost = np.where([p.is_promo for p in products], 6.0, 1.0)
        promo_probs = base_probs * promo_boost
        promo_probs /= promo_probs.sum()

        # Build day distribution with 2.2x spike during promo windows
        day_offsets = np.arange(0, self.cfg.days_back)
        day_weights = np.array([2.2 if self._is_promo_day(int(d)) else 1.0 for d in day_offsets], dtype=float)
        day_weights /= day_weights.sum()

        chosen_branches = self.rng.choice(branch_ids, size=count, p=branch_probs)
        chosen_days = self.rng.choice(day_offsets, size=count, p=day_weights)
        chosen_customers = self.rng.integers(0, len(self._customer_pool), size=count)
        item_counts = self.rng.integers(self.cfg.min_items_per_order, self.cfg.max_items_per_order + 1, size=count)

        price_map = {p.product_id: p.unit_price for p in products}
        promo_set = {p.product_id for p in products if p.is_promo}

        order_rows: list[tuple] = []
        items_per_order: list[list[tuple]] = []

        for i in range(count):
            branch_id = int(chosen_branches[i])
            day_off = int(chosen_days[i])
            promo_active = self._is_promo_day(day_off)
            order_dt = self._now - timedelta(
                days=day_off,
                seconds=int(self.rng.integers(0, 86_400)),
            )

            if day_off <= 2:
                status = str(self.rng.choice(["pending", "paid", "shipped"], p=[0.45, 0.35, 0.20]))
            elif day_off <= 10:
                status = str(self.rng.choice(["paid", "shipped", "delivered", "cancelled"], p=[0.15, 0.45, 0.35, 0.05]))
            else:
                status = str(self.rng.choice(["delivered", "cancelled", "shipped"], p=[0.88, 0.07, 0.05]))

            n_items = int(item_counts[i])
            probs = promo_probs if promo_active else base_probs
            picked_prods = self.rng.choice(prod_ids, size=min(n_items, len(prod_ids)), replace=False, p=probs)

            order_items: list[tuple] = []
            total = Decimal("0.00")
            for line_no, pid in enumerate(picked_prods, start=1):
                pid_int = int(pid)
                is_promo_item = promo_active and (pid_int in promo_set)
                qty = int(self.rng.integers(1, 7 if is_promo_item else 4))
                unit_price = price_map[pid_int]
                if is_promo_item:
                    unit_price = (unit_price * Decimal("0.85")).quantize(Decimal("0.01"))
                total += unit_price * qty
                order_items.append((branch_id, line_no, pid_int, qty, unit_price))

            cust_name, cust_email = self._customer_pool[int(chosen_customers[i])]
            order_rows.append((branch_id, cust_name, cust_email, status, order_dt, total))
            items_per_order.append(order_items)

        return order_rows, items_per_order
