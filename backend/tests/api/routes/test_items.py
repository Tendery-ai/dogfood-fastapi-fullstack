import uuid

from fastapi.testclient import TestClient
from sqlmodel import Session

from app import crud
from app.core.config import settings
from app.models import Item, User, UserUpdate
from tests.utils.item import create_random_item
from tests.utils.user import create_random_user

API = f"{settings.API_V1_STR}/items"


def get_normal_user(db: Session) -> User:
    user = crud.get_user_by_email(session=db, email=settings.EMAIL_TEST_USER)
    assert user
    return user


def test_create_item(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    data = {"title": "Foo", "description": "Fighters"}
    response = client.post(
        f"{settings.API_V1_STR}/items/",
        headers=superuser_token_headers,
        json=data,
    )
    assert response.status_code == 200
    content = response.json()
    assert content["title"] == data["title"]
    assert content["description"] == data["description"]
    assert "id" in content
    assert "owner_id" in content


def test_read_item(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    item = create_random_item(db)
    response = client.get(
        f"{settings.API_V1_STR}/items/{item.id}",
        headers=superuser_token_headers,
    )
    assert response.status_code == 200
    content = response.json()
    assert content["title"] == item.title
    assert content["description"] == item.description
    assert content["id"] == str(item.id)
    assert content["owner_id"] == str(item.owner_id)


def test_read_item_not_found(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    response = client.get(
        f"{settings.API_V1_STR}/items/{uuid.uuid4()}",
        headers=superuser_token_headers,
    )
    assert response.status_code == 404
    content = response.json()
    assert content["detail"] == "Item not found"


def test_read_item_not_enough_permissions(
    client: TestClient, normal_user_token_headers: dict[str, str], db: Session
) -> None:
    item = create_random_item(db)
    response = client.get(
        f"{settings.API_V1_STR}/items/{item.id}",
        headers=normal_user_token_headers,
    )
    assert response.status_code == 403
    content = response.json()
    assert content["detail"] == "Not enough permissions"


def test_read_items(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    create_random_item(db)
    create_random_item(db)
    response = client.get(
        f"{settings.API_V1_STR}/items/",
        headers=superuser_token_headers,
    )
    assert response.status_code == 200
    content = response.json()
    assert len(content["data"]) >= 2


def test_update_item(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    item = create_random_item(db)
    data = {"title": "Updated title", "description": "Updated description"}
    response = client.put(
        f"{settings.API_V1_STR}/items/{item.id}",
        headers=superuser_token_headers,
        json=data,
    )
    assert response.status_code == 200
    content = response.json()
    assert content["title"] == data["title"]
    assert content["description"] == data["description"]
    assert content["id"] == str(item.id)
    assert content["owner_id"] == str(item.owner_id)


def test_update_item_not_found(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    data = {"title": "Updated title", "description": "Updated description"}
    response = client.put(
        f"{settings.API_V1_STR}/items/{uuid.uuid4()}",
        headers=superuser_token_headers,
        json=data,
    )
    assert response.status_code == 404
    content = response.json()
    assert content["detail"] == "Item not found"


def test_update_item_not_enough_permissions(
    client: TestClient, normal_user_token_headers: dict[str, str], db: Session
) -> None:
    item = create_random_item(db)
    data = {"title": "Updated title", "description": "Updated description"}
    response = client.put(
        f"{settings.API_V1_STR}/items/{item.id}",
        headers=normal_user_token_headers,
        json=data,
    )
    assert response.status_code == 403
    content = response.json()
    assert content["detail"] == "Not enough permissions"


def test_delete_item(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    item = create_random_item(db)
    response = client.delete(
        f"{settings.API_V1_STR}/items/{item.id}",
        headers=superuser_token_headers,
    )
    assert response.status_code == 200
    content = response.json()
    assert content["message"] == "Item deleted successfully"


def test_delete_item_not_found(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    response = client.delete(
        f"{settings.API_V1_STR}/items/{uuid.uuid4()}",
        headers=superuser_token_headers,
    )
    assert response.status_code == 404
    content = response.json()
    assert content["detail"] == "Item not found"


def test_delete_item_not_enough_permissions(
    client: TestClient, normal_user_token_headers: dict[str, str], db: Session
) -> None:
    item = create_random_item(db)
    response = client.delete(
        f"{settings.API_V1_STR}/items/{item.id}",
        headers=normal_user_token_headers,
    )
    assert response.status_code == 403
    content = response.json()
    assert content["detail"] == "Not enough permissions"


# --- archive / restore ---


def test_new_item_is_not_archived(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    response = client.post(
        f"{API}/", headers=superuser_token_headers, json={"title": "Foo"}
    )
    content = response.json()
    assert content["is_archived"] is False
    assert content["archived_at"] is None


def test_create_item_ignores_archive_fields(
    client: TestClient, normal_user_token_headers: dict[str, str]
) -> None:
    response = client.post(
        f"{API}/",
        headers=normal_user_token_headers,
        json={"title": "Foo", "is_archived": True, "archived_at": "2020-01-01"},
    )
    assert response.status_code == 200
    assert response.json()["is_archived"] is False
    assert response.json()["archived_at"] is None


def test_archive_and_restore_item_as_owner(
    client: TestClient, normal_user_token_headers: dict[str, str], db: Session
) -> None:
    item = create_random_item(db, owner=get_normal_user(db))
    response = client.post(
        f"{API}/{item.id}/archive", headers=normal_user_token_headers
    )
    assert response.status_code == 200
    content = response.json()
    assert content["id"] == str(item.id)
    assert content["is_archived"] is True
    assert content["archived_at"] is not None
    # archived_at is timezone-aware UTC
    assert content["archived_at"].endswith(("Z", "+00:00"))

    response = client.post(
        f"{API}/{item.id}/restore", headers=normal_user_token_headers
    )
    assert response.status_code == 200
    content = response.json()
    assert content["is_archived"] is False
    assert content["archived_at"] is None


def test_archive_and_restore_item_as_superuser(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    item = create_random_item(db)
    response = client.post(f"{API}/{item.id}/archive", headers=superuser_token_headers)
    assert response.status_code == 200
    assert response.json()["is_archived"] is True
    response = client.post(f"{API}/{item.id}/restore", headers=superuser_token_headers)
    assert response.status_code == 200
    assert response.json()["is_archived"] is False


def test_archive_is_idempotent_and_keeps_archived_at(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    item = create_random_item(db)
    first = client.post(f"{API}/{item.id}/archive", headers=superuser_token_headers)
    second = client.post(f"{API}/{item.id}/archive", headers=superuser_token_headers)
    assert second.status_code == 200
    assert second.json()["archived_at"] == first.json()["archived_at"]
    # restoring a non-archived item is fine too
    client.post(f"{API}/{item.id}/restore", headers=superuser_token_headers)
    again = client.post(f"{API}/{item.id}/restore", headers=superuser_token_headers)
    assert again.status_code == 200
    assert again.json()["archived_at"] is None


def test_archive_restore_not_enough_permissions(
    client: TestClient, normal_user_token_headers: dict[str, str], db: Session
) -> None:
    item = create_random_item(db)  # owned by someone else
    response = client.post(
        f"{API}/{item.id}/archive", headers=normal_user_token_headers
    )
    assert response.status_code == 403
    assert response.json()["detail"] == "Not enough permissions"
    response = client.post(
        f"{API}/{item.id}/restore", headers=normal_user_token_headers
    )
    assert response.status_code == 403
    db.refresh(item)
    assert item.is_archived is False


def test_archive_restore_not_found(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    for action in ("archive", "restore"):
        response = client.post(
            f"{API}/{uuid.uuid4()}/{action}", headers=superuser_token_headers
        )
        assert response.status_code == 404
        assert response.json()["detail"] == "Item not found"


def test_archive_restore_transfer_require_authentication(
    client: TestClient, db: Session
) -> None:
    item = create_random_item(db)
    assert client.post(f"{API}/{item.id}/archive").status_code == 401
    assert client.post(f"{API}/{item.id}/restore").status_code == 401
    response = client.post(
        f"{API}/{item.id}/transfer", json={"new_owner_id": str(uuid.uuid4())}
    )
    assert response.status_code == 401


# --- listing ---


def test_read_items_hides_archived_by_default_for_normal_user(
    client: TestClient, normal_user_token_headers: dict[str, str], db: Session
) -> None:
    user = get_normal_user(db)
    active = create_random_item(db, owner=user)
    archived = create_random_item(db, owner=user)
    other_archived = create_random_item(db)  # other user's, archived
    for it in (archived, other_archived):
        it.is_archived = True
        db.add(it)
    db.commit()

    default = client.get(f"{API}/?limit=1000", headers=normal_user_token_headers).json()
    ids = {i["id"] for i in default["data"]}
    assert str(active.id) in ids
    assert str(archived.id) not in ids
    assert str(other_archived.id) not in ids
    assert default["count"] == len(default["data"])

    with_archived = client.get(
        f"{API}/?limit=1000&include_archived=true", headers=normal_user_token_headers
    ).json()
    ids = {i["id"] for i in with_archived["data"]}
    assert str(active.id) in ids
    assert str(archived.id) in ids
    # still limited to own items
    assert str(other_archived.id) not in ids
    assert all(i["owner_id"] == str(user.id) for i in with_archived["data"])
    assert with_archived["count"] == default["count"] + 1


def test_read_items_hides_archived_by_default_for_superuser(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    active = create_random_item(db)
    archived = create_random_item(db)
    archived.is_archived = True
    db.add(archived)
    db.commit()

    default = client.get(f"{API}/?limit=1000", headers=superuser_token_headers).json()
    ids = {i["id"] for i in default["data"]}
    assert str(active.id) in ids
    assert str(archived.id) not in ids
    assert all(i["is_archived"] is False for i in default["data"])

    explicit_false = client.get(
        f"{API}/?limit=1000&include_archived=false", headers=superuser_token_headers
    ).json()
    assert explicit_false["count"] == default["count"]

    full = client.get(
        f"{API}/?limit=1000&include_archived=true", headers=superuser_token_headers
    ).json()
    assert str(archived.id) in {i["id"] for i in full["data"]}
    assert full["count"] > default["count"]
    assert full["count"] == len(full["data"])


def test_archive_then_restore_changes_listing(
    client: TestClient, normal_user_token_headers: dict[str, str], db: Session
) -> None:
    item = create_random_item(db, owner=get_normal_user(db))

    def listed() -> bool:
        data = client.get(
            f"{API}/?limit=1000", headers=normal_user_token_headers
        ).json()
        return str(item.id) in {i["id"] for i in data["data"]}

    assert listed()
    client.post(f"{API}/{item.id}/archive", headers=normal_user_token_headers)
    assert not listed()
    client.post(f"{API}/{item.id}/restore", headers=normal_user_token_headers)
    assert listed()


# --- read / update / delete on archived items ---


def test_read_archived_item(
    client: TestClient,
    normal_user_token_headers: dict[str, str],
    superuser_token_headers: dict[str, str],
    db: Session,
) -> None:
    item = create_random_item(db, owner=get_normal_user(db))
    client.post(f"{API}/{item.id}/archive", headers=normal_user_token_headers)
    for headers in (normal_user_token_headers, superuser_token_headers):
        response = client.get(f"{API}/{item.id}", headers=headers)
        assert response.status_code == 200
        content = response.json()
        assert content["is_archived"] is True
        assert content["archived_at"] is not None


def test_read_archived_item_not_enough_permissions(
    client: TestClient, normal_user_token_headers: dict[str, str], db: Session
) -> None:
    item = create_random_item(db)
    item.is_archived = True
    db.add(item)
    db.commit()
    response = client.get(f"{API}/{item.id}", headers=normal_user_token_headers)
    assert response.status_code == 403


def test_update_archived_item_rejected(
    client: TestClient,
    normal_user_token_headers: dict[str, str],
    superuser_token_headers: dict[str, str],
    db: Session,
) -> None:
    item = create_random_item(db, owner=get_normal_user(db))
    original_title = item.title
    client.post(f"{API}/{item.id}/archive", headers=normal_user_token_headers)
    for headers in (normal_user_token_headers, superuser_token_headers):
        response = client.put(f"{API}/{item.id}", headers=headers, json={"title": "x"})
        assert response.status_code == 400
    db.refresh(item)
    assert item.title == original_title

    client.post(f"{API}/{item.id}/restore", headers=normal_user_token_headers)
    response = client.put(
        f"{API}/{item.id}", headers=normal_user_token_headers, json={"title": "x"}
    )
    assert response.status_code == 200
    assert response.json()["title"] == "x"


def test_update_archived_item_not_owner_gets_403(
    client: TestClient, normal_user_token_headers: dict[str, str], db: Session
) -> None:
    item = create_random_item(db)
    item.is_archived = True
    db.add(item)
    db.commit()
    response = client.put(
        f"{API}/{item.id}", headers=normal_user_token_headers, json={"title": "x"}
    )
    assert response.status_code == 403


def test_update_cannot_change_archive_fields(
    client: TestClient, normal_user_token_headers: dict[str, str], db: Session
) -> None:
    item = create_random_item(db, owner=get_normal_user(db))
    response = client.put(
        f"{API}/{item.id}",
        headers=normal_user_token_headers,
        json={"title": "y", "is_archived": True},
    )
    assert response.status_code == 200
    assert response.json()["is_archived"] is False


def test_delete_archived_item_is_still_permanent(
    client: TestClient, normal_user_token_headers: dict[str, str], db: Session
) -> None:
    item = create_random_item(db, owner=get_normal_user(db))
    item_id = item.id
    client.post(f"{API}/{item_id}/archive", headers=normal_user_token_headers)
    response = client.delete(f"{API}/{item_id}", headers=normal_user_token_headers)
    assert response.status_code == 200
    assert response.json()["message"] == "Item deleted successfully"
    db.expire_all()
    assert db.get(Item, item_id) is None
    response = client.get(f"{API}/{item_id}", headers=normal_user_token_headers)
    assert response.status_code == 404


def test_delete_active_item_is_still_permanent(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    item = create_random_item(db)
    item_id = item.id
    response = client.delete(f"{API}/{item_id}", headers=superuser_token_headers)
    assert response.status_code == 200
    db.expire_all()
    assert db.get(Item, item_id) is None


# --- transfer ---


def test_transfer_item_as_superuser(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    item = create_random_item(db)
    new_owner = create_random_user(db)
    response = client.post(
        f"{API}/{item.id}/transfer",
        headers=superuser_token_headers,
        json={"new_owner_id": str(new_owner.id)},
    )
    assert response.status_code == 200
    assert response.json()["owner_id"] == str(new_owner.id)
    db.refresh(item)
    assert item.owner_id == new_owner.id


def test_transfer_item_forbidden_for_normal_user_even_own_item(
    client: TestClient, normal_user_token_headers: dict[str, str], db: Session
) -> None:
    user = get_normal_user(db)
    item = create_random_item(db, owner=user)
    target = create_random_user(db)
    response = client.post(
        f"{API}/{item.id}/transfer",
        headers=normal_user_token_headers,
        json={"new_owner_id": str(target.id)},
    )
    assert response.status_code == 403
    db.refresh(item)
    assert item.owner_id == user.id
    # same for a nonexistent item: permission is checked first
    response = client.post(
        f"{API}/{uuid.uuid4()}/transfer",
        headers=normal_user_token_headers,
        json={"new_owner_id": str(target.id)},
    )
    assert response.status_code == 403


def test_transfer_item_not_found(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    target = create_random_user(db)
    response = client.post(
        f"{API}/{uuid.uuid4()}/transfer",
        headers=superuser_token_headers,
        json={"new_owner_id": str(target.id)},
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "Item not found"


def test_transfer_item_target_user_not_found(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    item = create_random_item(db)
    owner_id = item.owner_id
    response = client.post(
        f"{API}/{item.id}/transfer",
        headers=superuser_token_headers,
        json={"new_owner_id": str(uuid.uuid4())},
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "Target user not found"
    db.refresh(item)
    assert item.owner_id == owner_id


def test_transfer_item_target_user_inactive(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    item = create_random_item(db)
    owner_id = item.owner_id
    target = create_random_user(db)
    crud.update_user(session=db, db_user=target, user_in=UserUpdate(is_active=False))
    response = client.post(
        f"{API}/{item.id}/transfer",
        headers=superuser_token_headers,
        json={"new_owner_id": str(target.id)},
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "Target user is inactive"
    db.refresh(item)
    assert item.owner_id == owner_id


def test_transfer_item_invalid_body(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    item = create_random_item(db)
    response = client.post(
        f"{API}/{item.id}/transfer",
        headers=superuser_token_headers,
        json={"new_owner_id": "not-a-uuid"},
    )
    assert response.status_code == 422


def test_transfer_archived_item_keeps_archived_state(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    item = create_random_item(db)
    archived = client.post(
        f"{API}/{item.id}/archive", headers=superuser_token_headers
    ).json()
    new_owner = create_random_user(db)
    response = client.post(
        f"{API}/{item.id}/transfer",
        headers=superuser_token_headers,
        json={"new_owner_id": str(new_owner.id)},
    )
    assert response.status_code == 200
    content = response.json()
    assert content["owner_id"] == str(new_owner.id)
    assert content["is_archived"] is True
    assert content["archived_at"] == archived["archived_at"]


def test_transfer_item_to_current_owner_is_noop(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    item = create_random_item(db)
    response = client.post(
        f"{API}/{item.id}/transfer",
        headers=superuser_token_headers,
        json={"new_owner_id": str(item.owner_id)},
    )
    assert response.status_code == 200
    assert response.json()["owner_id"] == str(item.owner_id)
