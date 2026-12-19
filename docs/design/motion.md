# Motion

Good apps move: things fade in, cards react to your finger, lists wait with a shimmer instead of a blank screen. In Mobix most of it happens by itself, and the rest is one wrapper.

## Screens

Opening a screen plays the theme's transition: `slide` (clean), `zoom` (soft), `fade` (glass), Android's predictive back (material). The phone preview plays the same one. Going back reverses it; the screen underneath is exactly as you left it. Change it with `TRANSITION` in settings.

Switching tabs, `request.refresh()` and hot reload redraw the screen **in place**: nothing slides, nothing flickers.

## Entrance animations

```python
return Screen(title="Shop", body=ui.Stagger([header, search, banner, grid], step=0.05))
```

`ui.Stagger` wraps each control in `ui.Appear`: it starts transparent and slightly lower, then fades and rises into place, each one a little after the one before. Use `ui.Appear` alone for one control:

```python
ui.Appear(card, delay=0.2, direction="up")      # "up", "down", "left", "right", "none"; scale=0.96 also grows it
```

They play when a screen **opens**, not when it's refreshed: tapping "add to cart" doesn't make the list dance again. `MOTION = False` in settings turns them off.

## Press feedback

```python
ui.Pressable(anything, on_click=open_it)     # shrinks to 97 % while the finger is down
```

`ui.Surface(on_click=...)`, `ui.Button`, `ui.ListItem(on_click=...)` and the chips already do this.

## Loading: skeletons

```python
ui.Skeleton(width=120, height=16)
ui.SkeletonList(rows=4)        # rows with a circle and two lines
ui.SkeletonCard(height=180)    # a picture and two lines
```

`ui.Deferred` shows a skeleton, runs your loading function off the UI thread, then fades to the result:

```python
def feed(request):
    return Screen(title="News", body=[
        ui.Deferred(request, load=lambda: http.Client().get("https://example.com/news").json(),
                    build=lambda items: ui.Column([ui.ListItem(i["title"]) for i in items]),
                    placeholder=ui.SkeletonList(4)),
    ])
```

## Hero

The same picture on two screens flies from one to the other when you open the second:

```python
# list
ui.ListItem(p.name, leading=ui.Hero(f"product-{p.pk}", ui.Cover("smartphone", height=52)), on_click=...)
# detail
ui.Hero(f"product-{p.pk}", ui.Cover("smartphone", height=260))
```

It flies on the phone and in `mobix runserver --no-frame`; in the phone-shaped preview frame the screen slides instead.
