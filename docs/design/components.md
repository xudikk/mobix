# Components

Every component is a plain Python function or class in `mobix.ui`. They follow the theme (colours, corners, shadows, light/dark) and mix with every Flutter widget (`ui.Text`, `ui.Row`, `ui.Container`…). Icons can be given by **name**: `icon="star"` is the Material icon *star* in the theme's style.

All of them are on four screens in the [gallery example](https://github.com/xudikk/mobix/tree/main/examples/gallery): `cd examples/gallery && python manage.py runserver`.

<div class="grid" markdown>
![Cards](../img/gallery-home.png){ width="24%" }
![Input](../img/gallery-input.png){ width="24%" }
![Charts](../img/gallery-charts.png){ width="24%" }
![Pages](../img/gallery-pages.png){ width="24%" }
</div>

## Layout

### Surface
The theme's card: white with a hairline in `clean`, frosted glass in `glass`. `on_click` makes it pressable (it shrinks a little under the finger).
```python
ui.Surface(ui.Text("Hello"), padding=16, on_click=open_it, glow=False, tint=None)
```

### Header
A big title for screens without an app bar (`Screen(appbar=False)`), with buttons on the right.
```python
ui.Header("Discover", "Good evening", trailing=[ui.IconAction("notifications", badge=2)])
```

### Section
A heading above a group, with an optional link.
```python
ui.Section("Popular", "See all", lambda e: request.navigate("catalog"))
```

### Grid and HorizontalList
```python
ui.Grid([card1, card2, card3, card4], columns=2, spacing=12)
ui.HorizontalList([story1, story2, story3], spacing=14)      # scrolls sideways
```

## Content

### ListItem
A modern row: icon in a soft square (or any `leading`), title, subtitle and something on the right. With `on_click` and no `trailing`, an arrow is shown.
```python
ui.ListItem("Coffee", "Food · 09:30", icon="restaurant", color="#F97316", trailing="-$4.50")
ui.ListItem("Aziza", "See you tomorrow", leading=ui.Avatar("Aziza Karimova"), on_click=open_chat, card=False)
```

### StatCard
```python
ui.StatCard("Balance", "$4,210", "+3.2%", icon="account_balance_wallet")
```

### Promo and Carousel
```python
ui.Carousel([
    ui.Promo("Summer sale", "Up to 30% off audio", "Shop now", icon="headphones", on_action=go),
    ui.Promo("Free delivery", "On orders over $50", colors=["#10B981", "#0D9488"]),
], height=170, auto_play=5)
```

### Cover
A picture for a card. With `image=` it shows the photo; without, a gradient with a big soft icon, so the app looks designed before you have photos. `seed=` keeps the same colours for the same text.
```python
ui.Cover("smartphone", seed=product.name, height=140, label="-15%")
ui.Cover(image="https://example.com/p.jpg", height=200)
```

### Avatar, Tag, IconBadge, Rating, Progress, Heading
```python
ui.Avatar("Ali Valiyev", size=44, ring=True)       # initials on a gradient, or image=...
ui.Tag("New")                                      # ui.Tag("Sold out", "#DC2626"), solid=True
ui.IconBadge("bolt", "#F59E0B")
ui.Rating(4.8, count=120)
ui.Progress(0.64, "Food", caption="$192 / $300")
ui.Heading("Pixel Lite", size=26)
```

## Input

### Button
```python
ui.Button("Checkout", checkout, icon="lock", expand=True)          # primary: the accent gradient
ui.Button("Later", later, variant="tonal")                         # "tonal", "outline", "ghost"
ui.Button("Sold out", disabled=True)
```

### SearchField, ChipBar, Segmented
```python
ui.SearchField("Search products", on_submit=lambda e: request.refresh(q=e.control.value))
ui.ChipBar([("", "All"), ("1", "Phones"), ("2", "Laptops")], selected, lambda v: request.refresh(cat=v))
ui.Segmented([("day", "Day"), ("week", "Week"), ("month", "Month")], value, lambda v: request.refresh(p=v))
```

### Stepper and IconAction
```python
qty = ui.Stepper(1, minimum=1, maximum=10)        # read qty.value; on_change=... hears every change
ui.IconAction("shopping_bag", open_cart, badge=3)
```

## Charts

Drawn with Flutter's canvas: no extra packages in the APK, they fill the width they get and follow the theme.
```python
ui.LineChart([12, 18, 15, 24, 30, 27, 35], labels=list("MTWTFSS"), height=160)
ui.BarChart([4, 7, 3, 9], labels=["Q1", "Q2", "Q3", "Q4"])      # the highest bar is highlighted
ui.Donut([("Food", 420), ("Rent", 900), ("Fun", 160)], center="$1,480", caption="spent")
ui.Sparkline([3, 5, 4, 8, 7, 9])
```

## Pages

### Profile
```python
ui.ProfileHeader("Aziza Karimova", "Designer", stats=[("Posts", 48), ("Followers", "2.1k")])
```

### Settings
```python
ui.SettingsGroup([
    ui.SettingsItem("Notifications", "notifications", switch=True, on_switch=save_flag),
    ui.SettingsItem("Language", "translate", value="O'zbekcha", on_click=pick_language),
    ui.SettingsItem("Log out", "logout", on_click=logout, danger=True),
], "Account")

ui.ThemeModeSwitch(request)     # Light | Dark | Auto
ui.LanguageSwitch(request)      # English | O'zbekcha | Русский (settings.LANGUAGES)
ui.ThemePicker(request)         # clean | material | soft | glass, live
```

### Empty
An illustrated empty state with an optional button.
```python
ui.Empty("Add something you like and it will wait here.", "shopping_bag",
         title="Your cart is empty", action="Start shopping", on_action=go_shopping)
```

## Bottom tabs

```python
TABS = [Tab("Home", "/", "home"), Tab("Cart", "/cart/", "shopping_bag"), Tab("Profile", "/profile/", "person")]
return Screen(title="Home", tabs=TABS, body=[...])
```

The active tab grows into a pill with its label; the bar is kept between tab switches, so the pill slides. Set `NAV_STYLE = "material"` for Flutter's NavigationBar.
