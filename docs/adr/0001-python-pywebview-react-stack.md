# Python backend + React frontend in a pywebview window

The agent must be built with Pydantic AI (Python), and the Workflow Diagram uses Excalidraw (a React component), so the UI has to be web-based. We ship a FastAPI backend and a React frontend inside a pywebview native window, rather than an Electron/Tauri shell with a Python sidecar (two runtimes to package) or a plain browser tab (does not feel like a desktop app).
