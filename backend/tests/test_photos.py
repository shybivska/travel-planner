import io

import pytest
from PIL import Image

from app import config
from app.models import ActivityPhoto
from app.services import photos

from tests.test_roles import auth, create, decide, make_trip, tour_body, world  # noqa: F401


def picture(kind="JPEG", size=(40, 30), **options) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, "teal").save(out, kind, **options)
    return out.getvalue()


def files() -> list[str]:
    folder = config.UPLOAD_DIR
    return sorted(p.name for p in folder.iterdir()) if folder.exists() else []


def upload(client, world, tour, data=None, who="guide", media="image/jpeg"):
    return client.post(
        f"/api/guide/tours/{tour['id']}/photos",
        content=picture() if data is None else data,
        headers=auth(world[who]) | {"Content-Type": media},
    )


def add(client, world, tour, **options) -> int:
    response = upload(client, world, tour, **options)
    assert response.status_code == 201, response.text
    return response.json()["photo_ids"][-1]


def see(client, world, photo_id, who) -> int:
    return client.get(f"/api/photos/{photo_id}", headers=auth(world[who])).status_code


@pytest.mark.parametrize(
    "kind,extension", [("JPEG", ".jpg"), ("PNG", ".png"), ("WEBP", ".webp")]
)
def test_type_comes_from_content(client, world, kind, extension):
    tour = create(client, world)
    # заголовок і назва клієнта значення не мають
    photo = add(client, world, tour, data=picture(kind), media="text/plain")
    [name] = files()
    assert name.endswith(extension) and len(name) == 32 + len(extension)
    response = client.get(f"/api/photos/{photo}", headers=auth(world["guide"]))
    assert response.headers["content-type"] == photos.MEDIA_TYPES[extension]
    assert Image.open(io.BytesIO(response.content)).format == kind


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"<html><script>alert(1)</script></html>",
        b"\xff\xd8\xff" + b"not really a jpeg",
        picture("GIF"),
        picture("PNG")[:40],
    ],
    ids=["empty", "html", "fake-jpeg", "gif", "truncated"],
)
def test_not_an_image(client, world, data):
    tour = create(client, world)
    assert upload(client, world, tour, data).status_code == 415
    assert files() == []


def test_size_and_dimension_limits(client, world, monkeypatch):
    tour = create(client, world)
    big = picture() + b"0" * photos.MAX_BYTES
    assert upload(client, world, tour, big).status_code == 413
    monkeypatch.setattr(photos, "MAX_PIXELS", 100)
    assert upload(client, world, tour).status_code == 415
    assert files() == []


def test_metadata_is_removed(client, world):
    exif = Image.Exif()
    exif[0x010F] = "SecretCamera"
    tour = create(client, world)
    add(client, world, tour, data=picture(exif=exif) + b"<?php hidden ?>")
    [name] = files()
    stored = (config.UPLOAD_DIR / name).read_bytes()
    assert b"SecretCamera" not in stored and b"hidden" not in stored


def test_no_more_than_five(client, world):
    tour = create(client, world)
    for _ in range(photos.MAX_PHOTOS):
        add(client, world, tour)
    assert upload(client, world, tour).status_code == 409
    assert len(files()) == photos.MAX_PHOTOS


@pytest.mark.parametrize(
    "who,status", [("user", 403), ("newbie", 403), ("moderator", 403), ("other", 404)]
)
def test_only_owner_changes_photos(client, world, who, status):
    tour = create(client, world)
    photo = add(client, world, tour)
    assert upload(client, world, tour, who=who).status_code == status
    url = f"/api/guide/tours/{tour['id']}/photos/{photo}"
    assert client.delete(url, headers=auth(world[who])).status_code == status
    assert len(files()) == 1
    assert client.get(f"/api/photos/{photo}").status_code == 401


def test_change_returns_tour_to_review(client, world):
    tour = create(client, world)
    approved = decide(client, world, tour).json()
    photo = add(client, world, tour)
    [mine] = client.get("/api/guide/tours", headers=auth(world["guide"])).json()
    assert mine["status"] == "pending" and mine["revision"] > approved["revision"]
    assert decide(client, world, approved).status_code == 409  # бачив без фото

    decide(client, world, mine)
    url = f"/api/guide/tours/{tour['id']}/photos/{photo}"
    changed = client.delete(url, headers=auth(world["guide"])).json()
    assert changed["status"] == "pending" and changed["photo_ids"] == []
    assert files() == []


def plan_photo_ids(client, world, trip) -> list[int]:
    items = client.get(
        f"/api/trips/{trip}/items", headers=auth(world["user"])
    ).json()["items"]
    return [i for item in items for i in item["photo_ids"]]


def test_traveller_sees_only_approved_photos_of_own_plan(client, world):
    trip = make_trip(client, world)
    tour = create(client, world)
    first = add(client, world, tour)
    assert see(client, world, first, "moderator") == 200
    assert see(client, world, first, "other") == 404

    assert see(client, world, first, "user") == 404  # ще не схвалене
    decide(client, world, tour | {"revision": 2})
    assert see(client, world, first, "user") == 200  # опублікована екскурсія
    client.put(
        f"/api/trips/{trip}/items",
        json={"variant": "comfort"},
        headers=auth(world["user"]),
    )
    assert plan_photo_ids(client, world, trip) == [first]
    assert see(client, world, first, "user") == 200

    second = add(client, world, tour)  # неперевірене в план не потрапляє
    assert plan_photo_ids(client, world, trip) == [first]
    assert see(client, world, second, "user") == 404

    decide(client, world, tour | {"revision": 3}, approve=False, reason="Не те фото")
    assert plan_photo_ids(client, world, trip) == []
    assert see(client, world, first, "user") == 404


def test_deleting_tour_removes_files(client, db, world):
    tour = create(client, world)
    photo = add(client, world, tour)
    url = f"/api/guide/tours/{tour['id']}"
    assert client.delete(url, headers=auth(world["guide"])).status_code == 204
    assert files() == [] and db.get(ActivityPhoto, photo) is None


def test_description_keeps_line_breaks(client, world):
    text = "Перший рядок\r\nДругий рядок\n\nПісля порожнього"
    tour = create(client, world, description=f"  {text}  ")
    assert tour["description"] == "Перший рядок\nДругий рядок\n\nПісля порожнього"
