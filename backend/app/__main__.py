import os

import uvicorn

if __name__ == "__main__":
    uvicorn.run(
        "backend.app.main:create_app", factory=True,
        host=os.getenv("BIND_HOST", "127.0.0.1"),
        port=int(os.getenv("PORT", "8000")),
        proxy_headers=False, access_log=False,
        timeout_graceful_shutdown=22,
    )
