"""ORM benchmark: python benchmarks/orm_bench.py 2000  (INDEX=1 adds an index on price)."""
import os, sys, time, tempfile
from mobix import db

path = os.path.join(tempfile.mkdtemp(), "bench.sqlite3")
db.connection.use(path)
db.registry.clear()
IDX = bool(os.environ.get("INDEX"))

class Folder(db.Model):
    name = db.CharField(max_length=50)

class Item(db.Model):
    title = db.CharField(max_length=100)
    price = db.FloatField(default=0, **({"db_index": True} if IDX else {}))
    done = db.BooleanField()
    folder = db.ForeignKey(Folder, null=True)

db.migrate()
N = int(sys.argv[1]) if len(sys.argv) > 1 else 2000
folders = [Folder.objects.create(name=f"F{i}") for i in range(20)]
res = {}

def t(label, fn, reps=3):
    best = 1e9
    for _ in range(reps):
        s = time.perf_counter(); fn(); best = min(best, time.perf_counter() - s)
    res[label] = best * 1000
    print(f"{label:<42} {best*1000:9.1f} ms", flush=True)

def reset():
    Item.objects.all().delete()

def one_by_one():
    reset(); [Item.objects.create(title=f"Item {i}", price=i, folder=folders[i % 20]) for i in range(N)]
t(f"write {N} rows, one save() each", one_by_one, reps=1)
if hasattr(db, "atomic"):
    def tx():
        reset()
        with db.atomic():
            for i in range(N):
                Item.objects.create(title=f"Item {i}", price=i, folder=folders[i % 20])
    t(f"write {N} rows inside db.atomic()", tx, reps=1)
if hasattr(Item.objects, "bulk_create"):
    def bulk():
        reset(); Item.objects.bulk_create([Item(title=f"Item {i}", price=i, folder=folders[i % 20]) for i in range(N)])
    t(f"write {N} rows with bulk_create()", bulk, reps=1)
one_by_one()  # read tests always on exactly N rows
assert Item.objects.count() == N
t(f"read all {N} rows", lambda: list(Item.objects.all()))
t("filter + order_by, 200 queries", lambda: [list(Item.objects.filter(price__gt=N - 50).order_by("-price")) for _ in range(200)])
t("first() with a filter, 2000 queries", lambda: [Item.objects.filter(pk__gte=1).first() for _ in range(2000)])
t(f"item.folder on {N} rows (N+1 queries)", lambda: [it.folder.name for it in Item.objects.all()])
if hasattr(Item.objects, "select_related"):
    t(f"item.folder on {N} rows, select_related", lambda: [it.folder.name for it in Item.objects.select_related("folder")])
t("exists(), 2000 queries", lambda: [Item.objects.filter(done=False).exists() for _ in range(2000)])
