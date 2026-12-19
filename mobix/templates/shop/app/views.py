"""A store: banners, categories, a product grid, product page, cart, checkout and orders.

Checkout needs an account (auth.login_required); the cart works without one.
Every picture is drawn by ui.Cover from the category's colours until you set
Product.image to a real photo (a URL or a file in assets/).
"""

from mobix import Screen, Tab, auth, db, ui
from mobix.i18n import _

from .models import CartItem, Category, Order, Product, seed

CURRENCY = "$"

TABS = [
    Tab("Shop", "/", "storefront"),
    Tab("Cart", "/cart", "shopping_bag"),
    Tab("Orders", "/orders", "receipt_long"),
    Tab("Profile", "/profile", "person"),
]


def money(value):
    return f"{CURRENCY}{value:,.2f}".replace(".00", "")


def cart_count():
    return sum(i.quantity for i in CartItem.objects.all())


def add_to_cart(product, quantity=1):
    item = CartItem.objects.filter(product=product).first()
    if item:
        item.quantity += quantity
        item.save()
    else:
        CartItem.objects.create(product=product, quantity=quantity)


def picture(p, height, radius=None, hero=True):
    c = p.category
    cover = ui.Cover(c.icon if c else "shopping_bag", colors=[c.color, c.color2] if c else None,
                     height=height, radius=radius, image=p.image or None, label=_(p.badge) if p.badge else None)
    return ui.Hero(f"product-{p.pk}", cover) if hero else cover


def product_card(request, p):
    def buy(e):
        add_to_cart(p)
        request.toast(_("{name} added to cart", name=p.name))
        request.refresh()

    add = ui.Pressable(ui.Container(ui.Icon(ui.icon("add"), color="#FFFFFF", size=20), width=34, height=34,
                                    border_radius=12, gradient=ui.gradient(), alignment=ui.Alignment.CENTER),
                       buy, scale=0.85)
    price = [ui.Text(money(p.price), size=16, weight=ui.FontWeight.W_800)]
    if p.old_price:
        price.append(ui.Text(money(p.old_price), size=12, color=ui.Colors.OUTLINE,
                             style=ui.TextStyle(decoration=ui.TextDecoration.LINE_THROUGH)))
    return ui.Surface(ui.Column([
        picture(p, 120, radius=14),
        ui.Text(p.name, size=14.5, weight=ui.FontWeight.W_600, max_lines=1, overflow=ui.TextOverflow.ELLIPSIS),
        ui.Rating(p.rating),
        ui.Row([ui.Column(price, spacing=0, expand=True), add], vertical_alignment=ui.CrossAxisAlignment.END),
    ], spacing=7), padding=10, on_click=lambda e: request.navigate("product", pk=p.pk))


def catalog(request):
    seed()
    current = request.query.get("cat", "")
    products = Product.objects.select_related("category")
    if current:
        products = products.filter(category=int(current))
    query = request.query.get("q", "").strip().lower()
    items = [p for p in products if query in p.name.lower()]

    def search(e):
        request.navigate("catalog", replace=True, **({"q": e.control.value} if e.control.value else {}))

    banners = ui.Carousel([
        ui.Promo(_("Summer sale"), _("Up to 30% off audio this week"), _("Shop now"), icon=ui.icon("headphones"),
                 on_action=lambda e: request.navigate("catalog", replace=True, cat=3)),
        ui.Promo(_("New laptops"), _("Light, fast and silent"), _("Explore"), icon=ui.icon("laptop_mac"),
                 colors=["#0EA5E9", "#2563EB"], on_action=lambda e: request.navigate("catalog", replace=True, cat=2)),
        ui.Promo(_("Free delivery"), _("On every order over $50"), icon=ui.icon("local_shipping"),
                 colors=["#10B981", "#0D9488"]),
    ], height=168)
    chips = ui.ChipBar([("", _("All"))] + [(str(c.pk), _(c.name)) for c in Category.objects.all()], current,
                       lambda v: request.navigate("catalog", replace=True, **({"cat": v} if v else {})))
    grid = ui.Grid([product_card(request, p) for p in items], columns=2) if items else \
        ui.Empty(_("Try another word or category."), "search_off", title=_("Nothing found"))
    count = cart_count()
    return Screen(appbar=False, tabs=TABS, body=[
        *ui.Stagger([
            ui.Header(_("Discover"), _("Hello! What are you looking for?"), trailing=[
                ui.IconAction("shopping_bag", lambda e: request.navigate("cart", replace=True), badge=count or None)]),
            ui.SearchField(_("Search products"), on_submit=search, value=request.query.get("q", "")),
            banners,
            ui.Section(_("Categories")),
            chips,
            ui.Section(_("Popular"), _("See all") if current else None,
                       lambda e: request.navigate("catalog", replace=True)),
        ], step=0.05),
        ui.Appear(grid, delay=0.3),
    ])


def product(request, pk):
    p = Product.objects.select_related("category").get(pk=pk)
    qty = ui.Stepper(1, minimum=1, maximum=max(1, p.stock))

    def buy(e):
        add_to_cart(p, qty.value)
        request.toast(_("{name} added to cart", name=p.name))
        request.back()

    tags = [ui.Tag(_(p.category.name), p.category.color, p.category.icon)] if p.category else []
    tags.append(ui.Tag(_("{n} in stock", n=p.stock) if p.stock else _("Sold out"),
                       "#16A34A" if p.stock else "#DC2626"))
    price = [ui.Text(money(p.price), size=28, weight=ui.FontWeight.W_800)]
    if p.old_price:
        price.append(ui.Text(money(p.old_price), size=15, color=ui.Colors.OUTLINE,
                             style=ui.TextStyle(decoration=ui.TextDecoration.LINE_THROUGH)))
    return Screen(title="", body=[
        picture(p, 280),
        *ui.Stagger([
            ui.Row(tags, spacing=8),
            ui.Heading(p.name, size=26),
            ui.Rating(p.rating, count=48 + p.pk * 17, size=14),
            ui.Text(p.description, size=15, color=ui.Colors.ON_SURFACE_VARIANT),
            ui.Row([ui.Row(price, spacing=10, vertical_alignment=ui.CrossAxisAlignment.END, expand=True), qty]),
            ui.Button(_("Add to cart"), buy, icon="shopping_bag", expand=True, disabled=p.stock <= 0),
        ], step=0.05, start=0.1),
    ])


def cart(request):
    items = list(CartItem.objects.select_related("product"))
    subtotal = sum(i.product.price * i.quantity for i in items)
    delivery = 0 if subtotal >= 50 or not items else 5

    def change(item):
        def handler(value):
            if value <= 0:
                item.delete()
            else:
                item.quantity = value
                item.save()
            request.refresh()
        return handler

    def checkout(e):
        if not request.user.is_authenticated:
            request.navigate("login", next="/cart")
            return
        with db.atomic():
            Order.objects.create(user=request.user, total=subtotal + delivery, items=[
                {"product": i.product.name, "quantity": i.quantity, "price": i.product.price} for i in items])
            for i in items:
                i.product.stock = max(0, i.product.stock - i.quantity)
                i.product.save()
            CartItem.objects.all().delete()
        request.toast(_("Thank you! Order placed."))
        request.navigate("orders", replace=True)

    if not items:
        return Screen(title=_("Cart"), tabs=TABS, body=[ui.Appear(ui.Empty(
            _("Add something you like and it will wait for you here."), "shopping_bag",
            title=_("Your cart is empty"), action=_("Start shopping"),
            on_action=lambda e: request.navigate("catalog", replace=True)))])
    rows = [ui.ListItem(i.product.name, money(i.product.price),
                        leading=ui.Container(picture(i.product, 56, radius=14, hero=False), width=56),
                        trailing=ui.Stepper(i.quantity, change(i))) for i in items]

    def line(label, value, strong=False):
        size = 17 if strong else 14.5
        weight = ui.FontWeight.W_800 if strong else ui.FontWeight.W_500
        return ui.Row([ui.Text(label, size=size, weight=weight, expand=True), ui.Text(value, size=size, weight=weight)])

    summary = ui.Surface(ui.Column([
        line(_("Subtotal"), money(subtotal)),
        line(_("Delivery"), money(delivery) if delivery else _("Free")),
        ui.Divider(height=8),
        line(_("Total"), money(subtotal + delivery), strong=True),
        ui.Button(_("Checkout"), checkout, icon="lock", expand=True),
    ], spacing=10))
    return Screen(title=_("Cart"), subtitle=_("{n} items", n=sum(i.quantity for i in items)), tabs=TABS,
                  body=[*ui.Stagger(rows), ui.Appear(summary, delay=0.2)])


STATUS_COLORS = {"Processing": "#F59E0B", "Shipped": "#0EA5E9", "Delivered": "#16A34A"}


@auth.login_required
def orders(request):
    rows = [
        ui.ListItem(_("Order #{n}", n=o.pk), f"{o.created:%d %b, %H:%M} · " + ", ".join(
            f"{x['product']} × {x['quantity']}" for x in (o.items or [])), icon="inventory_2",
            trailing=ui.Column([ui.Text(money(o.total), size=15, weight=ui.FontWeight.W_800),
                                ui.Tag(_(o.status), STATUS_COLORS.get(o.status))],
                               horizontal_alignment=ui.CrossAxisAlignment.END, spacing=4, tight=True))
        for o in Order.objects.filter(user=request.user)
    ]
    body = ui.Stagger(rows) if rows else [ui.Appear(ui.Empty(_("Your orders will appear here."), "receipt_long",
                                                             title=_("No orders yet")))]
    return Screen(title=_("Orders"), tabs=TABS, body=body)


def profile(request):
    user = request.user
    name = user.username if user.is_authenticated else _("Guest")
    orders_count = Order.objects.filter(user=user).count() if user.is_authenticated else 0

    def logout(e):
        auth.logout(request)
        request.navigate("catalog", replace=True)

    account = ui.SettingsGroup([
        ui.SettingsItem(_("My orders"), "receipt_long", value=str(orders_count),
                        on_click=lambda e: request.navigate("orders", replace=True)),
    ], _("Account"))
    look = ui.SettingsGroup([ui.Container(ui.ThemeModeSwitch(request), padding=10),
                             ui.Container(ui.LanguageSwitch(request), padding=ui.Padding.only(left=10, right=10, bottom=10))],
                            _("Appearance"))
    last = (ui.SettingsItem(_("Log out"), "logout", on_click=logout, danger=True) if user.is_authenticated else
            ui.SettingsItem(_("Log in"), "login", on_click=lambda e: request.navigate("login", next="/profile")))
    return Screen(title=_("Profile"), tabs=TABS, body=ui.Stagger([
        ui.ProfileHeader(name, user.email if user.is_authenticated and user.email else _("Welcome to the shop"),
                         stats=[(_("Orders"), orders_count), (_("In cart"), cart_count()), (_("Bonus"), "120")]),
        account, look, ui.SettingsGroup([last]),
    ]))
