import uuid

from tests.conftest import token

URL = "/api/v1/resources"
FACILITY = uuid.uuid4()
ADMIN = token(uuid.uuid4(), "ADMIN")
STAFF = token(uuid.uuid4(), "STAFF")
PATIENT = token(uuid.uuid4(), "PATIENT")


async def create(client, name="MRI scanner", facility=FACILITY, type_="EQUIPMENT"):
    r = await client.post(URL, json={"facilityId": str(facility), "name": name, "type": type_}, headers=ADMIN)
    assert r.status_code == 201, r.text
    return r.json()


async def test_admin_creates_and_anyone_reads(client):
    created = await create(client)
    assert created["status"] == "AVAILABLE" and created["facilityId"] == str(FACILITY)

    listed = await client.get(URL)  # public, no token
    assert [r["id"] for r in listed.json()] == [created["id"]]
    one = await client.get(f"{URL}/{created['id']}")
    assert one.status_code == 200 and one.json()["name"] == "MRI scanner"


async def test_list_filters_by_facility(client):
    mine = await create(client, facility=FACILITY)
    await create(client, facility=uuid.uuid4())
    r = await client.get(URL, params={"facilityId": str(FACILITY)})
    assert [x["id"] for x in r.json()] == [mine["id"]]


async def test_duplicate_name_in_a_facility_is_a_conflict(client):
    await create(client)
    r = await client.post(URL, json={"facilityId": str(FACILITY), "name": "MRI scanner", "type": "ROOM"},
                          headers=ADMIN)
    assert r.status_code == 409 and r.json()["code"] == "RESOURCE_EXISTS"


async def test_only_admins_create_and_delete(client):
    body = {"facilityId": str(FACILITY), "name": "Lab", "type": "LAB"}
    assert (await client.post(URL, json=body)).status_code == 401
    assert (await client.post(URL, json=body, headers=STAFF)).status_code == 403
    created = await create(client)
    assert (await client.delete(f"{URL}/{created['id']}", headers=STAFF)).status_code == 403
    assert (await client.delete(f"{URL}/{created['id']}", headers=ADMIN)).status_code == 204
    assert (await client.get(f"{URL}/{created['id']}")).json()["code"] == "RESOURCE_NOT_FOUND"


async def test_staff_change_status_only(client):
    created = await create(client)
    r = await client.patch(f"{URL}/{created['id']}", json={"status": "MAINTENANCE"}, headers=STAFF)
    assert r.status_code == 200 and r.json()["status"] == "MAINTENANCE"
    r = await client.patch(f"{URL}/{created['id']}", json={"name": "New name"}, headers=STAFF)
    assert r.status_code == 403
    r = await client.patch(f"{URL}/{created['id']}", json={"status": "IN_USE"}, headers=PATIENT)
    assert r.status_code == 403


async def test_admin_edits_every_field(client):
    created = await create(client)
    other = uuid.uuid4()
    r = await client.patch(f"{URL}/{created['id']}", json={"name": "MRI 2", "type": "ROOM", "facilityId": str(other)},
                           headers=ADMIN)
    assert r.status_code == 200
    assert (r.json()["name"], r.json()["type"], r.json()["facilityId"]) == ("MRI 2", "ROOM", str(other))


async def test_seed_is_idempotent(client):
    from app.db import SessionLocal
    from app.resources import DEV_RESOURCES, seed_dev_resources

    await seed_dev_resources(SessionLocal)
    await seed_dev_resources(SessionLocal)
    assert len((await client.get(URL)).json()) == len(DEV_RESOURCES)
