"""Run the service: python -m llm_gateway

Listens on 127.0.0.1:8001 by default, so it does not clash with
model-serving-api on 8000. Set LLM_GATEWAY_HOST to 0.0.0.0 when
running in a container, and LLM_GATEWAY_PORT to change the port.
"""

import os

import uvicorn

from .app import create_app


def main():
    """Start the API."""
    app = create_app()
    host = os.environ.get("LLM_GATEWAY_HOST", "127.0.0.1")
    port = int(os.environ.get("LLM_GATEWAY_PORT", "8001"))
    uvicorn.run(app, host=host, port=port)


if __name__ == "__main__":
    main()
