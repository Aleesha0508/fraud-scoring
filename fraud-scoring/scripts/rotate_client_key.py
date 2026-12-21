
import argparse
import hashlib
import secrets
import sys

from app.database import SessionLocal
from app.models import APIKey, Client


def rotate_client_key(name: str) -> str:
    raw_api_key = secrets.token_urlsafe(32)

    key_hash = hashlib.sha256(
        raw_api_key.encode("utf-8")
    ).hexdigest()

    with SessionLocal() as db:
        with db.begin():
            client = (
                db.query(Client)
                .filter(Client.name == name)
                .one_or_none()
            )

            if client is None:
                raise ValueError(f"Client '{name}' was not found.")

            # Deactivate all existing keys for this client.
            db.query(APIKey).filter(
                APIKey.client_id == client.id
            ).update(
                {APIKey.active: False},
                synchronize_session=False,
            )

            # Register the new key.
            new_key = APIKey(
                client_id=client.id,
                key_hash=key_hash,
                active=True,
            )

            db.add(new_key)

    return raw_api_key


def main():
    parser = argparse.ArgumentParser(
        description="Rotate an existing client's API key."
    )
    parser.add_argument("name", help="Existing client name")
    args = parser.parse_args()

    try:
        raw_api_key = rotate_client_key(args.name)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)

    print("\nAPI key rotated successfully.")
    print(f"Client name: {args.name}")
    print("\nNEW API KEY (copy it now):")
    print(raw_api_key)


if __name__ == "__main__":
    main()
