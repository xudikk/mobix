"""Every Mobix component on six screens. Run it: python manage.py runserver

Each screen is one group from the documentation (docs/design/components.md).
Change THEME in gallery/settings.py and save to see them all in another look.
"""

from mobix import Screen, Tab, ui

TABS = [
    Tab("Cards", "/", "dashboard"),
    Tab("Input", "/input", "touch_app"),
    Tab("Charts", "/charts", "insights"),
    Tab("Pages", "/pages", "person"),
]


def cards(request):
    return Screen(appbar=False, tabs=TABS, body=ui.Stagger([
        ui.Header("Components", "Mobix gallery", trailing=[ui.IconAction("notifications", badge=3)]),
        ui.Promo("Promo", "A wide gradient card with a button", "Action", icon="bolt"),
        ui.Row([ui.StatCard("StatCard", "$4,210", "+3.2%", "account_balance_wallet"),
                ui.StatCard("Visitors", "1,284", "-1.4%", "group", color="#0EA5E9")], spacing=12),
        ui.Section("Section", "See all", lambda e: request.toast("See all")),
        ui.ListItem("ListItem", "Icon, title, subtitle, trailing", icon="star", trailing="$12"),
        ui.ListItem("Pressable row", "on_click shows an arrow", icon="touch_app", color="#10B981",
                    on_click=lambda e: request.toast("Tapped")),
        ui.Grid([ui.Surface(ui.Column([ui.Cover("smartphone", seed="a", height=80, radius=12),
                                       ui.Text("Cover", weight=ui.FontWeight.W_600), ui.Rating(4.8)], spacing=6),
                            padding=10),
                 ui.Surface(ui.Column([ui.Cover("headphones", colors=["#F97316", "#E11D48"], height=80, radius=12,
                                                label="-20%"),
                                       ui.Text("Grid", weight=ui.FontWeight.W_600), ui.Rating(4.5, 120)], spacing=6),
                            padding=10)]),
        ui.Row([ui.Avatar("Ali Valiyev"), ui.Avatar("Mobix", ring=True), ui.Tag("Tag"), ui.Tag("Solid", solid=True),
                ui.IconBadge("bolt", "#F59E0B")], spacing=10, wrap=True),
    ], step=0.04))


def inputs(request):
    choice = request.query.get("c", "day")
    return Screen(title="Input", subtitle="Buttons, search, chips", tabs=TABS, body=ui.Stagger([
        ui.SearchField("SearchField"),
        ui.ChipBar([("all", "All"), ("new", "New"), ("sale", "Sale"), ("top", "Top rated")], "new",
                   lambda v: request.toast(f"ChipBar: {v}")),
        ui.Segmented([("day", "Day"), ("week", "Week"), ("month", "Month")], choice,
                     lambda v: request.refresh(c=v)),
        ui.Button("Button (primary)", lambda e: request.toast("primary"), icon="rocket_launch", expand=True),
        ui.Row([ui.Button("Tonal", lambda e: None, variant="tonal", expand=1),
                ui.Button("Outline", lambda e: None, variant="outline", expand=1)], spacing=10),
        ui.Row([ui.Text("Stepper", expand=True, weight=ui.FontWeight.W_600), ui.Stepper(2, minimum=1)]),
        ui.Progress(0.64, "Progress", caption="64%"),
        ui.Row([ui.IconAction("search"), ui.IconAction("shopping_bag", badge=2), ui.IconAction("favorite")],
               spacing=10),
        ui.Surface(ui.Column([ui.Text("Skeleton", weight=ui.FontWeight.W_600), ui.SkeletonList(2)], spacing=12)),
    ], step=0.04))


def charts(request):
    return Screen(title="Charts", subtitle="Drawn by Flutter's canvas", tabs=TABS, body=ui.Stagger([
        ui.Surface(ui.Column([ui.Text("LineChart", weight=ui.FontWeight.W_600),
                              ui.LineChart([12, 18, 15, 24, 30, 27, 35], labels=list("MTWTFSS"), height=150)],
                             spacing=8)),
        ui.Surface(ui.Column([ui.Text("BarChart", weight=ui.FontWeight.W_600),
                              ui.BarChart([4, 7, 3, 9, 6, 8], labels=["J", "F", "M", "A", "M", "J"], height=140)],
                             spacing=8)),
        ui.Surface(ui.Donut([("Food", 420), ("Rent", 900), ("Fun", 160), ("Other", 120)], center="$1.6k",
                            caption="Donut", size=130)),
        ui.Surface(ui.Row([ui.Column([ui.Text("Sparkline", weight=ui.FontWeight.W_600),
                                      ui.Text("+8.4%", color="#16A34A")], spacing=2),
                           ui.Container(ui.Sparkline([3, 5, 4, 8, 7, 9, 12]), expand=True)], spacing=16)),
    ], step=0.05))


def pages(request):
    return Screen(title="Pages", tabs=TABS, body=ui.Stagger([
        ui.ProfileHeader("Aziza Karimova", "ProfileHeader", stats=[("Posts", 48), ("Followers", "2.1k"),
                                                                   ("Following", 180)]),
        ui.SettingsGroup([ui.Container(ui.ThemeModeSwitch(request), padding=10),
                          ui.Container(ui.ThemePicker(request), padding=12)], "ThemeModeSwitch, ThemePicker"),
        ui.SettingsGroup([
            ui.SettingsItem("SettingsItem", "tune", value="Value", on_click=lambda e: None),
            ui.SettingsItem("With a switch", "notifications", switch=True),
            ui.SettingsItem("Danger", "delete", danger=True, on_click=lambda e: None),
        ], "SettingsGroup"),
        ui.Empty("An illustrated empty state with a button.", "inbox", title="Empty", action="Action",
                 on_action=lambda e: request.toast("Empty")),
    ], step=0.04))
