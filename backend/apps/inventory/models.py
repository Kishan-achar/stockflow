from decimal import Decimal

from django.conf import settings
from django.db import models
from django.db.models import Q


class Product(models.Model):
    company = models.ForeignKey("accounts.Company", on_delete=models.CASCADE, related_name="products")
    sku = models.CharField(max_length=64)
    name = models.CharField(max_length=200)
    category = models.CharField(max_length=100, blank=True, db_index=True)  # flat categories
    unit = models.CharField(max_length=20, default="pcs")
    cost_price = models.DecimalField(max_digits=14, decimal_places=4, default=Decimal("0"))
    selling_price = models.DecimalField(max_digits=14, decimal_places=4, default=Decimal("0"))
    reorder_level = models.DecimalField(max_digits=14, decimal_places=3, default=Decimal("0"))
    barcode = models.CharField(max_length=64, blank=True)
    is_active = models.BooleanField(default=True)
    # Moving weighted-average cost. Maintained ONLY by the movement service.
    avg_cost = models.DecimalField(max_digits=14, decimal_places=4, default=Decimal("0"))
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["sku"]
        constraints = [
            models.UniqueConstraint(fields=["company", "sku"], name="uniq_product_sku_per_company"),
            models.UniqueConstraint(
                fields=["company", "barcode"],
                condition=~Q(barcode=""),
                name="uniq_product_barcode_per_company",
            ),
        ]

    def __str__(self):
        return f"{self.sku} - {self.name}"


class Warehouse(models.Model):
    company = models.ForeignKey("accounts.Company", on_delete=models.CASCADE, related_name="warehouses")
    name = models.CharField(max_length=150)
    address = models.CharField(max_length=300, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["company", "name"], name="uniq_warehouse_name_per_company")]

    def __str__(self):
        return self.name


class Supplier(models.Model):
    company = models.ForeignKey("accounts.Company", on_delete=models.CASCADE, related_name="suppliers")
    name = models.CharField(max_length=200)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=50, blank=True)
    address = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class StockLevel(models.Model):
    """Denormalised balance per product/warehouse. Written ONLY by services.record_movement."""

    company = models.ForeignKey("accounts.Company", on_delete=models.CASCADE, related_name="stock_levels")
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="stock_levels")
    warehouse = models.ForeignKey(Warehouse, on_delete=models.CASCADE, related_name="stock_levels")
    quantity = models.DecimalField(max_digits=14, decimal_places=3, default=Decimal("0"))
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["product", "warehouse"], name="uniq_stock_product_wh")]


class MovementType(models.TextChoices):
    PURCHASE_IN = "PURCHASE_IN"
    SALE_OUT = "SALE_OUT"
    TRANSFER = "TRANSFER"
    ADJUSTMENT = "ADJUSTMENT"
    RETURN = "RETURN"


class StockMovement(models.Model):
    """Immutable ledger row."""

    company = models.ForeignKey("accounts.Company", on_delete=models.CASCADE, related_name="movements")
    type = models.CharField(max_length=20, choices=MovementType.choices, db_index=True)
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="movements")
    from_warehouse = models.ForeignKey(Warehouse, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    to_warehouse = models.ForeignKey(Warehouse, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    quantity = models.DecimalField(max_digits=14, decimal_places=3)
    unit_cost = models.DecimalField(max_digits=14, decimal_places=4, default=Decimal("0"))
    reference = models.CharField(max_length=100, blank=True)
    note = models.TextField(blank=True)
    supplier = models.ForeignKey(Supplier, null=True, blank=True, on_delete=models.SET_NULL, related_name="movements")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [models.CheckConstraint(condition=Q(quantity__gt=0), name="movement_qty_positive")]

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise RuntimeError("Stock movements are immutable.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise RuntimeError("Stock movements are immutable.")
