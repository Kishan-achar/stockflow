from django.urls import path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("products", views.ProductViewSet, basename="product")
router.register("warehouses", views.WarehouseViewSet, basename="warehouse")
router.register("suppliers", views.SupplierViewSet, basename="supplier")
router.register("stock-levels", views.StockLevelViewSet, basename="stock-level")
router.register("movements", views.MovementViewSet, basename="movement")

urlpatterns = [
    path("dashboard/", views.DashboardView.as_view()),
    path("reports/stock-summary/", views.StockSummaryReport.as_view()),
    path("reports/low-stock/", views.LowStockReport.as_view()),
    path("reports/movements/", views.MovementHistoryReport.as_view()),
    path("reports/valuation/", views.ValuationReport.as_view()),
    *router.urls,
]
