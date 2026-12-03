from decimal import Decimal

from django.urls import reverse

from chat.models import ChatRoom, Message, NegotiationOffer
from orders.models import Order
from products.models import Product
from tests import ModelTestMixin


class ChatTests(ModelTestMixin):
    def setUp(self):
        self.farmer = self.create_user("chatfarmer", role="farmer")
        self.buyer = self.create_user("chatbuyer", role="buyer")
        self.other = self.create_user("chatother", role="buyer")
        self.staff = self.create_user("chatstaff", role="buyer")
        self.staff.is_staff = True
        self.staff.save()
        self.product = Product.objects.create(
            farmer=self.farmer,
            name="Maize",
            description="Dry maize",
            price=Decimal("800.00"),
            location="Dodoma",
            quantity=40,
            min_order_quantity=5,
        )

    def _room(self):
        return ChatRoom.objects.create(product=self.product, buyer=self.buyer, farmer=self.farmer)

    def test_chat_room_requires_login(self):
        room = self._room()
        res = self.client.get(reverse("chat:room", args=[room.id]))
        self.assertEqual(res.status_code, 302)

    def test_participant_can_open_room(self):
        room = self._room()
        self.client.force_login(self.buyer)
        res = self.client.get(reverse("chat:room", args=[room.id]))
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "Maize")

    def test_non_participant_cannot_open_room(self):
        room = self._room()
        self.client.force_login(self.other)
        res = self.client.get(reverse("chat:room", args=[room.id]))
        self.assertEqual(res.status_code, 403)

    def test_non_participant_cannot_message_or_offer(self):
        room = self._room()
        self.client.force_login(self.other)
        message_res = self.client.post(
            reverse("chat:send_message", args=[room.id]), {"message": "Intruder"}
        )
        offer_res = self.client.post(
            reverse("chat:create_offer", args=[room.id]),
            {"unit_price": "700.00", "quantity": 10},
        )
        self.assertEqual(message_res.status_code, 403)
        self.assertEqual(offer_res.status_code, 403)
        self.assertEqual(Message.objects.count(), 0)
        self.assertEqual(NegotiationOffer.objects.count(), 0)

    def test_staff_cannot_send_messages_or_offers(self):
        room = self._room()
        self.client.force_login(self.staff)
        message_res = self.client.post(
            reverse("chat:send_message", args=[room.id]), {"message": "Oversight message"}
        )
        offer_res = self.client.post(
            reverse("chat:create_offer", args=[room.id]),
            {"unit_price": "700.00", "quantity": 10},
        )
        self.assertEqual(message_res.status_code, 403)
        self.assertEqual(offer_res.status_code, 403)
        self.assertEqual(Message.objects.count(), 0)
        self.assertEqual(NegotiationOffer.objects.count(), 0)

    def test_staff_can_open_oversight_view(self):
        room = self._room()
        self.client.force_login(self.staff)
        res = self.client.get(reverse("chat:room", args=[room.id]))
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "Oversight view")

    def test_staff_oversight_list(self):
        room = self._room()
        self.client.force_login(self.staff)
        res = self.client.get(reverse("chat:oversight"))
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "Maize")
        self.assertContains(res, self.buyer.username)

    def test_non_staff_cannot_open_oversight(self):
        self.client.force_login(self.buyer)
        res = self.client.get(reverse("chat:oversight"))
        self.assertEqual(res.status_code, 403)

    def test_inbox_only_shows_own_negotiations(self):
        self._room()
        other_product = Product.objects.create(
            farmer=self.farmer,
            name="Beans",
            description="Beans",
            price=Decimal("900.00"),
            location="Mbeya",
            quantity=30,
        )
        ChatRoom.objects.create(product=other_product, buyer=self.other, farmer=self.farmer)
        self.client.force_login(self.buyer)
        res = self.client.get(reverse("chat:inbox"))
        self.assertContains(res, "Maize")
        self.assertNotContains(res, "Beans")

    def test_start_negotiation_redirects_to_room(self):
        self.client.force_login(self.buyer)
        res = self.client.get(reverse("chat:start", args=[self.product.id]))
        room = ChatRoom.objects.get(product=self.product, buyer=self.buyer, farmer=self.farmer)
        self.assertRedirects(res, reverse("chat:room", args=[room.id]))

    def test_farmer_cannot_start_negotiation_on_own_offer(self):
        self.client.force_login(self.farmer)
        res = self.client.get(reverse("chat:start", args=[self.product.id]))
        self.assertRedirects(res, reverse("products:product_detail", args=[self.product.id]))
        self.assertEqual(ChatRoom.objects.count(), 0)

    def test_create_offer_persists_terms(self):
        room = self._room()
        self.client.force_login(self.buyer)
        res = self.client.post(
            reverse("chat:create_offer", args=[room.id]),
            {"unit_price": "750.00", "quantity": 10, "note": "Can collect today"},
        )
        self.assertEqual(res.status_code, 302)
        offer = NegotiationOffer.objects.get(room=room)
        self.assertEqual(offer.unit_price, Decimal("750.00"))
        self.assertEqual(offer.quantity, 10)
        self.assertEqual(offer.proposed_by, self.buyer)

    def test_offer_must_meet_minimum_quantity(self):
        room = self._room()
        self.client.force_login(self.buyer)
        self.client.post(
            reverse("chat:create_offer", args=[room.id]),
            {"unit_price": "750.00", "quantity": 2},
        )
        self.assertEqual(NegotiationOffer.objects.count(), 0)

    def test_offer_total_limit_is_enforced(self):
        room = self._room()
        self.client.force_login(self.buyer)
        res = self.client.post(
            reverse("chat:create_offer", args=[room.id]),
            {"unit_price": "90000000.00", "quantity": 10},
            follow=True,
        )
        self.assertEqual(NegotiationOffer.objects.count(), 0)
        self.assertContains(res, "Order total exceeds the maximum allowed value.")

    def test_cannot_accept_own_offer(self):
        room = self._room()
        offer = NegotiationOffer.objects.create(
            room=room,
            proposed_by=self.buyer,
            unit_price=Decimal("700.00"),
            quantity=10,
        )
        self.client.force_login(self.buyer)
        self.client.post(reverse("chat:accept_offer", args=[room.id, offer.id]))
        offer.refresh_from_db()
        self.assertEqual(offer.status, NegotiationOffer.STATUS_PENDING)
        self.assertEqual(Order.objects.count(), 0)

    def test_accepting_offer_creates_order(self):
        room = self._room()
        offer = NegotiationOffer.objects.create(
            room=room,
            proposed_by=self.buyer,
            unit_price=Decimal("700.00"),
            quantity=10,
        )
        self.client.force_login(self.farmer)
        res = self.client.post(reverse("chat:accept_offer", args=[room.id, offer.id]))
        self.assertEqual(res.status_code, 302)
        room.refresh_from_db()
        offer.refresh_from_db()
        self.assertEqual(offer.status, NegotiationOffer.STATUS_ACCEPTED)
        self.assertEqual(room.status, ChatRoom.STATUS_ACCEPTED)
        self.assertEqual(room.agreed_price, Decimal("700.00"))
        self.assertEqual(room.agreed_quantity, 10)
        order = Order.objects.get()
        self.assertEqual(order.buyer, self.buyer)
        self.assertEqual(order.farmer, self.farmer)
        self.assertEqual(order.total_price, Decimal("7000.00"))
        self.assertTrue(order.stock_reserved)
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity, 30)

    def test_accepting_offer_declines_competing_offers(self):
        room = self._room()
        accepted = NegotiationOffer.objects.create(
            room=room, proposed_by=self.buyer, unit_price=Decimal("700.00"), quantity=10
        )
        competing = NegotiationOffer.objects.create(
            room=room, proposed_by=self.farmer, unit_price=Decimal("850.00"), quantity=10
        )
        self.client.force_login(self.farmer)
        self.client.post(reverse("chat:accept_offer", args=[room.id, accepted.id]))
        competing.refresh_from_db()
        self.assertEqual(competing.status, NegotiationOffer.STATUS_DECLINED)

    def test_proposer_can_withdraw_offer(self):
        room = self._room()
        offer = NegotiationOffer.objects.create(
            room=room, proposed_by=self.buyer, unit_price=Decimal("700.00"), quantity=10
        )
        self.client.force_login(self.buyer)
        self.client.post(reverse("chat:reject_offer", args=[room.id, offer.id]))
        offer.refresh_from_db()
        self.assertEqual(offer.status, NegotiationOffer.STATUS_WITHDRAWN)

    def test_other_party_can_decline_offer(self):
        room = self._room()
        offer = NegotiationOffer.objects.create(
            room=room, proposed_by=self.buyer, unit_price=Decimal("700.00"), quantity=10
        )
        self.client.force_login(self.farmer)
        self.client.post(reverse("chat:reject_offer", args=[room.id, offer.id]))
        offer.refresh_from_db()
        self.assertEqual(offer.status, NegotiationOffer.STATUS_DECLINED)

    def test_participant_can_send_message(self):
        room = self._room()
        self.client.force_login(self.buyer)
        self.client.post(
            reverse("chat:send_message", args=[room.id]),
            {"message": "Can you deliver on Friday?"},
        )
        message = Message.objects.get(chat_room=room)
        self.assertEqual(message.sender, self.buyer)
        self.assertIn("Friday", message.content)

    def test_closed_negotiation_rejects_new_messages_and_offers(self):
        room = self._room()
        room.status = ChatRoom.STATUS_CLOSED
        room.save()
        self.client.force_login(self.buyer)
        self.client.post(reverse("chat:send_message", args=[room.id]), {"message": "Hello"})
        self.client.post(
            reverse("chat:create_offer", args=[room.id]),
            {"unit_price": "700.00", "quantity": 10},
        )
        self.assertEqual(Message.objects.count(), 0)
        self.assertEqual(NegotiationOffer.objects.count(), 0)

    def test_participant_can_close_negotiation(self):
        room = self._room()
        self.client.force_login(self.buyer)
        self.client.post(reverse("chat:close_negotiation", args=[room.id]))
        room.refresh_from_db()
        self.assertEqual(room.status, ChatRoom.STATUS_CLOSED)

    def test_staff_can_save_oversight_note(self):
        room = self._room()
        self.client.force_login(self.staff)
        self.client.post(
            reverse("chat:update_admin_note", args=[room.id]),
            {"admin_note": "Pricing looks consistent."},
        )
        room.refresh_from_db()
        self.assertEqual(room.admin_note, "Pricing looks consistent.")

    def test_non_staff_cannot_save_oversight_note(self):
        room = self._room()
        self.client.force_login(self.buyer)
        res = self.client.post(
            reverse("chat:update_admin_note", args=[room.id]),
            {"admin_note": "Should fail"},
        )
        self.assertEqual(res.status_code, 403)
        room.refresh_from_db()
        self.assertEqual(room.admin_note, "")

    def test_unavailable_offer_cannot_start_negotiation(self):
        self.product.sold = True
        self.product.save()
        self.client.force_login(self.buyer)
        res = self.client.get(reverse("chat:start", args=[self.product.id]))
        self.assertRedirects(res, reverse("products:product_detail", args=[self.product.id]))
        self.assertEqual(ChatRoom.objects.count(), 0)
