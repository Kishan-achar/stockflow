import random
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.accounts.models import Company, Role, User
from apps.inventory import services
from apps.inventory.models import MovementType as MT
from apps.inventory.models import Product, Supplier, Warehouse

PASSWORD = "Demo@12345"


class Command(BaseCommand):
    help = "Create a demo tenant (Acme Traders) with users, warehouses, products and stock."

    @transaction.atomic
    def handle(self, *args, **opts):
        if User.objects.filter(email="admin@acme.test").exists():
            self.stdout.write("Demo tenant already exists - nothing to do.")
            return
        random.seed(7)
        company = Company.objects.create(name="Acme Traders")
        admin = User.objects.create_user(
            "admin@acme.test", PASSWORD, company=company, role=Role.ADMIN, first_name="Alice"
        )
        User.objects.create_user("manager@acme.test", PASSWORD, company=company, role=Role.MANAGER, first_name="Mark")
        User.objects.create_user("staff@acme.test", PASSWORD, company=company, role=Role.STAFF, first_name="Sam")

        main = Warehouse.objects.create(company=company, name="Main Warehouse", address="Kochi")
        east = Warehouse.objects.create(company=company, name="East Depot", address="Kannur")
        sup = [
            Supplier.objects.create(company=company, name=n, email=f"{n.split()[0].lower()}@supplier.test")
            for n in ("Globex Supplies", "Initech Wholesale")
        ]

        catalog = [
            ("TSH-001", "T-Shirt", "Apparel", "pcs", 150, 299, 30),
            ("JNS-001", "Jeans", "Apparel", "pcs", 450, 899, 20),
            ("SHO-001", "Sneakers", "Footwear", "pair", 900, 1799, 15),
            ("BAG-001", "Backpack", "Accessories", "pcs", 500, 999, 10),
            ("CAP-001", "Cap", "Accessories", "pcs", 80, 199, 25),
            ("BTL-001", "Water Bottle", "Accessories", "pcs", 120, 249, 40),
            ("RIC-001", "Rice 25kg", "Grocery", "bag", 1100, 1350, 10),
            ("OIL-001", "Cooking Oil 1L", "Grocery", "ltr", 110, 150, 50),
        ]
        for i, (sku, name, cat, unit, cost, price, reorder) in enumerate(catalog):
            p = Product.objects.create(
                company=company,
                sku=sku,
                name=name,
                category=cat,
                unit=unit,
                cost_price=cost,
                selling_price=price,
                reorder_level=reorder,
                barcode=f"89012345{i:04d}",
            )
            qty = Decimal(random.choice([5, 12, 40, 120, 200]))
            services.record_movement(
                company=company,
                user=admin,
                type=MT.PURCHASE_IN,
                product=p,
                quantity=qty,
                to_warehouse=main,
                unit_cost=Decimal(cost),
                supplier=sup[i % 2],
                reference=f"PO-{1000 + i}",
            )
            # second purchase at a different cost -> exercises weighted average
            services.record_movement(
                company=company,
                user=admin,
                type=MT.PURCHASE_IN,
                product=p,
                quantity=Decimal(10),
                to_warehouse=main,
                unit_cost=Decimal(cost) * Decimal("1.1"),
                supplier=sup[i % 2],
                reference=f"PO-{2000 + i}",
            )
            services.record_movement(
                company=company,
                user=admin,
                type=MT.TRANSFER,
                product=p,
                quantity=Decimal(3),
                from_warehouse=main,
                to_warehouse=east,
                reference=f"TR-{i}",
            )
            services.record_movement(
                company=company,
                user=admin,
                type=MT.SALE_OUT,
                product=p,
                quantity=Decimal(2),
                from_warehouse=main,
                reference=f"SO-{i}",
            )
        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded 'Acme Traders'. Logins (password {PASSWORD}): admin@acme.test, manager@acme.test, staff@acme.test"
            )
        )
