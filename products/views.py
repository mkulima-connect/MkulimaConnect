from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.db.models import Avg, Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from accounts.decorators import role_required
from orders.models import Order
from .forms import ProductForm, ReviewForm
from .models import FavoriteSupplier, Product, Review, SavedSearch
from .services import apply_product_filters, notify_new_product_matches, regional_market_prices, supplier_scorecard

User = get_user_model()


def _can_review(user, product):
    if not user.is_authenticated or getattr(user, "role", "") != "buyer":
        return False
    return Order.objects.filter(
        Q(status=Order.STATUS_COMPLETED)
        | Q(status=Order.STATUS_PAID, fulfilment_status=Order.FULFILMENT_DELIVERED),
        buyer=user,
        product=product,
    ).exists()


def landing(request):
    return render(request, "landing_page.html")


def product_list(request):
    products = (
        Product.available()
        .select_related("farmer")
        .annotate(average_rating=Avg("reviews__rating"), review_count=Count("reviews"))
        .order_by("-created_at")
    )

    filters = {
        key: (request.GET.get(key) or "").strip()
        for key in ("q", "category", "location", "unit")
    }
    products = apply_product_filters(products, filters)
    has_filters = any(filters.values())

    available_products = Product.available()
    categories = (
        available_products.exclude(category="")
        .values_list("category", flat=True)
        .distinct()
        .order_by("category")
    )
    locations = (
        available_products.exclude(location="")
        .values_list("location", flat=True)
        .distinct()
        .order_by("location")
    )
    available_units = set(available_products.values_list("unit", flat=True))
    units = [choice for choice in Product.UNIT_CHOICES if choice[0] in available_units]

    can_save_search = (
        request.user.is_authenticated
        and getattr(request.user, "role", "") == "buyer"
        and has_filters
    )
    has_saved_search = False
    if can_save_search:
        has_saved_search = SavedSearch.objects.filter(
            buyer=request.user,
            query=filters["q"],
            category=filters["category"],
            location=filters["location"],
            unit=filters["unit"],
        ).exists()

    context = {
        "products": products,
        "categories": categories,
        "locations": locations,
        "units": units,
        "filters": filters,
        "has_filters": has_filters,
        "can_save_search": can_save_search,
        "has_saved_search": has_saved_search,
        "result_count": products.count(),
    }
    return render(request, "products/product_list.html", context)


def product_detail(request, pk):
    product = get_object_or_404(Product.objects.select_related("farmer"), pk=pk)
    reviews = product.reviews.select_related("user").all()
    rating_summary = reviews.aggregate(average=Avg("rating"), count=Count("id"))
    has_reviewed = request.user.is_authenticated and reviews.filter(user=request.user).exists()
    can_review = _can_review(request.user, product) and not has_reviewed
    supplier_offers = (
        Product.available()
        .filter(farmer=product.farmer)
        .exclude(pk=product.pk)
        .order_by("-created_at")[:4]
    )
    form = ReviewForm()
    if request.method == "POST" and request.user.is_authenticated:
        if not _can_review(request.user, product):
            messages.error(request, _("Only buyers with a delivered order can review this offer."))
            return redirect("products:product_detail", pk=pk)
        if has_reviewed:
            messages.info(request, _("You have already reviewed this offer."))
            return redirect("products:product_detail", pk=pk)
        form = ReviewForm(request.POST)
        if form.is_valid():
            review = form.save(commit=False)
            review.product = product
            review.user = request.user
            review.save()
            messages.success(request, _("Review submitted."))
            return redirect("products:product_detail", pk=pk)
    context = {
        "product": product,
        "reviews": reviews,
        "average_rating": rating_summary["average"],
        "review_count": rating_summary["count"],
        "can_review": can_review,
        "has_reviewed": has_reviewed,
        "form": form,
        "supplier_offers": supplier_offers,
    }
    return render(request, "products/product_detail.html", context)


def supplier_detail(request, pk):
    supplier = get_object_or_404(User, pk=pk, role="farmer")
    products = (
        Product.available()
        .filter(farmer=supplier)
        .select_related("farmer")
        .order_by("-created_at")
    )
    reviews = Review.objects.filter(product__farmer=supplier).select_related("user", "product")
    rating_summary = reviews.aggregate(average=Avg("rating"), count=Count("id"))
    is_favorite = (
        request.user.is_authenticated
        and getattr(request.user, "role", "") == "buyer"
        and FavoriteSupplier.objects.filter(buyer=request.user, supplier=supplier).exists()
    )
    return render(
        request,
        "products/supplier_detail.html",
        {
            "supplier": supplier,
            "products": products,
            "reviews": reviews[:5],
            "average_rating": rating_summary["average"],
            "review_count": rating_summary["count"],
            "is_favorite": is_favorite,
            "scorecard": supplier_scorecard(supplier),
        },
    )


@login_required
@role_required(["farmer"])
def market_prices(request):
    selected = request.GET.get("region")
    if selected is None:
        region = (request.user.region or "").strip() or None
    elif selected == "all":
        region = None
    else:
        region = selected.strip() or None

    data = regional_market_prices(request.user, region=region)
    data["selected_region"] = request.GET.get("region", region or "all")
    data["has_profile_region"] = bool((request.user.region or "").strip())
    return render(request, "products/market_prices.html", data)


@login_required
@role_required(["buyer"])
@require_POST
def save_search(request):
    filters = {
        key: (request.POST.get(key) or "").strip()
        for key in ("q", "category", "location", "unit")
    }
    if not any(filters.values()):
        messages.error(request, _("Add a filter before saving a search."))
        return redirect("products:product_list")

    saved, created = SavedSearch.objects.get_or_create(
        buyer=request.user,
        query=filters["q"],
        category=filters["category"],
        location=filters["location"],
        unit=filters["unit"],
    )
    if created:
        messages.success(request, _("Search saved. We will notify you when a matching offer is posted."))
    else:
        messages.info(request, _("This search is already saved."))
    return redirect(f"{reverse('products:product_list')}?{saved.query_string()}")


@login_required
@role_required(["buyer"])
@require_POST
def delete_search(request, pk):
    saved = get_object_or_404(SavedSearch, pk=pk, buyer=request.user)
    saved.delete()
    messages.success(request, _("Saved search removed."))
    return redirect("dashboards:buyer")


@login_required
@role_required(["buyer"])
@require_POST
def toggle_favorite(request, pk):
    supplier = get_object_or_404(User, pk=pk, role="farmer")
    if supplier.id == request.user.id:
        messages.error(request, _("You cannot save your own profile."))
        return redirect("products:supplier_detail", pk=supplier.pk)

    favorite = FavoriteSupplier.objects.filter(buyer=request.user, supplier=supplier).first()
    if favorite:
        favorite.delete()
        messages.success(request, _("Supplier removed from your saved list."))
    else:
        FavoriteSupplier.objects.create(buyer=request.user, supplier=supplier)
        messages.success(request, _("Supplier saved. Find them on your dashboard."))
    return redirect("products:supplier_detail", pk=supplier.pk)


@login_required
@role_required(["farmer"])
def product_create(request):
    if request.method == "POST":
        form = ProductForm(request.POST, request.FILES)
        if form.is_valid():
            product = form.save(commit=False)
            product.farmer = request.user
            product.save()
            notify_new_product_matches(product)
            messages.success(request, _("Product created."))
            return redirect("products:product_detail", pk=product.pk)
    else:
        form = ProductForm()
    return render(request, "products/product_form.html", {"form": form})
