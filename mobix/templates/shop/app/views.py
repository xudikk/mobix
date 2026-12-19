"""A small shop: catalog with categories, product page, cart and orders.

Checkout needs an account (auth.login_required); the cart works without one.
"""

from mobix import Screen, Tab, auth, db, ui
from mobix.i18n import _

from .models import CartItem, Category, Order, Product, seed

CURRENCY = "$"

TABS = [
    Tab("Shop", "/", ui.Icons.STOREFRONT_OUTLINED, ui.Icons.STOREFRONT),
    Tab("Cart", "/cart", ui.Icons.SHOPPING_CART_OUTLINED, ui.Icons.SHOPPING_CART),
    Tab("Orders", "/orders", ui.Icons.RECEIPT_LONG_OUTLINED, ui.Icons.RECEIPT_LONG),
]


def money(value):
    return f"{CURRENCY}{value:,.2f}"


def add_to_cart(product, quantity=1):
    item = CartItem.objects.filter(product=product).first()
    if item:
        item.quantity += quantity
        item.save()
    else:
        CartItem.objects.create(product=product, quantity=quantity)


def catalog(request):
    seed()
    current = request.query.get("cat")
    chips = [ui.Chip(label=ui.Text(_("All")), selected=not current,
                     on_click=lambda e: request.navigate("catalog", replace=True))]
    for c in Category.objects.all():
        chips.append(ui.Chip(label=ui.Text(_(c.name)), selected=current == str(c.pk),
                             on_click=lambda e, pk=c.pk: request.navigate("catalog", replace=True, cat=pk)))
    products = Product.objects.select_related("category")
    if current:
        products = products.filter(category=int(current))

    def buy(p):
        def handler(e):
            add_to_cart(p)
            request.toast(_("Added to cart"))
        return handler

    cards = [
        ui.Card(content=ui.ListTile(
            title=ui.Text(p.name, weight=ui.FontWeight.BOLD),
            subtitle=ui.Text(f"{money(p.price)} · {_(p.category.name) if p.category else ''}"),
            trailing=ui.IconButton(icon=ui.Icons.ADD_SHOPPING_CART, on_click=buy(p)),
            on_click=lambda e, pk=p.pk: request.navigate("product", pk=pk),
        ))
        for p in products
    ]
    return Screen(title=_("Shop"), tabs=TABS, body=[ui.Row(chips, wrap=True), *cards])


def product(request, pk):
    p = Product.objects.get(pk=pk)

    def buy(e):
        add_to_cart(p)
        request.toast(_("Added to cart"))
        request.back()

    return Screen(title=p.name, body=[
        ui.Title(money(p.price)),
        ui.Text(p.description),
        ui.Muted(_("{n} in stock", n=p.stock)),
        ui.FilledButton(_("Add to cart"), icon=ui.Icons.ADD_SHOPPING_CART, on_click=buy,
                        disabled=p.stock <= 0),
    ])


def cart(request):
    items = list(CartItem.objects.select_related("product"))
    total = sum(i.product.price * i.quantity for i in items)

    def change(item, delta):
        def handler(e):
            item.quantity += delta
            item.delete() if item.quantity <= 0 else item.save()
            request.refresh()
        return handler

    def checkout(e):
        if not request.user.is_authenticated:
            request.navigate("login", next="/cart")
            return
        with db.atomic():
            Order.objects.create(user=request.user, total=total, items=[
                {"product": i.product.name, "quantity": i.quantity, "price": i.product.price} for i in items])
            for i in items:
                i.product.stock = max(0, i.product.stock - i.quantity)
                i.product.save()
            CartItem.objects.all().delete()
        request.toast(_("Thank you! Order placed."))
        request.navigate("orders", replace=True)

    rows = [
        ui.ListTile(
            title=ui.Text(i.product.name),
            subtitle=ui.Text(f"{money(i.product.price)} × {i.quantity}"),
            trailing=ui.Row([
                ui.IconButton(icon=ui.Icons.REMOVE, on_click=change(i, -1)),
                ui.Text(str(i.quantity)),
                ui.IconButton(icon=ui.Icons.ADD, on_click=change(i, 1)),
            ], tight=True),
        )
        for i in items
    ]
    body = rows or [ui.Empty(_("Your cart is empty."), ui.Icons.SHOPPING_CART_OUTLINED)]
    if rows:
        body += [ui.Divider(), ui.Title(_("Total: {total}", total=money(total))),
                 ui.FilledButton(_("Checkout"), icon=ui.Icons.PAYMENT, on_click=checkout)]
    return Screen(title=_("Cart"), tabs=TABS, body=body)


@auth.login_required
def orders(request):
    rows = [
        ui.ListTile(
            leading=ui.Icon(ui.Icons.RECEIPT_LONG),
            title=ui.Text(_("Order #{n}", n=o.pk) + f" · {money(o.total)}"),
            subtitle=ui.Text(f"{o.created:%d %b %Y %H:%M} · " + ", ".join(
                f"{x['product']} × {x['quantity']}" for x in (o.items or []))),
        )
        for o in Order.objects.filter(user=request.user)
    ]
    return Screen(title=_("Orders"), tabs=TABS, body=rows or [ui.Empty(_("No orders yet."))])
