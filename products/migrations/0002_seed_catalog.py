from django.db import migrations


PRODUCTS = (
    ("Mosquito reppelent Big size", "180Pcs/Ctn.", "Mosquito reppelent", "460000.00", 24),
    ("Mosquito reppelent small size", "180Pcs/Ctn.", "Mosquito reppelent", "360000.00", 12),
    ("Splair", "180Pcs/Ctn.", "Mosquito reppelent", "1200000.00", 18),
    ("Plate 8' ", "72Pcs.Ctn.", "Dishes", "185000.00", 7),
    ("Plate 7' ", "72Pcs/Ctn.", "Dishes", "185000.00", 16),
    ("Plate 9' ", "72Pcs/ctn.", "Dishes", "185000.00", 3),
    ("Chaussures running", "30Mettre/Roulon.", "Roulon", "1000000.00", 9),
    ("noir", "30Mettre/Roulon.", "Roulon", "1000000.00", 0),
    ("Vert", "30Mettre/Roulon.", "Roulon", "1000000.00", 35),
    ("Gucci", "30Mettre/Roulon.", "Roulon", "1000000.00", 20),
)


def seed_catalog(apps, schema_editor):
    Seller = apps.get_model("sellers", "Seller")
    Product = apps.get_model("products", "Product")
    seller, _ = Seller.objects.get_or_create(
        shop_name="JULEH BUSINESS COMPANY",
        defaults={
            "phone": "+25700000000",
            "category": "General",
            "city": "Bujumbura",
            "status": "approved",
        },
    )
    if seller.status != "approved":
        seller.status = "approved"
        seller.save(update_fields=("status",))

    for name, description, category, price, stock in PRODUCTS:
        Product.objects.get_or_create(
            seller=seller,
            name=name,
            defaults={
                "description": description,
                "category": category,
                "price": price,
                "stock": stock,
                "city": "Bujumbura",
            },
        )


class Migration(migrations.Migration):

    dependencies = [
        ("products", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(seed_catalog, migrations.RunPython.noop),
    ]
