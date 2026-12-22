"""The phone's camera, files, location, notifications, web pages and video, each in a few lines.

In the preview window a file dialog stands in for the camera and settings.PREVIEW_LOCATION for the position;
`python manage.py runserver --phone` (or --usb) uses the real ones.
"""

from datetime import timedelta

from mobix import Screen, ui

from .models import Place


def home(request):
    def add_photo(photo):
        print(f"photo {photo.name} {photo.size}")
        spot = Place.objects.create(title=f"Place {Place.objects.count() + 1}", photo=photo.save("photos"))
        request.get_location(lambda here: located(spot, here), on_error=lambda e: request.refresh())

    def located(spot, here):
        print(f"location {here.latitude:.4f} {here.longitude:.4f}")
        spot.latitude, spot.longitude = here.latitude, here.longitude
        spot.save()
        request.refresh()

    def here(e):
        request.get_location(lambda at: located(Place(title=f"Place {Place.objects.count() + 1}"), at))

    def picked(f):
        print(f"file {f.name} {len(f.read())}")
        request.toast(f"{f.name}: {f.size} bytes")

    def remind(e):
        request.notify("Time to go out", "Add a new place today", at=timedelta(seconds=10), id=1, route="/reminder")
        request.toast("A notification comes in 10 seconds")

    return Screen(
        title="Places",
        body=[
            ui.Grid([
                ui.FilledButton("Take a photo", icon=ui.icon("photo_camera"),
                                on_click=lambda e: request.take_photo(add_photo)),
                ui.FilledTonalButton("I am here", icon=ui.icon("place"), on_click=here),
                ui.OutlinedButton("Choose a photo", on_click=lambda e: request.pick_image(add_photo)),
                ui.OutlinedButton("Choose a file", on_click=lambda e: request.pick_file(picked)),
                ui.OutlinedButton("Remind me", on_click=remind),
                ui.OutlinedButton("Web page", on_click=lambda e: request.navigate("web")),
                ui.OutlinedButton("Video", on_click=lambda e: request.navigate("video")),
            ], columns=2),
            ui.Section("My places"),
            *[ui.ListItem(p.title, position(p), leading=picture(p, 48),
                          on_click=lambda e, pk=p.pk: request.navigate("place", pk=pk)) for p in Place.objects.all()],
        ] + ([] if Place.objects.exists() else [ui.Muted("Take a photo or tap I am here.")]),
    )


def position(p):
    return f"{p.latitude:.4f}, {p.longitude:.4f}" if p.latitude is not None else "Position unknown"


def picture(p, size):
    if not p.photo:
        return ui.IconBadge("place")
    return ui.Image(src=p.photo, width=size, height=size, fit=ui.BoxFit.COVER, border_radius=10)


def place(request, pk):
    p = Place.objects.get(pk=pk)

    def delete(e):
        p.delete()
        request.back(refresh=True)

    body = [ui.Text(position(p))]
    if p.photo:
        body.insert(0, ui.Image(src=p.photo, height=320, fit=ui.BoxFit.COVER, border_radius=16))
    if p.latitude is not None:
        body.append(ui.FilledButton("Open in maps", on_click=lambda e: request.open_url(
            f"geo:{p.latitude},{p.longitude}?q={p.latitude},{p.longitude}")))
    return Screen(title=p.title, body=[*body, ui.TextButton("Delete", on_click=delete)])


def reminder(request):
    """Opened by a tap on the notification."""
    print("reminder opened")
    return Screen(title="Reminder", body=[ui.Text("Where have you been today?"),
                                          ui.FilledButton("My places", on_click=lambda e: request.navigate("/", replace=True))])


def web(request):
    page = ui.WebView(
        "https://example.com/", expand=True, allowed_hosts=["example.com", "iana.org"],
        on_load=lambda e: print(f"web loaded {e.data}"),
        on_blocked=lambda e: request.toast(f"Not opened: {e.data}"),
        on_error=lambda e: print(f"web error {e.data}"))
    return Screen(title="Web page", body=[page], scroll=False, padding=0,
                  actions=[ui.IconButton(ui.Icons.ARROW_BACK, on_click=lambda e: page.go_back()),
                           ui.IconButton(ui.Icons.REFRESH, on_click=lambda e: page.reload())])


def video(request):
    clip = ui.Video("clip.mp4", border_radius=16,
                    on_load=lambda e: print(f"video ready {e.data}"),
                    on_change=lambda e: print(f"video playing {e.data}"),
                    on_end=lambda e: print("video end"),
                    on_error=lambda e: print(f"video error {e.data}"))
    return Screen(title="Video", body=[
        clip,
        ui.Row([ui.FilledButton("Play", on_click=lambda e: clip.play()),
                ui.OutlinedButton("Pause", on_click=lambda e: clip.pause()),
                ui.OutlinedButton("Start over", on_click=lambda e: clip.seek(0))]),
        ui.Muted("assets/clip.mp4. An https address of an .mp4 or .m3u8 works the same."),
    ])
