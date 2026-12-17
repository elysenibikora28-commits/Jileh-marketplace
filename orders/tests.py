from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse


class OrderAdminTests(TestCase):
    def test_orders_are_created_through_checkout_not_admin(self):
        staff = User.objects.create_superuser(
            username="orderadmin",
            email="orderadmin@example.com",
            password="StrongPassword123!",
        )
        self.client.force_login(staff)

        changelist = self.client.get(reverse("admin:orders_order_changelist"))
        add_page = self.client.get(reverse("admin:orders_order_add"))

        self.assertEqual(changelist.status_code, 200)
        self.assertNotContains(changelist, "Add order")
        self.assertEqual(add_page.status_code, 403)
