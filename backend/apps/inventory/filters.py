import django_filters as df

from .models import Product, StockLevel, StockMovement


class ProductFilter(df.FilterSet):
    category = df.CharFilter(lookup_expr="iexact")
    low_stock = df.BooleanFilter(method="filter_low_stock")

    class Meta:
        model = Product
        fields = ["category", "is_active", "low_stock"]

    def filter_low_stock(self, qs, name, value):
        # total_stock is annotated in the view
        return qs.filter(is_low_stock=bool(value))


class MovementFilter(df.FilterSet):
    date_from = df.DateFilter(field_name="created_at", lookup_expr="date__gte")
    date_to = df.DateFilter(field_name="created_at", lookup_expr="date__lte")
    warehouse = df.NumberFilter(method="filter_warehouse")
    type = df.MultipleChoiceFilter(choices=StockMovement._meta.get_field("type").choices)

    class Meta:
        model = StockMovement
        fields = ["type", "product", "supplier", "created_by", "date_from", "date_to", "warehouse"]

    def filter_warehouse(self, qs, name, value):
        from django.db.models import Q

        return qs.filter(Q(from_warehouse_id=value) | Q(to_warehouse_id=value))


class StockLevelFilter(df.FilterSet):
    class Meta:
        model = StockLevel
        fields = ["product", "warehouse"]
