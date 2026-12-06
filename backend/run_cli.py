import os
import sys


def _configure_ssl_certs() -> None:
    """Ensure PyInstaller frozen binaries on macOS/Windows/Linux find certifi's CA bundle."""
    if not getattr(sys, "frozen", False):
        return
    try:
        import certifi

        ca_bundle = certifi.where()
        if os.path.exists(ca_bundle):
            os.environ.setdefault("SSL_CERT_FILE", ca_bundle)
            os.environ.setdefault("REQUESTS_CA_BUNDLE", ca_bundle)
    except Exception:
        pass


_configure_ssl_certs()

import typer  # noqa: E402
import uvicorn  # noqa: E402

from app.cli import app as db_cli_app  # noqa: E402
from app.main import app as fastapi_app  # noqa: E402

app = typer.Typer(
    name="pms-cli",
    help="A CLI for managing the Personal Portfolio Management System.",
    add_completion=False,
)
app.add_typer(
    db_cli_app, name="db", help="Commands for database operations like seeding assets."
)


def run_sqlite_migrations(db_path: str) -> None:
    """
    Runs necessary schema migrations for SQLite databases.
    This is used for upgrading existing desktop installations to new schema versions.
    For new installs, create_all() handles everything.
    """
    import sqlite3

    # List of migrations to run: (table_name, column_name, column_definition)
    # These columns were added in various v1.x releases
    migrations = [
        ("assets", "sector", "TEXT"),
        ("assets", "industry", "TEXT"),
        ("assets", "country", "TEXT"),
        ("assets", "market_cap", "REAL"),
        ("assets", "investment_style", "TEXT"),
        ("assets", "fmv_2018", "REAL"),
    ]

    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()

        for table_name, column_name, column_def in migrations:
            # Check if column exists
            cursor.execute(f"PRAGMA table_info({table_name})")
            columns = [col[1] for col in cursor.fetchall()]

            if column_name not in columns:
                print(f"  Adding column {column_name} to {table_name}...")
                cursor.execute(
                    f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_def}"
                )
                conn.commit()
                print(f"  Column {column_name} added successfully.")

        conn.close()
    except Exception as e:
        print(f"  Migration warning: {e}")


@app.command("run-dev-server")
def run_dev_server(
    host: str = typer.Option("127.0.0.1", help="The host to bind the server to."),
    port: int = typer.Option(8000, help="The port to run the server on."),
):
    """
    Starts the Uvicorn server for development and for the Electron app.
    """
    import os
    import subprocess
    import sys
    from urllib.parse import urlparse

    from app.core.config import settings

    # This command is for the desktop app, so we assume DEPLOYMENT_MODE is 'desktop'
    # The environment variable is set by the Electron process that calls this.
    if settings.DEPLOYMENT_MODE == "desktop":
        # Use urlparse to robustly get the path from the database URL
        # SQLite URLs are like sqlite:////home/user/.arthsaarthi/arthsaarthi.db
        # urlparse gives path as ///home/... so we need to extract the absolute path
        parsed_url = urlparse(settings.DATABASE_URL)
        raw_path = parsed_url.path

        # For sqlite:////path, path is "///path" - we want "/path"
        # Remove the extra slashes but keep one leading slash for absolute path
        if raw_path.startswith("///"):
            db_path_str = raw_path[2:]  # ///home -> /home
        elif raw_path.startswith("//"):
            db_path_str = raw_path[1:]  # //home -> /home
        else:
            db_path_str = raw_path

        is_first_run = not os.path.exists(db_path_str)

        if is_first_run:
            print(f"Initializing new database at {db_path_str}...")
            subprocess.run([sys.executable, "db", "init-db"], check=True)
            print("Database initialization complete.")
            # Note: Asset seeding is now triggered by the splash screen
            # via the /api/v1/system/trigger-seeding endpoint
        else:
            print(f"Upgrading existing database at {db_path_str}...")
            # 1. Create any missing tables that were introduced in newer releases
            from app.db.base import Base
            from app.db.session import engine

            print("Creating any newly added tables...")
            Base.metadata.create_all(bind=engine)

            # 2. Run manual schema migrations for adding new columns to existing tables
            # This handles the upgrade path for existing Desktop installations
            print("Running manual schema migrations...")
            run_sqlite_migrations(db_path_str)

    uvicorn.run(fastapi_app, host=host, port=port)


if __name__ == "__main__":
    import multiprocessing

    multiprocessing.freeze_support()
    app()
