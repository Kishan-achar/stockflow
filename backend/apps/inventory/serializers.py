from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied

from apps.accounts.models import Role
from apps.core.tenancy import TenantPrimaryKeyRelatedField

from . import services
from .models import MovementType, Product, StockLevel, StockMovement, Supplier, Warehouse


class ProductSerializer(serializers.ModelSerializer):
    total_stock = serializers.DecimalField(max_digits=16, decimal_places=3, read_only=True)
    is_low_stock = serializers.BooleanField(read_only=True)

    class Meta:
        model = Product
        fields = [
            "id",
            "sku",
            "name",
            "category",
            "unit",
            "cost_price",
            "selling_price",
            "reorder_level",
            "barcode",
            "is_active",
            "avg_cost",
            "total_stock",
            "is_low_stock",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "avg_cost", "created_at", "updated_at"]

    def _company_id(self):
        return self.context["request"].user.company_id

    def validate_sku(self, value):
        qs = Product.objects.filter(company_id=self._company_id(), sku__iexact=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("SKU already exists in your company.")
        return value

    def validate_barcode(self, value):
        if not value:
            return value
        qs = Product.objects.filter(company_id=self._company_id(), barcode=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("Barcode already used by another product.")
        return value

    def validate(self, attrs):
        for f in ("cost_price", "selling_price", "reorder_level"):
            if f in attrs and attrs[f] < 0:
                raise serializers.ValidationError({f: "Must be >= 0."})
        return attrs


class WarehouseSerializer(serializers.ModelSerializer):
    class Meta:
        model = Warehouse
        fields = ["id", "name", "address", "is_active", "created_at"]
        read_only_fields = ["id", "created_at"]

    def validate_name(self, value):
        qs = Warehouse.objects.filter(company_id=self.context["request"].user.company_id, name__iexact=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("Warehouse name already exists.")
        return value


class SupplierSerializer(serializers.ModelSerializer):
    class Meta:
        model = Supplier
        fields = ["id", "name", "email", "phone", "address", "created_at"]
        read_only_fields = ["id", "created_at"]


class StockLevelSerializer(serializers.ModelSerializer):
    product_sku = serializers.CharField(source="product.sku", read_only=True)
    product_name = serializers.CharField(source="product.name", read_only=True)
    warehouse_name = serializers.CharField(source="warehouse.name", read_only=True)

    class Meta:
        model = StockLevel
        fields = [
            "id",
            "product",
            "product_sku",
            "product_name",
            "warehouse",
            "warehouse_name",
            "quantity",
            "updated_at",
        ]


MOVEMENT_RULES = {
    # type: (needs_from, needs_to)
    MovementType.PURCHASE_IN: (False, True),
    MovementType.SALE_OUT: (True, False),
    MovementType.RETURN: (False, True),
    MovementType.TRANSFER: (True, True),
    MovementType.ADJUSTMENT: (None, None),  # exactly one of from/to
}
STAFF_ALLOWED = {MovementType.PURCHASE_IN, MovementType.SALE_OUT, MovementType.RETURN}


class MovementSerializer(serializers.ModelSerializer):
    product = TenantPrimaryKeyRelatedField(queryset=Product.objects.all())
    from_warehouse = TenantPrimaryKeyRelatedField(queryset=Warehouse.objects.all(), required=False, allow_null=True)
    to_warehouse = TenantPrimaryKeyRelatedField(queryset=Warehouse.objects.all(), required=False, allow_null=True)
    supplier = TenantPrimaryKeyRelatedField(queryset=Supplier.objects.all(), required=False, allow_null=True)
    unit_cost = serializers.DecimalField(max_digits=14, decimal_places=4, required=False)
    product_sku = serializers.CharField(source="product.sku", read_only=True)
    product_name = serializers.CharField(source="product.name", read_only=True)
    from_warehouse_name = serializers.CharField(source="from_warehouse.name", read_only=True, default=None)
    to_warehouse_name = serializers.CharField(source="to_warehouse.name", read_only=True, default=None)
    supplier_name = serializers.CharField(source="supplier.name", read_only=True, default=None)
    created_by_email = serializers.CharField(source="created_by.email", read_only=True, default=None)

    class Meta:
        model = StockMovement
        fields = [
            "id",
            "type",
            "product",
            "product_sku",
            "product_name",
            "from_warehouse",
            "from_warehouse_name",
            "to_warehouse",
            "to_warehouse_name",
            "quantity",
            "unit_cost",
            "reference",
            "note",
            "supplier",
            "supplier_name",
            "created_by",
            "created_by_email",
            "created_at",
        ]
        read_only_fields = ["id", "created_by", "created_at"]

    def validate(self, a):
        user = self.context["request"].user
        t = a["type"]
        if user.role == Role.STAFF and t not in STAFF_ALLOWED:
            raise PermissionDenied("Staff can only record stock in/out movements.")
        if a["quantity"] <= 0:
            raise serializers.ValidationError({"quantity": "Must be greater than zero."})
        frm, to = a.get("from_warehouse"), a.get("to_warehouse")
        need_from, need_to = MOVEMENT_RULES[t]
        if t == MovementType.ADJUSTMENT:
            if bool(frm) == bool(to):
                raise serializers.ValidationError(
                    "ADJUSTMENT needs exactly one of from_warehouse (decrease) or to_warehouse (increase)."
                )
        else:
            if need_from != bool(frm):
                raise serializers.ValidationError(
                    {"from_warehouse": "Required." if need_from else "Not allowed for this type."}
                )
            if need_to != bool(to):
                raise serializers.ValidationError(
                    {"to_warehouse": "Required." if need_to else "Not allowed for this type."}
                )
        if t == MovementType.TRANSFER and frm == to:
            raise serializers.ValidationError("Source and destination warehouses must differ.")
        if t == MovementType.PURCHASE_IN and a.get("unit_cost") is None:
            raise serializers.ValidationError({"unit_cost": "Required for PURCHASE_IN."})
        if a.get("supplier") and t != MovementType.PURCHASE_IN:
            raise serializers.ValidationError({"supplier": "Only valid for PURCHASE_IN."})
        for w in (frm, to):
            if w and not w.is_active:
                raise serializers.ValidationError(f"Warehouse '{w.name}' is inactive.")
        if not a["product"].is_active:
            raise serializers.ValidationError({"product": "Product is inactive."})
        return a

    def create(self, validated):
        request = self.context["request"]
        return services.record_movement(
            company=request.user.company,
            user=request.user,
            type=validated["type"],
            product=validated["product"],
            quantity=validated["quantity"],
            from_warehouse=validated.get("from_warehouse"),
            to_warehouse=validated.get("to_warehouse"),
            unit_cost=validated.get("unit_cost"),
            reference=validated.get("reference", ""),
            note=validated.get("note", ""),
            supplier=validated.get("supplier"),
        )
