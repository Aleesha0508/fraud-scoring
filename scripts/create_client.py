import argparse
import hashlib
import secrets
import sys

from sqlalchemy.exc import IntegrityError

from app.database import SessionLocal
from app.models import APIKey, Client


def create_client(name: str) -> str:
    raw_api_key = secrets.token_urlsafe(32)

    key_hash = hashlib.sha256(
        raw_api_key.encode("utf-8")
    ).hexdigest()

    with SessionLocal() as db:
        try:
            with db.begin():
                client = Client(name=name)
                db.add(client)
                db.flush()

                api_key = APIKey(
                    client_id=client.id,
                    key_hash=key_hash,
                    active=True,
                )
                db.add(api_key)

        except IntegrityError:
            raise ValueError(
                f"A client named '{name}' already exists."
            )

    return raw_api_key


def main():
    parser = argparse.ArgumentParser(
        description="Create a client and generate an API key."
    )
    parser.add_argument("name", help="Name of the client")
    args = parser.parse_args()

    try:
        raw_api_key = create_client(args.name)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)

    print("\nClient created successfully.")
    print(f"Client name: {args.name}")
    print("\nAPI KEY (copy it now; it will not be shown again):")
    print(raw_api_key)


if __name__ == "__main__":
    main()
