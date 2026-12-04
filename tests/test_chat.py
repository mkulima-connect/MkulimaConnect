from decimal import Decimal

from asgiref.sync import async_to_sync
from channels.testing import WebsocketCommunicator
from django.contrib.auth import get_user_model
from django.test import TransactionTestCase, override_settings
from django.urls import reverse

from MkulimaSystem.asgi import application
from chat import services
from chat.models import ChatRoom, Message, NegotiationOffer
from notifications.models import Notification
from orders.models import Order
from products.models import Product
from tests import ModelTestMixin

User = get_user_model()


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

    def test_message_notifies_counterpart_with_link(self):
        room = self._room()
        self.client.force_login(self.buyer)
        self.client.post(
            reverse("chat:send_message", args=[room.id]),
            {"message": "Can you deliver on Friday?"},
        )
        notification = Notification.objects.get(recipient=self.farmer)
        self.assertEqual(notification.title, "New negotiation message")
        self.assertIn("chatbuyer", notification.message)
        self.assertIn("Friday", notification.message)
        self.assertEqual(notification.link, reverse("chat:room", args=[room.id]))
        self.assertEqual(Notification.objects.filter(recipient=self.buyer).count(), 0)

    def test_offer_notifies_counterpart(self):
        room = self._room()
        self.client.force_login(self.buyer)
        self.client.post(
            reverse("chat:create_offer", args=[room.id]),
            {"unit_price": "750.00", "quantity": 10},
        )
        notification = Notification.objects.get(recipient=self.farmer)
        self.assertEqual(notification.title, "New negotiation offer")
        self.assertIn("750.00", notification.message)
        self.assertIn("Maize", notification.message)

    def test_accepting_offer_notifies_proposer_with_order_link(self):
        room = self._room()
        offer = NegotiationOffer.objects.create(
            room=room, proposed_by=self.buyer, unit_price=Decimal("700.00"), quantity=10
        )
        self.client.force_login(self.farmer)
        self.client.post(reverse("chat:accept_offer", args=[room.id, offer.id]))
        order = Order.objects.get()
        notification = Notification.objects.get(recipient=self.buyer, title="Offer accepted")
        self.assertIn(f"Order #{order.id}", notification.message)
        self.assertEqual(notification.link, reverse("orders:order_detail", args=[order.id]))

    def test_declining_offer_notifies_proposer(self):
        room = self._room()
        offer = NegotiationOffer.objects.create(
            room=room, proposed_by=self.buyer, unit_price=Decimal("700.00"), quantity=10
        )
        self.client.force_login(self.farmer)
        self.client.post(reverse("chat:reject_offer", args=[room.id, offer.id]))
        notification = Notification.objects.get(recipient=self.buyer)
        self.assertEqual(notification.title, "Offer declined")
        self.assertIn("chatfarmer", notification.message)

    def test_withdrawing_offer_notifies_counterpart(self):
        room = self._room()
        offer = NegotiationOffer.objects.create(
            room=room, proposed_by=self.buyer, unit_price=Decimal("700.00"), quantity=10
        )
        self.client.force_login(self.buyer)
        self.client.post(reverse("chat:reject_offer", args=[room.id, offer.id]))
        notification = Notification.objects.get(recipient=self.farmer)
        self.assertEqual(notification.title, "Offer withdrawn")

    def test_closing_negotiation_notifies_counterpart(self):
        room = self._room()
        self.client.force_login(self.buyer)
        self.client.post(reverse("chat:close_negotiation", args=[room.id]))
        notification = Notification.objects.get(recipient=self.farmer)
        self.assertEqual(notification.title, "Negotiation closed")
        self.assertIn("chatbuyer", notification.message)

    def test_staff_closing_negotiation_notifies_both_parties(self):
        room = self._room()
        self.client.force_login(self.staff)
        self.client.post(reverse("chat:close_negotiation", args=[room.id]))
        for user in (self.buyer, self.farmer):
            with self.subTest(user=user.username):
                notification = Notification.objects.get(recipient=user)
                self.assertEqual(notification.title, "Negotiation closed")
                self.assertIn("MkulimaConnect team", notification.message)

    def test_notification_list_shows_deep_link(self):
        room = self._room()
        services.send_message(room, self.farmer, "We can deliver on Friday.")
        self.client.force_login(self.buyer)
        response = self.client.get(reverse("notifications:list"))
        self.assertContains(response, "New negotiation message")
        self.assertContains(response, f'href="{reverse("chat:room", args=[room.id])}"')
        self.assertContains(response, "Open")

    def test_unread_count_tracks_other_party_messages(self):
        room = self._room()
        services.send_message(room, self.buyer, "Hello supplier")
        self.assertEqual(room.unread_message_count(self.buyer), 0)
        self.assertEqual(room.unread_message_count(self.farmer), 1)

        services.send_message(room, self.farmer, "Hello buyer")
        self.assertEqual(room.unread_message_count(self.buyer), 1)
        self.assertEqual(room.unread_message_count(self.farmer), 1)

    def test_opening_room_marks_messages_read(self):
        room = self._room()
        services.send_message(room, self.buyer, "Please confirm")
        self.client.force_login(self.farmer)

        self.client.get(reverse("chat:room", args=[room.id]))
        room.refresh_from_db()
        self.assertIsNotNone(room.farmer_last_read_at)
        self.assertEqual(room.unread_message_count(self.farmer), 0)

    def test_inbox_shows_unread_badge(self):
        room = self._room()
        services.send_message(room, self.buyer, "Any update?")
        self.client.force_login(self.farmer)

        response = self.client.get(reverse("chat:inbox"))
        self.assertContains(response, "1 new")

    def test_unread_badge_clears_after_opening_room(self):
        room = self._room()
        services.send_message(room, self.buyer, "Any update?")
        self.client.force_login(self.farmer)

        self.client.get(reverse("chat:room", args=[room.id]))
        response = self.client.get(reverse("chat:inbox"))
        self.assertNotContains(response, "1 new")

    def test_nav_badge_counts_unread_negotiations(self):
        room = self._room()
        services.send_message(room, self.buyer, "New terms")
        self.client.force_login(self.farmer)

        response = self.client.get(reverse("products:product_list"))
        self.assertEqual(response.context["unread_negotiation_count"], 1)
        self.assertContains(response, 'class="nav-badge">1</span>')

    def test_staff_have_no_negotiation_unread_badge(self):
        room = self._room()
        services.send_message(room, self.buyer, "New terms")
        self.client.force_login(self.staff)

        response = self.client.get(reverse("products:product_list"))
        self.assertEqual(response.context["unread_negotiation_count"], 0)

from asgiref.sync import async_to_sync
from channels.testing import WebsocketCommunicator
from django.contrib.auth import get_user_model
from django.test import TransactionTestCase, override_settings

from MkulimaSystem.asgi import application

User = get_user_model()

IN_MEMORY_CHANNEL_LAYER = {
    "default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}
}


@override_settings(CHANNEL_LAYERS=IN_MEMORY_CHANNEL_LAYER)
class ChatWebsocketTests(TransactionTestCase):
    def setUp(self):
        self.farmer = User.objects.create_user(username="wsfarmer", password="pass12345", role="farmer")
        self.buyer = User.objects.create_user(username="wsbuyer", password="pass12345", role="buyer")
        self.other = User.objects.create_user(username="wsother", password="pass12345", role="buyer")
        self.product = Product.objects.create(
            farmer=self.farmer,
            name="Sesame",
            description="White sesame",
            price=Decimal("1200.00"),
            location="Lindi",
            quantity=20,
        )
        self.room = ChatRoom.objects.create(product=self.product, buyer=self.buyer, farmer=self.farmer)

    def _session_cookie(self, user):
        self.client.force_login(user)
        return self.client.cookies["sessionid"].value

    def _communicator(self, cookie):
        return WebsocketCommunicator(
            application,
            f"/ws/chat/{self.room.name}/",
            headers=[(b"cookie", f"sessionid={cookie}".encode())],
        )

    def test_participant_can_connect_and_send(self):
        cookie = self._session_cookie(self.buyer)

        async def _run():
            communicator = self._communicator(cookie)
            connected, _ = await communicator.connect()
            self.assertTrue(connected)
            await communicator.send_json_to({"message": "Is the sesame cleaned?"})
            payload = await communicator.receive_json_from()
            await communicator.disconnect()
            return payload

        payload = async_to_sync(_run)()
        self.assertEqual(payload["sender"], "wsbuyer")
        self.assertEqual(payload["message"], "Is the sesame cleaned?")
        self.assertEqual(Message.objects.filter(chat_room=self.room).count(), 1)

    def test_non_participant_cannot_connect(self):
        cookie = self._session_cookie(self.other)

        async def _run():
            communicator = self._communicator(cookie)
            connected, _ = await communicator.connect()
            await communicator.disconnect()
            return connected

        self.assertFalse(async_to_sync(_run)())

    def test_closed_room_rejects_messages(self):
        self.room.status = ChatRoom.STATUS_CLOSED
        self.room.save(update_fields=["status"])
        cookie = self._session_cookie(self.buyer)

        async def _run():
            communicator = self._communicator(cookie)
            connected, _ = await communicator.connect()
            self.assertTrue(connected)
            await communicator.send_json_to({"message": "Late message"})
            nothing_received = await communicator.receive_nothing(timeout=1)
            await communicator.disconnect()
            return nothing_received

        self.assertTrue(async_to_sync(_run)())
        self.assertEqual(Message.objects.filter(chat_room=self.room).count(), 0)
