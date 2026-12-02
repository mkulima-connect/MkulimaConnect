from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _

from accounts.decorators import role_required
from .forms import ProductForm, ReviewForm
from .models import Product

User = get_user_model()


def landing(request):
    return render(request, "landing_page.html")


def product_list(request):
    products = Product.available().select_related("farmer").order_by("-created_at")

    query = (request.GET.get("q") or "").strip()
    category = (request.GET.get("category") or "").strip()
    location = (request.GET.get("location") or "").strip()
    unit = (request.GET.get("unit") or "").strip()

    if query:
        products = products.filter(
            Q(name__icontains=query)
            | Q(description__icontains=query)
            | Q(farmer__username__icontains=query)
            | Q(farmer__business_name__icontains=query)
        )
    if category:
        products = products.filter(category__iexact=category)
    if location:
        products = products.filter(location__icontains=location)
    if unit:
        products = products.filter(unit=unit)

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

    context = {
        "products": products,
        "categories": categories,
        "locations": locations,
        "units": units,
        "filters": {
            "q": query,
            "category": category,
            "location": location,
            "unit": unit,
        },
        "has_filters": any([query, category, location, unit]),
        "result_count": products.count(),
    }
    return render(request, "products/product_list.html", context)


def product_detail(request, pk):
    product = get_object_or_404(Product.objects.select_related("farmer"), pk=pk)
    reviews = product.reviews.select_related("user").all().order_by("-created_at")
    supplier_offers = (
        Product.available()
        .filter(farmer=product.farmer)
        .exclude(pk=product.pk)
        .order_by("-created_at")[:4]
    )
    if request.method == "POST" and request.user.is_authenticated:
        form = ReviewForm(request.POST)
        if form.is_valid():
            review = form.save(commit=False)
            review.product = product
            review.user = request.user
            review.save()
            messages.success(request, _("Review submitted."))
            return redirect("products:product_detail", pk=pk)
    else:
        form = ReviewForm()
    context = {
        "product": product,
        "reviews": reviews,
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
    return render(
        request,
        "products/supplier_detail.html",
        {"supplier": supplier, "products": products},
    )


@login_required
@role_required(["farmer"])
def product_create(request):
    if request.method == "POST":
        form = ProductForm(request.POST, request.FILES)
        if form.is_valid():
            product = form.save(commit=False)
            product.farmer = request.user
            product.save()
            messages.success(request, _("Product created."))
            return redirect("products:product_detail", pk=product.pk)
    else:
        form = ProductForm()
    return render(request, "products/product_form.html", {"form": form})
