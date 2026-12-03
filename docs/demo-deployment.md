# dfai static demonstration

The public demonstration is a separate static build. It reuses the Flask application's Jinja templates, styles and browser interface, but selects a JavaScript provider that uses built-in responses and browser `localStorage`.

## Local build

Use Python 3.14, then install the two build/test dependencies:

```bash
python -m pip install Jinja2 pytest
python scripts/build_demo.py --output-dir dist/demo
python -m http.server 8000 --directory dist/demo
```

Open <http://127.0.0.1:8000/>. Serve the generated files over HTTP rather than opening `index.html` directly, because browser ES modules and the canned-response JSON are loaded as web resources.

The builder writes only rendered HTML and files from `src/dfai/static`, plus the two fictional demo data files. It does not import the Flask application, open a database, read runtime configuration or copy application secrets. The Flask provider adapter is omitted from the Pages artifact.

## GitHub Pages deployment

`.github/workflows/deploy-demo.yml` builds and deploys the site on pushes to `main`. It can also be started manually from the Actions tab. In the repository's **Settings → Pages**, select **GitHub Actions** as the deployment source.

For a project site such as `https://OWNER.github.io/dfai/`, the generated pages use relative links (`assets/...`, `admin-users.html`, and `admin-settings.html`). This keeps navigation and assets inside the repository subdirectory without hard-coding the owner or repository name.

The banner links to the dfai GitHub Releases page for the full application.

## Demo data and limitations

- Chat responses are loaded from `src/dfai/demo/responses.json`.
- The administration preview is rendered from `src/dfai/demo/demo-data.json`. All account names and email addresses are fictional; addresses use the reserved `.invalid` domain.
- Chat conversations and archives are stored in the visitor's browser `localStorage` only.
- There is no Flask service, SQLite database, real authentication, authorisation, password management, web-context fetching or live inference.
- Administration controls are disabled and expose the explanation `Disabled in demo mode` on pointer hover and keyboard focus.
- Clearing site data in the browser removes the local demonstration conversations.

Do not put runtime configuration, credentials, database files or user data in `src/dfai/static` or `src/dfai/demo`. Anything copied into the generated Pages artifact is public.
