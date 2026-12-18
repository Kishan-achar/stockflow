from django.contrib import admin

from .models import Product, StockLevel, StockMovement, Supplier, Warehouse

for m in (Product, Warehouse, Supplier, StockLevel, StockMovement):
    admin.site.register(m)
