"""
The ONLY place stock changes. One DB transaction per movement:

  1. lock the product row            (serialises all movements of one product -> no deadlocks,
                                       and makes the weighted-average update race-free)
  2. lock/create the StockLevel rows (in pk order)
  3. validate negative-stock rule, apply deltas, update avg cost
  4. append the immutable ledger row + audit row

Any exception rolls everything back, which is what makes transfers atomic.
"""

from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.db.models import Sum
from rest_framework.exceptions import ValidationError

from apps.accounts.models import Company
from apps.audit.models import log

from .models import MovementType, Product, StockLevel, StockMovement

Q4 = Decimal("0.0001")


class InsufficientStock(ValidationError):
    default_code = "insufficient_stock"


@transaction.atomic
def record_movement(
    *,
    company,
    user,
    type,
    product,
    quantity,
    from_warehouse=None,
    to_warehouse=None,
    unit_cost=None,
    reference="",
    note="",
    supplier=None,
):
    quantity = Decimal(quantity)
    if quantity <= 0:
        raise ValidationError({"quantity": "Quantity must be greater than zero."})

    company = Company.objects.get(pk=company.pk)  # fresh copy: allow_negative_stock may have changed
    product = Product.objects.select_for_update().get(pk=product.pk, company_id=company.pk)

    total_before = StockLevel.objects.filter(product=product).aggregate(s=Sum("quantity"))["s"] or Decimal("0")

    levels = {}
    for wh in sorted({w for w in (from_warehouse, to_warehouse) if w}, key=lambda w: w.pk):
        levels[wh.pk], _ = StockLevel.objects.select_for_update().get_or_create(
            company=company, product=product, warehouse=wh
        )

    if from_warehouse:
        lvl = levels[from_warehouse.pk]
        new_qty = lvl.quantity - quantity
        if new_qty < 0 and not company.allow_negative_stock:
            raise InsufficientStock(
                {
                    "quantity": f"Insufficient stock in '{from_warehouse.name}': "
                    f"available {lvl.quantity}, requested {quantity}."
                },
                code="insufficient_stock",
            )
        lvl.quantity = new_qty
        lvl.save(update_fields=["quantity", "updated_at"])

    if to_warehouse:
        lvl = levels[to_warehouse.pk]
        lvl.quantity += quantity
        lvl.save(update_fields=["quantity", "updated_at"])

    if type == MovementType.PURCHASE_IN:
        cost = Decimal(unit_cost)
        if total_before <= 0:
            product.avg_cost = cost.quantize(Q4, ROUND_HALF_UP)
        else:
            product.avg_cost = (
                (total_before * product.avg_cost + quantity * cost) / (total_before + quantity)
            ).quantize(Q4, ROUND_HALF_UP)
        product.save(update_fields=["avg_cost", "updated_at"])
    else:
        # Everything else moves stock at the current average cost; avg itself is unchanged.
        cost = product.avg_cost

    movement = StockMovement.objects.create(
        company=company,
        type=type,
        product=product,
        from_warehouse=from_warehouse,
        to_warehouse=to_warehouse,
        quantity=quantity,
        unit_cost=cost,
        reference=reference,
        note=note,
        supplier=supplier,
        created_by=user,
    )
    log(
        company=company,
        actor=user,
        action=f"movement.{type.lower()}",
        entity_type="movement",
        entity_id=movement.pk,
        changes={
            "product": product.sku,
            "quantity": str(quantity),
            "from": from_warehouse.name if from_warehouse else None,
            "to": to_warehouse.name if to_warehouse else None,
            "unit_cost": str(cost),
            "reference": reference,
        },
    )
    return movement
