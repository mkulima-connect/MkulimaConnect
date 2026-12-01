import hashlib
import hmac
import json
import uuid

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from orders.models import Order
from .models import Transaction
from django.utils.translation import gettext as _
from .services import PaymentGatewayService


def _sync_order_from_transaction(tx: Transaction):
    if not tx.order_id:
        return
    order = tx.order
    if tx.status == Transaction.STATUS_SUCCESS and order.status != Order.STATUS_PAID:
        order.status = Order.STATUS_PAID
        order.save(update_fields=["status", "updated_at"])
        product = order.product
        if product.quantity >= order.quantity:
            product.quantity -= order.quantity
        else:
            product.quantity = 0
        if product.quantity == 0:
            product.sold = True
        product.save(update_fields=["quantity", "sold", "updated_at"])
    elif tx.status in {Transaction.STATUS_FAILED, Transaction.STATUS_CANCELLED} and order.status == Order.STATUS_PENDING:
        order.status = Order.STATUS_CANCELLED
        order.save(update_fields=["status", "updated_at"])


@login_required
@require_POST
def initiate_payment(request, order_id):
    order = get_object_or_404(Order.objects.select_related("product"), id=order_id, buyer=request.user)
    if not order.is_payable:
        messages.error(request, _("This order is not payable."))
        return redirect("orders:order_detail", order_id=order.id)

    account_number = request.POST.get("account_number", "").strip()
    provider = request.POST.get("provider", "manual").strip() or "manual"
    if not account_number:
        messages.error(request, _("Account number is required."))
        return redirect("orders:order_detail", order_id=order.id)

    response = PaymentGatewayService.send_payment(
        account_number=account_number,
        amount=order.total_price,
        currency="TZS",
        external_id=f"TX-PREVIEW-{order.id}",
        provider=provider,
        additional_properties={"order_id": order.id, "product_id": order.product_id},
    )
    if not response.get("ok"):
        messages.warning(request, response.get("message") or _("Payment gateway unavailable."))
        return redirect("orders:order_detail", order_id=order.id)

    tx = Transaction.objects.create(
        user=request.user,
        order=order,
        product=order.product,
        amount=order.total_price,
        currency="TZS",
        transaction_id=f"TX-{uuid.uuid4().hex[:12].upper()}",
        status=Transaction.STATUS_PENDING,
        raw_response=response,
    )
    _sync_order_from_transaction(tx)
    messages.info(request, _("Payment initiated."))
    return redirect("orders:order_detail", order_id=order.id)


def _valid_webhook_secret(request):
    secret = getattr(settings, "PAYMENT_WEBHOOK_SECRET", "")
    if not secret:
        return True
    provided = request.headers.get("X-Webhook-Secret", "")
    if provided and hmac.compare_digest(provided, secret):
        return True
    signature = request.headers.get("X-Webhook-Signature", "")
    if signature:
        digest = hmac.new(secret.encode(), request.body or b"", hashlib.sha256).hexdigest()
        return hmac.compare_digest(signature, digest)
    return False


@method_decorator(csrf_exempt, name="dispatch")
class PaymentCallbackView(View):
    def post(self, request):
        if not _valid_webhook_secret(request):
            return JsonResponse({"ok": False, "error": "invalid webhook secret"}, status=403)
        try:
            payload = json.loads(request.body.decode("utf-8") or "{}")
        except (json.JSONDecodeError, UnicodeDecodeError):
            payload = request.POST.dict()
        tx_id = payload.get("externalId") or payload.get("transaction_id") or payload.get("external_id")
        status = str(payload.get("status", "")).lower()
        if not tx_id:
            return JsonResponse({"ok": False, "error": "missing transaction id"}, status=400)
        tx = Transaction.objects.filter(transaction_id=tx_id).select_related("order", "order__product").first()
        if not tx:
            return JsonResponse({"ok": False, "error": "transaction not found"}, status=404)

        if tx.status == Transaction.STATUS_SUCCESS:
            return JsonResponse({"ok": True, "status": tx.status, "idempotent": True})

        tx.raw_response = payload
        if status in {"success", "successful", "paid", "completed"}:
            tx.status = Transaction.STATUS_SUCCESS
        elif status in {"failed", "error"}:
            tx.status = Transaction.STATUS_FAILED
        elif status in {"cancelled", "canceled"}:
            tx.status = Transaction.STATUS_CANCELLED
        tx.save()
        _sync_order_from_transaction(tx)
        return JsonResponse({"ok": True, "status": tx.status})

    def get(self, request):
        return JsonResponse({"ok": True, "gateway": "suspended"})


@login_required
def payment_list(request):
    txs = Transaction.objects.filter(user=request.user).select_related("order", "product")
    return render(request, "payments/payment_list.html", {"transactions": txs})
