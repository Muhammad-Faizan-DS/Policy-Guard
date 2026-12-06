"""Prepare the fictional clock example in a new directory using the normal source/version APIs."""
import argparse
from contextlib import ExitStack
import json
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient

from backend.app import ingestion, queue
from backend.app.main import create_app
from backend.app.manage import migrate, seed
from backend.app.settings import Settings


def prepare(directory: Path):
    directory.mkdir(parents=True, exist_ok=False)
    settings = Settings(data_dir=directory, dev_mode=True, offline=True, lease_seconds=120)
    app = create_app(settings)
    engine = app.state.engine
    migrate(engine)
    passwords = json.loads(seed(settings, engine).read_text())["users"]
    worker = str(uuid4())
    with ExitStack() as stack:
        clients = []
        for slug in ("demo-school", "demo-transport"):
            email = slug + "@example.test"
            client = stack.enter_context(TestClient(app))
            login = client.post("/api/v1/auth/login", json={"email":email, "password":passwords[email]})
            login.raise_for_status()
            client.headers["X-CSRF-Token"] = login.json()["csrf_token"]
            me = client.get("/api/v1/auth/me")
            me.raise_for_status()
            clients.append((client, me.json()["memberships"][0]["organization"]["id"]))
        school, transport = clients
        path = "/api/v1/contracts/" + school[0].get("/api/v1/contracts").json()[0]["id"]
        if not queue.acquire_worker(engine, worker, 120):
            raise RuntimeError("Could not acquire the new demo worker.")
        stack.callback(queue.release_worker, engine, worker)

        def upload(party, kind, name, wording):
            client, org = party
            response = client.post(path + "/documents", params={"kind":kind, "filename":name,
                "owner_organization_id":org, "visibility":"shared"}, headers={"Idempotency-Key":str(uuid4())},
                content=wording.encode())
            response.raise_for_status()
            source = response.json()
            job = queue.claim(engine, worker, 120)
            if job is None or job.id != source["job_id"]:
                raise RuntimeError("Unexpected job in the isolated demo queue.")
            ingestion.run_job(engine, settings, worker, job.id)
            state = client.get("/api/v1/jobs/" + job.id).json()
            if state["state"] != "completed":
                raise RuntimeError(f"Source ingestion failed: {state.get('last_error')}")
            return source["id"]

        policy = upload(school, "policy", "school-policy.txt",
                        "A replacement bus must arrive within 30 minutes of a breakdown.")
        for number, wording in enumerate((
            "A replacement bus must arrive within 30 minutes of the provider being notified.",
            "A replacement bus must arrive promptly after the provider is notified.",
        )):
            contract = upload(transport, "contract", f"transport-terms-{number+1}.txt", wording)
            version = school[0].post(path + "/versions", json={"request_id":str(uuid4()),
                "expected_latest":number, "document_version_ids":[policy, contract]})
            version.raise_for_status()
    print("Prepared fictional scenario versions 1 and 2 in", directory)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="A new directory for the fictional demo.")
    prepare(parser.parse_args().directory)

