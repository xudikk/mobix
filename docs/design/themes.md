# Themes

One line in `settings.py` sets the look of the whole app: colours, fonts, corner radii, shadows, the bottom tab bar and how screens open.

```python title="mysite/settings.py"
THEME = "clean"          # "clean" (default), "material", "soft" or "glass"
THEME_COLOR = "indigo"   # a colour name below, or any hex like "#0ea5e9"
THEME_MODE = "system"    # "light", "dark" or "system"
```

![The shop template in clean, material, soft and glass](../themes.png)

| Theme | Colours and shapes | Font | Tab bar | Screens open with |
|---|---|---|---|---|
| `clean` | light grey page, white cards with a hairline border, 18 px corners | Inter | pill, full width | slide |
| `material` | Material 3 from `THEME_COLOR`, as Flutter draws it | Roboto (the phone's) | Material NavigationBar | Android's predictive back |
| `soft` | pastel gradient page, round 26 px cards, soft coloured shadows | Inter, Manrope headings | floating pill | zoom |
| `glass` | deep gradient page, frosted see-through cards, a light accent glow | Inter, Manrope headings | floating pill | fade |

`glass` is the boldest. Its glow is kept subtle on purpose: some people love neon, others want calm screens, so the default (`clean`) stays quiet and `glass` is one line away.

## Colours

`THEME_COLOR` is the accent: primary buttons, the active tab, chart lines, focus rings. Names: `indigo`, `violet`, `purple`, `blue`, `sky`, `cyan`, `teal`, `green`, `emerald`, `lime`, `amber`, `orange`, `red`, `rose`, `pink`, `slate`, `black`. Each name has a second colour for gradients (indigo → violet, teal → green…). A hex works too; Mobix picks the second colour by turning the hue a little.

## Light and dark

Every theme has both. `THEME_MODE = "system"` follows the phone. Let users choose with one line:

```python
ui.ThemeModeSwitch(request)     # Light | Dark | Auto, remembered on the phone
```

![Settings with the theme switches](../phone-settings.png){ width="300" }

## Fonts

Inter and Manrope are bundled with Mobix (SIL Open Font License; free for commercial apps). The theme's fonts are copied into your project's `assets/fonts/` and go into the APK. Both have Latin and Cyrillic letters, so Uzbek and Russian look right.

```python
FONT = "Manrope"        # use Manrope everywhere
FONT = "system"         # the phone's own font
FONT = "Poppins"        # your own: put assets/fonts/Poppins.ttf (or .otf) in the project
```

A variable font (one file with every weight) gives real bold and light weights.

## Transitions and the tab bar

```python
TRANSITION = "fade"     # "slide", "fade", "zoom", "material" or "none"
NAV_STYLE = "material"  # "pill" (Mobix's animated bar) or "material" (Flutter's NavigationBar)
MOTION = False          # turn the entrance animations (ui.Appear, ui.Stagger) off
```

## Trying themes live

While you design, put `ui.ThemePicker(request)` on a settings screen: it switches between the four themes at once, with no restart. In code: `from mobix import theme; theme.use("glass"); request.app.apply_theme()`.

## Using the theme in your own widgets

```python
from mobix import theme

th = theme.current()        # th.accent, th.accent2, th.radius, th.font...
t = theme.tokens()          # this mode's colours: t.bg, t.card, t.text, t.muted, t.line...
theme.is_dark()             # True in dark mode
theme.alpha(th.accent, 0.15)   # the accent at 15 %
ui.gradient()               # the accent gradient, for ui.Container(gradient=...)
```
