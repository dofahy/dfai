# dfai

A chatbot UI written in Python and the Flask framework.
It supports builtin dummy "model", local Ollama or OCI hosted inference models.
It uses session based authentication with authorisation roles for user and admin.
Admin accounts can access the admin panel for user management.
It has web scrape functionality, to improve the response of the LLM.

Screenshot of late 2026 version and admin panel:

![dfai-v2 Screenshot](docs/dfai-v2.jpg)
*Caption: dfai-v2 (Light Theme)*

![dfai-v2-admin Screenshot](docs/dfai-v2-admin.jpg)
*Caption: dfai-v2-admin (Dark Theme)*

Screenshot of 2024 version:

![dfai Screenshot](docs/dfai.jpg)
*Caption: dfai (Dark Theme)*

## Install and run

dfai supports Python 3.13 and newer. Install the released wheel with `uv`:

```bash
uv tool install ./dist/dfai-2.1.0-py3-none-any.whl
dfai
```

Or install from a source checkout:

```bash
uv tool install .
dfai
```

For a local development environment, install the development dependencies and run dfai from the source checkout:

```bash
uv sync --group dev
uv run dev
```

A source checkout defaults to development mode. Its database, configuration JSON and Flask secret key are stored under the workspace's `instance/` directory. This keeps local development data and sessions separate from the installed application's per-user data. Set `DFAI_ENV=production` when deliberately running a source checkout against the installed application's platformdirs data and configuration locations.

The default listener is `127.0.0.1:5000`. Override it at launch with:

```bash
dfai --host 0.0.0.0 --port 5000
```


## HTTP and API responses

Web content URLs may use either `http://` or `https://`. Browser page requests redirect unauthenticated users to the login page. The conversation API routes (`/clear_memory`, `/view_log`, `/delete_log`, `/archive_log`, `/list_archives` and `/unarchive_log`) return JSON authentication errors with HTTP `401`; JSON/fetch requests to the chat page negotiate the same response without changing the existing endpoint URLs.

Only expose the service on a network after configuring authentication, a production secret key, TLS termination, and a production WSGI server. The built-in Flask server is intended for local development.

## First launch and administrator account

On first launch dfai creates its database, applies the bundled database migrations, and seeds an administrator account when the database contains no users. The generated one-time password is printed to the console that launched `dfai` (Linux terminal, Windows Command Prompt/PowerShell, or macOS Terminal). Sign in with:

- Username: `admin`
- Email: `admin@localhost`
- Password: the generated value printed at first launch

The initial administrator must change this password before accessing the application. Accounts provisioned by an administrator also require a password change on first sign-in.

## Application configuration and data locations

Installed application data uses the per-user directories supplied by `platformdirs`:

- Development source checkout: `instance/dfai-dev.sqlite3`, `instance/config.json` and `instance/secret.key` in the workspace.
- Installed application: the operating-system user configuration directory, under `dfai/config.json`, and the user data directory, under `dfai/dfai.sqlite3`. The Flask secret key is stored as `secret.key` in the user configuration directory.
- For an installed wheel, set `DFAI_LEGACY_DATABASE` to the absolute path of an old SQLite file before first launch to migrate it.

Typical locations are `~/.config/dfai` and `~/.local/share/dfai` on Linux, `~/Library/Application Support/dfai` on macOS, and the roaming/local application data directories on Windows.

After signing in as an administrator, use **ADMIN > APP CONFIG** to configure the inference provider. Ollama settings include the base URL, model and timeout. OCI settings include the SDK config-file path, compartment OCID, inference endpoint and model OCID.

The default provider is `canned`, which does not require an external inference service.

### Configuration precedence

Settings are loaded in this order, with later sources taking precedence:

1. Built-in defaults.
2. Optional developer dotenv files at the source checkout root (`.env`) or `config/.env`.
3. The active runtime's `config.json` file (workspace `instance/` in development, platformdirs in installed use).
4. Process environment variables.

The admin settings page writes application settings to `config.json`, allowing administrators to override developer dotenv defaults. Process environment variables remain authoritative for deployments. `SECRET_KEY` can be supplied through the environment; otherwise dfai creates a persistent random key with restrictive file permissions where supported.

## Developer workflow

Clone the repository and run:

```bash
uv python install 3.14
uv sync --group dev
uv run pytest
uv run ruff check
uv run ruff format --check
```

Copy `src/dfai/data/env_template.env` to `.env` to start with the supplied example.

### Database migrations

Migrations are bundled inside `src/dfai/migrations`, so they are available in installed distributions. When changing SQLAlchemy models, create a migration from the source checkout:

```bash
uv run flask --app dfai.app db migrate -m "Describe database changes"
uv run flask --app dfai.app db upgrade
uv run flask --app dfai.app db current
```

### Build release artifacts

Build the wheel and source distribution:

```bash
uv build
```

The artifacts are written to `dist/`. Install a locally built wheel for testing with:

```bash
uv tool install --force ./dist/dfai-2.1.0-py3-none-any.whl
```

To publish a GitHub release, push a version tag. The release workflow installs Python 3.13, runs Ruff and pytest, builds the wheel and source distribution, and attaches both artifacts to the GitHub release:

```bash
git tag v2.1.0
git push origin v2.1.0
```

### OCI setup

To use OCI Generative AI:

1. Create an OCI account and configure an API key for the OCI user.
2. Create an OCI SDK config file and store the private key securely outside the source tree.
```
    openssl genrsa -out oci-key.pem 2048
    openssl rsa -pubout -in oci-key.pem -out oci-key_pub.pem
    Or
    ssh-keygen -f oci-key.pem -e -m PEM > oci-key_pub.pem
    ```
    - Upload oci-key_pub.pem to your OCI user’s API Keys.
3. Enter the config-file path, compartment OCID, endpoint and model OCID in the admin application configuration page.

See the [OCI SDK configuration documentation](https://docs.oracle.com/en-us/iaas/Content/API/Concepts/sdkconfig.htm).

## Contributing

Fork the repository and submit a pull request, or report issues through the project's issue tracker.

## License

Apache License 2.0. See `LICENSE` for details.
