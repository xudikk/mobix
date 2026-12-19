"""A wallet: balance card, spending chart, budgets, transactions and a screen to add one.

Charts are ui.LineChart, ui.BarChart and ui.Donut: drawn by Flutter, they follow
the theme. Amounts are plain floats here; use cents (IntegerField) in a real app.
"""

import datetime as dt

from mobix import Screen, Tab, settings, ui
from mobix.i18n import _

from .models import CATEGORIES, Budget, Transaction, seed

CURRENCY = "$"

TABS = [
    Tab("Home", "/", "home"),
    Tab("Stats", "/stats", "insights"),
    Tab("Settings", "/settings", "settings"),
]


def money(value, sign=False):
    text = f"{CURRENCY}{abs(value):,.2f}"
    return (("+" if value > 0 else "−") + text) if sign else text


def category_badge(name, size=44):
    icon, color = CATEGORIES.get(name, CATEGORIES["Other"])
    return ui.IconBadge(icon, color, size=size)


def transaction_row(t):
    return ui.ListItem(t.title, f"{_(t.category)} · {t.date:%d %b, %H:%M}", leading=category_badge(t.category),
                       trailing=ui.Text(money(t.amount, sign=True), size=15, weight=ui.FontWeight.W_700,
                                        color="#16A34A" if t.amount > 0 else None), card=False)


def last_days(n=7):
    today = dt.date.today()
    days = [today - dt.timedelta(days=i) for i in range(n - 1, -1, -1)]
    spent = {d: 0.0 for d in days}
    for t in Transaction.objects.all():
        if t.amount < 0 and t.date and t.date.date() in spent:
            spent[t.date.date()] += -t.amount
    return days, [round(spent[d], 2) for d in days]


def balance_card(balance, income, expense):
    def stat(label, value, icon):
        return ui.Row([ui.Container(ui.Icon(ui.icon(icon), size=16, color="#FFFFFF"), width=30, height=30,
                                    border_radius=15, bgcolor="#33FFFFFF", alignment=ui.Alignment.CENTER),
                       ui.Column([ui.Text(label, size=12, color="#CCFFFFFF"),
                                  ui.Text(value, size=15, weight=ui.FontWeight.W_700, color="#FFFFFF")],
                                 spacing=0, tight=True)], spacing=8, expand=True)

    content = ui.Column([
        ui.Row([ui.Text(_("Total balance"), size=13.5, color="#D9FFFFFF", expand=True),
                ui.Text("•••• 4821", size=13, color="#CCFFFFFF")]),
        ui.Text(money(balance), size=34, weight=ui.FontWeight.W_800, color="#FFFFFF"),
        ui.Container(height=6),
        ui.Row([stat(_("Income"), money(income), "south_west"), stat(_("Spent"), money(expense), "north_east")]),
    ], spacing=4)
    layers = [
        ui.Container(width=220, height=220, border_radius=110, bgcolor="#14FFFFFF", right=-70, top=-90),
        ui.Container(width=140, height=140, border_radius=70, bgcolor="#10FFFFFF", left=-40, bottom=-70),
        ui.Container(content, padding=20),
    ]
    return ui.Container(ui.Stack(layers), border_radius=26, gradient=ui.gradient(),
                        clip_behavior=ui.ClipBehavior.ANTI_ALIAS,
                        shadow=ui.BoxShadow(blur_radius=30, spread_radius=-8, offset=ui.Offset(0, 14),
                                            color="#55000000"))


def home(request):
    seed()
    items = list(Transaction.objects.all())
    income = sum(t.amount for t in items if t.amount > 0)
    expense = -sum(t.amount for t in items if t.amount < 0)
    days, spent = last_days()

    def action(icon, label, target=None):
        return ui.Pressable(ui.Column([
            ui.Container(ui.Icon(ui.icon(icon), size=24), width=56, height=56, border_radius=20,
                         alignment=ui.Alignment.CENTER, bgcolor=ui.Colors.SURFACE),
            ui.Text(label, size=12.5, weight=ui.FontWeight.W_600),
        ], spacing=6, horizontal_alignment=ui.CrossAxisAlignment.CENTER),
            (lambda e: request.navigate(target)) if target else (lambda e: request.toast(_("Coming soon"))),
            expand=1)

    chart = ui.Surface(ui.Column([
        ui.Row([ui.Column([ui.Text(_("Spent this week"), size=13, color=ui.Colors.ON_SURFACE_VARIANT),
                           ui.Text(money(sum(spent)), size=22, weight=ui.FontWeight.W_800)], spacing=0, expand=True),
                ui.Tag(_("7 days"))]),
        ui.LineChart(spent, labels=[f"{d:%a}"[:2] for d in days], height=150,
                     format=lambda v: f"{CURRENCY}{v:.0f}"),
    ], spacing=10))
    recent = ui.Surface(ui.Column([transaction_row(t) for t in items[:5]], spacing=0),
                        padding=ui.Padding.symmetric(horizontal=12, vertical=4))
    name = request.user.username if request.user.is_authenticated else _("friend")
    return Screen(appbar=False, tabs=TABS, fab=ui.FloatingActionButton(
        icon=ui.icon("add"), on_click=lambda e: request.navigate("add")), body=ui.Stagger([
            ui.Header(_("Hello, {name}", name=name), _("Welcome back"), leading=ui.Avatar(name, size=46),
                      trailing=[ui.IconAction("notifications", badge=2)]),
            balance_card(sum(t.amount for t in items), income, expense),
            ui.Row([action("arrow_upward", _("Send")), action("arrow_downward", _("Receive")),
                    action("add_card", _("Add"), "add"), action("bar_chart", _("Stats"), "stats")]),
            chart,
            ui.Section(_("Recent"), _("See all"), lambda e: request.navigate("transactions")),
            recent,
        ], step=0.05))


def stats(request):
    items = list(Transaction.objects.all())
    by_cat = {}
    for t in items:
        if t.amount < 0:
            by_cat[t.category] = by_cat.get(t.category, 0) + -t.amount
    parts = sorted(((_(k), v) for k, v in by_cat.items()), key=lambda kv: -kv[1])[:5]
    total = sum(by_cat.values())
    days, spent = last_days()
    budgets = []
    for b in Budget.objects.all():
        used = by_cat.get(b.category, 0)
        icon, color = CATEGORIES.get(b.category, CATEGORIES["Other"])
        budgets.append(ui.Row([ui.IconBadge(icon, color, size=38),
                               ui.Container(ui.Progress(min(1, used / b.limit) if b.limit else 0, _(b.category),
                                                        color="#DC2626" if used > b.limit else color,
                                                        caption=f"{money(used)} / {money(b.limit)}"), expand=True)],
                              spacing=12))
    return Screen(title=_("Statistics"), subtitle=_("This week"), tabs=TABS, body=ui.Stagger([
        ui.Surface(ui.Donut(parts, center=money(total), caption=_("spent"), size=150)) if parts else
        ui.Empty(_("Spend something to see where your money goes."), "pie_chart", title=_("No spending yet")),
        ui.Row([ui.StatCard(_("Income"), money(sum(t.amount for t in items if t.amount > 0)), "+12%",
                            "south_west", "#16A34A"),
                ui.StatCard(_("Spent"), money(total), "-4%", "north_east", "#F97316")], spacing=12),
        ui.Section(_("By day")),
        ui.Surface(ui.BarChart(spent, labels=[f"{d:%a}"[:2] for d in days], height=170)),
        ui.Section(_("Budgets")),
        ui.Surface(ui.Column(budgets, spacing=18)),
    ], step=0.05))


def transactions(request):
    items = list(Transaction.objects.all())
    groups, rows = {}, []
    for t in items:
        groups.setdefault(t.date.date(), []).append(t)
    for day, ts in groups.items():
        label = _("Today") if day == dt.date.today() else f"{day:%d %B}"
        rows.append(ui.Section(label))
        rows.append(ui.Surface(ui.Column([transaction_row(t) for t in ts], spacing=0),
                               padding=ui.Padding.symmetric(horizontal=12, vertical=4)))
    return Screen(title=_("Transactions"), body=ui.Stagger(rows, step=0.04))


def add(request):
    state = {"kind": request.query.get("kind", "expense"), "category": request.query.get("cat", "Food")}
    amount = ui.TextField(label=_("Amount"), prefix=ui.Text(CURRENCY), keyboard_type=ui.KeyboardType.NUMBER,
                          text_size=26, autofocus=True)
    title = ui.TextField(label=_("What was it?"))

    def switch(**changes):
        state.update(changes)
        request.refresh(kind=state["kind"], cat=state["category"])   # the choice lives in the screen's URL

    def save(e):
        try:
            value = float((amount.value or "").replace(",", "."))
        except ValueError:
            amount.error = _("Enter a number.")
            amount.update()
            return
        if value <= 0:
            amount.error = _("Must be more than zero.")
            amount.update()
            return
        Transaction.objects.create(title=(title.value or "").strip() or _(state["category"]),
                                   amount=value if state["kind"] == "income" else -value, category=state["category"])
        request.toast(_("Saved"))
        request.back(refresh=True)

    cats = [c for c in CATEGORIES if (c == "Salary") == (state["kind"] == "income") or c == "Other"]
    tiles = []
    for c in cats:
        icon, color = CATEGORIES[c]
        on = c == state["category"]
        tiles.append(ui.Pressable(ui.Container(ui.Column([
            ui.IconBadge(icon, color, size=42, filled=on),
            ui.Text(_(c), size=12, weight=ui.FontWeight.W_700 if on else ui.FontWeight.W_500),
        ], spacing=6, horizontal_alignment=ui.CrossAxisAlignment.CENTER), padding=8, border_radius=18,
            border=ui.Border.all(2, color) if on else ui.Border.all(2, ui.Colors.TRANSPARENT)),
            lambda e, c=c: switch(category=c), scale=0.92))
    return Screen(title=_("New transaction"), body=ui.Stagger([
        ui.Segmented([("expense", _("Expense"), "north_east"), ("income", _("Income"), "south_west")],
                     state["kind"], lambda v: switch(kind=v, category="Salary" if v == "income" else "Food")),
        amount,
        title,
        ui.Section(_("Category")),
        ui.Grid(tiles, columns=4, spacing=8),
        ui.Button(_("Save"), save, icon="check", expand=True),
    ], step=0.04))


def wallet_settings(request):
    def reset(e):
        Transaction.objects.all().delete()
        request.toast(_("All transactions deleted"))
        request.refresh()

    return Screen(title=_("Settings"), tabs=TABS, body=ui.Stagger([
        ui.SettingsGroup([ui.Container(ui.ThemeModeSwitch(request), padding=10),
                          ui.Container(ui.LanguageSwitch(request), padding=ui.Padding.only(left=10, right=10,
                                                                                           bottom=10))],
                         _("Appearance")),
        ui.SettingsGroup([
            ui.SettingsItem(_("Currency"), "currency_exchange", value=CURRENCY),
            ui.SettingsItem(_("Monthly report"), "mail", switch=True),
            ui.SettingsItem(_("App version"), "info", value=settings.VERSION),
        ], _("Wallet")),
        ui.SettingsGroup([ui.SettingsItem(_("Delete all transactions"), "delete_forever", on_click=reset,
                                          danger=True)]),
    ]))
