import os
import subprocess
import sys

import uvicorn


def _ensure_catalyst_sdk() -> None:
    """Install zcatalyst_sdk with --no-deps if it isn't already present.

    zcatalyst_sdk's published wheel pins typing-extensions~=4.12.1, which
    conflicts with fastapi/pydantic/groq's typing-extensions>=4.16.0 under
    pip's resolver. It is therefore excluded from requirements.txt and
    installed here, separately and without its declared deps (its real
    runtime deps, requests and websocket-client, are already satisfied by
    requirements.txt). This keeps the main `pip install -r requirements.txt`
    build step conflict-free while still getting the SDK into the running
    app before it starts.
    """
    try:
        import zcatalyst_sdk  # noqa: F401

        return  # already installed, nothing to do
    except ImportError:
        pass

    req_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), "requirements-catalyst.txt")
    try:
        subprocess.run(
            [sys.executable, "-m", "pip", "install", "--no-deps", "-r", req_file],
            check=True,
        )
    except Exception as exc:  # pragma: no cover - best-effort install
        print(f"Warning: could not install zcatalyst_sdk ({exc}); "
              f"falling back to local SQLite storage.")


if __name__ == "__main__":
    _ensure_catalyst_sdk()
    port = int(os.environ.get("X_ZOHO_CATALYST_LISTEN_PORT", os.environ.get("PORT", "9000")))
    uvicorn.run("app.main:app", host="0.0.0.0", port=port)
