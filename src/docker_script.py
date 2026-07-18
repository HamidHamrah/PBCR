import os
from pathlib import Path
import docker
from dotenv import load_dotenv

# Ensure docker and python-dotenv are installed
# pip install docker python-dotenv

def ensure_env():
    """Create a .env file with default MongoDB credentials if not exists."""
    env_path = Path(".env")
    if not env_path.exists():
        env_path.write_text(
            "MONGO_INITDB_ROOT_USERNAME=admin\n"
            "MONGO_INITDB_ROOT_PASSWORD=secret\n"
            "MONGO_DB_PORT=27017\n"
            "MONGO_CONTAINER_NAME=mongo_lcb\n"
        )
        print("[INFO] Created default .env file.")
    load_dotenv(env_path)


def get_env_vars():
    """Load and return MongoDB environment variables."""
    return {
        "username": os.getenv("MONGO_INITDB_ROOT_USERNAME"),
        "password": os.getenv("MONGO_INITDB_ROOT_PASSWORD"),
        "port": int(os.getenv("MONGO_DB_PORT", 27017)),
        "container_name": os.getenv("MONGO_CONTAINER_NAME", "mongo_lcb"),
    }


def mongo_container_running(client, container_name):
    """Check if a MongoDB container is already running."""
    containers = client.containers.list(all=True, filters={"name": container_name})
    if containers:
        container = containers[0]
        if container.status == "running":
            print(f"[INFO] MongoDB container '{container_name}' is already running.")
            return True
        else:
            print(f"[INFO] Starting existing MongoDB container '{container_name}'...")
            container.start()
            return True
    return False


def start_mongo_container():
    ensure_env()
    env = get_env_vars()
    client = docker.from_env()

    if mongo_container_running(client, env["container_name"]):
        return

    print("[INFO] Creating and starting new MongoDB container...")
    client.containers.run(
        "mongo:latest",
        name=env["container_name"],
        environment={
            "MONGO_INITDB_ROOT_USERNAME": env["username"],
            "MONGO_INITDB_ROOT_PASSWORD": env["password"],
        },
        ports={"27017/tcp": env["port"]},
        detach=True,
        restart_policy={"Name": "always"},
    )

    print(f"[SUCCESS] MongoDB container '{env['container_name']}' started on port {env['port']}.")


if __name__ == "__main__":
    start_mongo_container()