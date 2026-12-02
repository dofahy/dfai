# dfai

A chatbot UI written in Python and the Flask framework.
It supports builtin dummy "model", local Ollama or OCI hosted inference models.
It uses session based authentication with authorisation roles for user and admin.
Admin accounts can access the admin panel for user management.
It has web scrape functionality, to improve the response of the LLM.

The app existed in 2024 as a very simple tool used to provide an interface for 
OCI hosted inference models.
In 2025 it was no longer needed and gathered dust until late 2026.
In 2026, I upgraded it with authentication and a new UI. I did this over a weekend 
with free version of ChatGPT doing most of the lifting.

Screenshot of late 2026 version and admin panel:

![dfai-v2 Screenshot](docs/dfai-v2.jpg)
*Caption: dfai-v2 (Light Theme)*

![dfai-v2-admin Screenshot](docs/dfai-v2-admin.jpg)
*Caption: dfai-v2-admin (Dark Theme)*

Screenshot of 2024 version:

![dfai Screenshot](docs/dfai.jpg)
*Caption: dfai (Dark Theme)*

## Running the Application

dfai uses uv for Python version management, virtual environments and dependency management.

### Prerequisites

Install uv if it is not already available:

`curl -LsSf https://astral.sh/uv/install.sh | sh`

Verify the installation:

`uv --version`

### Initial Setup

From the project root directory (where pyproject.toml is located):

Install the Python version specified by the project, if necessary
`uv python install 3.14`

Create the virtual environment and install dependencies
`uv sync --locked`

Run Python commands through uv:

`uv run python -m dfai.app`

Alternatively, activate the virtual environment:

`source .venv/bin/activate`

Once activated, commands can be executed directly:

`python -m dfai.app`

Testing example:

`uv run pytest tests/integration/test_canned_provider.py -v`
`uv run pytest --cov=dfai --cov-report=term-missing`

### Development Tools

Run tests:
`uv run pytest`

Run Ruff linting:
`uv run ruff check .`

Run Ruff formatting:
`uv run ruff format .`

Run pre-commit against all files:
`uv run pre-commit run --all-files`

### Managing Dependencies

Add an application dependency: `uv add package-name`

Add a development dependency: `uv add --dev package-name`

Remove a dependency: `uv remove package-name`

Commit changes to both `pyproject.toml` and `uv.lock` when dependencies are modified.

### Working Behind a Proxy

If access to the Python package index requires a proxy, configure the proxy environment variables before synchronising dependencies:

export HTTP_PROXY="http://proxy-server:port"
export HTTPS_PROXY="http://proxy-server:port"

If a corporate proxy uses a certificate authority already trusted by the operating system, uv can use the system certificate store:

uv sync --locked --system-certs

### DB:

sqlite3 instance/dfai.sqlite3

For a fresh installation, apply the existing database migrations before creating the initial user.

1. Initialise the database schema

`uv run flask --app 'dfai.app' db upgrade`

2. Create the initial user

`uv run flask --app 'dfai.app' create-user`

The command interactively requests a username, email address and password. Passwords are securely hashed before storage.

3. Assign administrator privileges

`uv run flask --app 'dfai.app' set-user-role <username> admin`

### DB migrations

Generate a migration

After modifying SQLAlchemy models, generate a migration revision:

`uv run flask --app dfai.app db migrate -m "Describe database changes"`

Review the generated migration script before applying it.

Apply migrations

`uv run flask --app dfai.app db upgrade`

Check the current migration revision

`uv run flask --app dfai.app db current`

### OCI setup

To use the OCI AI Service:
 - Sign up for OCI free tier.
  - https://www.oracle.com/cloud/free/
 - Generate an oci-key.pem pair in the app folder.
    ```
    openssl genrsa -out oci-key.pem 2048
    openssl rsa -pubout -in oci-key.pem -out oci-key_pub.pem
    Or
    ssh-keygen -f oci-key.pem -e -m PEM > oci-key_pub.pem
    ```
    - Upload oci-key_pub.pem to your OCI user’s API Keys.

Create a config file, for example dfai.conf, using your tenancy information:
```
[DEFAULT]
user=
fingerprint=
tenancy=
region=
key_file=oci-key.pem
```

Create a `.env` file using the `docs/env_template.txt` file.

More information about OCI configuration:

https://docs.oracle.com/en-us/iaas/Content/API/Concepts/sdkconfig.htm

## Contributing

If you'd like to contribute to this project, please fork the repository and submit a pull request.
You can also report any issues or suggest new features by creating an issue in the repository.

## License

This project is licensed under the Apache 2 License. See the LICENSE file for more information.
