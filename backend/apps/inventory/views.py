from decimal import Decimal

from django.db.models import (
    BooleanField,
    Case,
    DecimalField,
    ExpressionWrapper,
    F,
    Sum,
    Value,
    When,
)
from django.db.models.functions import Coalesce
from drf_spectacular.utils import extend_schema
from rest_framework import generics, mixins, viewsets
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.permissions import ADMIN_MANAGER
from apps.core.tenancy import TenantQuerySetMixin

from .filters import MovementFilter, ProductFilter, StockLevelFilter
from .models import Product, StockLevel, StockMovement, Supplier, Warehouse
from .serializers import (
    MovementSerializer,
    ProductSerializer,
    StockLevelSerializer,
    SupplierSerializer,
    WarehouseSerializer,
)

ZERO = Value(Decimal("0"), output_field=DecimalField())
DEC = DecimalField(max_digits=20, decimal_places=4)


def annotated_products(company_id):
    """Products with total_stock (sum across warehouses) and is_low_stock (total <= reorder level)."""
    return (
        Product.objects.filter(company_id=company_id)
        .order_by("sku")
        .annotate(total_stock=Coalesce(Sum("stock_levels__quantity"), ZERO, output_field=DecimalField()))
        .annotate(
            is_low_stock=Case(
                When(total_stock__lte=F("reorder_level"), then=Value(True)),
                default=Value(False),
                output_field=BooleanField(),
            )
        )
    )


class ProductViewSet(TenantQuerySetMixin, viewsets.ModelViewSet):
    """Staff read-only; Admin/Manager write. No DELETE: products referenced by the ledger are deactivated."""

    queryset = Product.objects.all()
    serializer_class = ProductSerializer
    write_roles = ADMIN_MANAGER
    http_method_names = ["get", "post", "patch", "put", "head", "options"]
    filterset_class = ProductFilter
    search_fields = ["sku", "name", "barcode"]
    ordering_fields = ["sku", "name", "category", "selling_price", "total_stock", "created_at"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Product.objects.none()
        return annotated_products(self.request.user.company_id)


class WarehouseViewSet(TenantQuerySetMixin, viewsets.ModelViewSet):
    queryset = Warehouse.objects.all()
    serializer_class = WarehouseSerializer
    write_roles = ADMIN_MANAGER
    http_method_names = ["get", "post", "patch", "put", "head", "options"]
    filterset_fields = ["is_active"]
    search_fields = ["name", "address"]


class SupplierViewSet(TenantQuerySetMixin, viewsets.ModelViewSet):
    queryset = Supplier.objects.all()
    serializer_class = SupplierSerializer
    write_roles = ADMIN_MANAGER
    search_fields = ["name", "email", "phone"]


class StockLevelViewSet(TenantQuerySetMixin, viewsets.ReadOnlyModelViewSet):
    queryset = StockLevel.objects.select_related("product", "warehouse")
    serializer_class = StockLevelSerializer
    filterset_class = StockLevelFilter
    search_fields = ["product__sku", "product__name"]
    ordering_fields = ["quantity", "product__sku"]


class MovementViewSet(
    TenantQuerySetMixin,
    mixins.CreateModelMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    """Append-only: there is no update/delete route at all. Staff may create (type-restricted in serializer)."""

    queryset = StockMovement.objects.select_related(
        "product", "from_warehouse", "to_warehouse", "supplier", "created_by"
    )
    serializer_class = MovementSerializer
    write_roles = frozenset({"ADMIN", "MANAGER", "STAFF"})
    filterset_class = MovementFilter
    search_fields = ["reference", "note", "product__sku", "product__name"]
    ordering_fields = ["created_at", "quantity"]


# ----------------------------- reports -----------------------------
class ReportBase:
    read_roles = ADMIN_MANAGER


class StockSummaryReport(ReportBase, APIView):
    """Per warehouse: distinct SKUs held, total units, value at weighted-average cost."""

    @extend_schema(responses={200: dict})
    def get(self, request):
        rows = (
            StockLevel.objects.filter(company_id=request.user.company_id, quantity__gt=0)
            .values("warehouse_id", "warehouse__name")
            .annotate(
                sku_count=Sum(Value(1)),
                total_units=Sum("quantity"),
                value=Sum(ExpressionWrapper(F("quantity") * F("product__avg_cost"), output_field=DEC)),
            )
            .order_by("warehouse__name")
        )
        data = [
            {
                "warehouse": r["warehouse_id"],
                "warehouse_name": r["warehouse__name"],
                "sku_count": r["sku_count"],
                "total_units": r["total_units"],
                "value": r["value"],
            }
            for r in rows
        ]
        return Response({"results": data})


class LowStockReport(ReportBase, generics.ListAPIView):
    serializer_class = ProductSerializer
    filterset_fields = ["category"]
    search_fields = ["sku", "name"]
    ordering_fields = ["sku", "name", "total_stock"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Product.objects.none()
        return annotated_products(self.request.user.company_id).filter(is_active=True, is_low_stock=True)


class MovementHistoryReport(ReportBase, generics.ListAPIView):
    """Same data as /movements/ but restricted to Admin/Manager; supports date_from, date_to, type[]."""

    serializer_class = MovementSerializer
    filterset_class = MovementFilter
    search_fields = ["reference", "note", "product__sku"]
    ordering_fields = ["created_at", "quantity"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return StockMovement.objects.none()
        return StockMovement.objects.filter(company_id=self.request.user.company_id).select_related(
            "product", "from_warehouse", "to_warehouse", "supplier", "created_by"
        )


class ValuationReport(ReportBase, APIView):
    """Inventory valuation = sum(total qty * weighted average cost), per product + grand total."""

    @extend_schema(responses={200: dict})
    def get(self, request):
        qs = (
            annotated_products(request.user.company_id)
            .filter(total_stock__gt=0)
            .annotate(value=ExpressionWrapper(F("total_stock") * F("avg_cost"), output_field=DEC))
            .order_by("sku")
        )
        items = [
            {
                "product": p.id,
                "sku": p.sku,
                "name": p.name,
                "quantity": p.total_stock,
                "avg_cost": p.avg_cost,
                "value": p.value,
            }
            for p in qs
        ]
        total = sum((i["value"] for i in items), Decimal("0"))
        return Response({"total_value": total, "items": items})


class DashboardView(APIView):
    @extend_schema(responses={200: dict})
    def get(self, request):
        cid = request.user.company_id
        products = annotated_products(cid)
        can_see_value = request.user.role in ADMIN_MANAGER
        value = None
        if can_see_value:  # cost data hidden from Staff
            value = sum((p.total_stock * p.avg_cost for p in products.filter(total_stock__gt=0)), Decimal("0"))
        recent = StockMovement.objects.filter(company_id=cid).select_related(
            "product", "from_warehouse", "to_warehouse", "created_by"
        )[:10]
        return Response(
            {
                "total_skus": products.filter(is_active=True).count(),
                "total_stock_value": value,
                "low_stock_count": products.filter(is_active=True, is_low_stock=True).count(),
                "recent_movements": MovementSerializer(recent, many=True, context={"request": request}).data,
            }
        )
