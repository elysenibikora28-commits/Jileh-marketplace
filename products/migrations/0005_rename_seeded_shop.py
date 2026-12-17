from django.db import migrations


OLD_SHOP_NAME = "JULEH BUSINESS COMPANY"
NEW_SHOP_NAME = "Jileh Marketplace"
SEEDED_SHOP_DETAILS = {
    "user__isnull": True,
    "phone": "+25700000000",
    "category": "General",
    "status": "approved",
}


def rename_seeded_shop(apps, schema_editor):
    Seller = apps.get_model("sellers", "Seller")
    Seller.objects.using(schema_editor.connection.alias).filter(
        shop_name=OLD_SHOP_NAME,
        **SEEDED_SHOP_DETAILS,
    ).update(shop_name=NEW_SHOP_NAME)


def reverse_rename_seeded_shop(apps, schema_editor):
    Seller = apps.get_model("sellers", "Seller")
    Seller.objects.using(schema_editor.connection.alias).filter(
        shop_name=NEW_SHOP_NAME,
        **SEEDED_SHOP_DETAILS,
    ).update(shop_name=OLD_SHOP_NAME)


class Migration(migrations.Migration):

    dependencies = [
        ("products", "0004_product_image"),
        ("sellers", "0003_seller_preferred_language_and_more"),
    ]

    operations = [
        migrations.RunPython(rename_seeded_shop, reverse_rename_seeded_shop),
    ]
