import datetime as dt

import pytest

from mobix import db


@pytest.fixture
def models(memory_db):
    db.registry.clear()

    class Folder(db.Model):
        name = db.CharField(max_length=50, unique=True)

    class Task(db.Model):
        title = db.CharField(max_length=100)
        done = db.BooleanField()
        priority = db.IntegerField(default=1)
        tags = db.JSONField(null=True)
        created = db.DateTimeField(auto_now_add=True)
        folder = db.ForeignKey(Folder, null=True)

        class Meta:
            ordering = ["-priority"]

    db.migrate()
    return Folder, Task


def test_create_get_update_delete(models):
    Folder, Task = models
    t = Task.objects.create(title="Write docs", priority=3, tags=["a", "b"])
    assert t.pk == 1
    assert isinstance(t.created, dt.datetime)
    got = Task.objects.get(pk=1)
    assert got.title == "Write docs" and got.done is False and got.tags == ["a", "b"]
    got.done = True
    got.save()
    assert Task.objects.get(pk=1).done is True
    got.delete()
    assert Task.objects.count() == 0
    with pytest.raises(Task.DoesNotExist):
        Task.objects.get(pk=1)


def test_filters_ordering_slicing(models):
    _, Task = models
    for i in range(1, 6):
        Task.objects.create(title=f"Task {i}", priority=i, done=i % 2 == 0)
    assert [t.priority for t in Task.objects.all()] == [5, 4, 3, 2, 1]  # Meta.ordering
    assert [t.priority for t in Task.objects.order_by("priority")[:2]] == [1, 2]
    assert Task.objects.filter(done=True).count() == 2
    assert Task.objects.filter(priority__gte=4).count() == 2
    assert Task.objects.filter(title__icontains="TASK 3").first().priority == 3
    assert Task.objects.filter(priority__in=[1, 5]).count() == 2
    assert Task.objects.exclude(done=True).count() == 3
    assert Task.objects.filter(done=False).update(priority=0) == 3
    assert Task.objects.filter(priority=0).count() == 3
    assert Task.objects.filter(done=True).delete() == 2
    assert Task.objects.order_by("pk")[1].title == "Task 3"


def test_foreign_key_and_get_or_create(models):
    Folder, Task = models
    work, created = Folder.objects.get_or_create(name="Work")
    assert created
    again, created = Folder.objects.get_or_create(name="Work")
    assert not created and again == work
    t = Task.objects.create(title="Ship it", folder=work)
    fresh = Task.objects.get(pk=t.pk)
    assert fresh.folder_id == work.pk
    assert fresh.folder.name == "Work"
    assert Task.objects.filter(folder=work).count() == 1
    work.delete()  # ON DELETE CASCADE
    assert Task.objects.count() == 0


def test_auto_migration_adds_columns(memory_db):
    db.registry.clear()

    class Item(db.Model):
        name = db.CharField()

    db.migrate()
    Item.objects.create(name="old")
    db.registry.clear()

    class Item(db.Model):  # noqa: F811  (same table, one more field)
        name = db.CharField()
        price = db.FloatField(default=0.0)
        note = db.TextField(null=True)

    changes = db.migrate()
    assert "Added column item.price" in changes and "Added column item.note" in changes
    assert Item.objects.get(name="old").price == 0.0


def test_validation(models):
    _, Task = models
    with pytest.raises(TypeError):
        Task(nope=1)
    with pytest.raises(ValueError):
        Task.objects.create(title="x" * 101)
    with pytest.raises(ValueError):
        Task.objects.filter(title__regex="x")


def test_threads_share_the_connection_safely(memory_db):
    """Background work and the UI thread use one connection: rows must never come back as None."""
    import threading

    from mobix import storage

    storage._reset_cache()
    storage.set("me", {"id": "x"})
    errors = []

    def reader():
        try:
            for _ in range(3000):
                assert storage.get("me") == {"id": "x"}
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    def writer():
        for i in range(3000):
            storage.set(f"k{i % 50}", i)

    threads = [threading.Thread(target=reader) for _ in range(3)] + [threading.Thread(target=writer)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors, errors[:3]
    storage._reset_cache()
