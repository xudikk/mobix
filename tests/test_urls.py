import pytest

from mobix.urls import NoReverseMatch, Resolver404, Router, path


def view(request, **kw):
    return kw


router = Router([
    path("/", view, name="home"),
    path("/notes/<int:pk>", view, name="note"),
    path("/u/<slug:name>/files/<path:rest>", view, name="files"),
])


def test_resolve():
    m = router.resolve("/notes/42?tab=edit")
    assert m.route.name == "note" and m.params == {"pk": 42} and m.query == {"tab": "edit"}
    assert router.resolve("/notes/42/").params == {"pk": 42}
    assert router.resolve("/u/ali-1/files/a/b.txt").params == {"name": "ali-1", "rest": "a/b.txt"}
    with pytest.raises(Resolver404):
        router.resolve("/notes/abc")


def test_reverse():
    assert router.reverse("home") == "/"
    assert router.reverse("note", pk=7) == "/notes/7"
    assert router.reverse("note", pk=7, tab="x") == "/notes/7?tab=x"
    assert router.to_url("/about") == "/about"
    with pytest.raises(NoReverseMatch):
        router.reverse("note")
    with pytest.raises(NoReverseMatch):
        router.reverse("missing")


def test_duplicate_names():
    with pytest.raises(ValueError):
        Router([path("/a", view, name="x"), path("/b", view, name="x")])
