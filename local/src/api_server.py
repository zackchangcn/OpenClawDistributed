"""API server — provides REST endpoints for the local web GUI."""
from __future__ import annotations

import json
import logging
import os
import threading
from pathlib import Path
from typing import Any

import yaml
from aiohttp import web
from aiohttp.web import Application, Request, Response

from .auth import AgentConfig, load_config

logger = logging.getLogger(__name__)


class ApiServer:
    def __init__(self, ws_client=None, gui_port: int = 8080) -> None:
        self._app = Application()
        self._ws_client = ws_client
        self._gui_port = gui_port
        self._task_history: list[dict[str, Any]] = []
        self._setup_routes()

    def _setup_routes(self) -> None:
        self._app.router.add_get("/api/status", self.handle_status)
        self._app.router.add_get("/api/config", self.handle_get_config)
        self._app.router.add_post("/api/config", self.handle_set_config)
        self._app.router.add_post("/api/test-connection", self.handle_test_connection)
        self._app.router.add_get("/api/tasks", self.handle_get_tasks)
        self._app.router.add_get("/api/logs", self.handle_get_logs)
        self._app.router.add_get("/", self.handle_index)
        self._app.router.add_get("/setup", self.handle_setup)
        self._app.router.add_get("/dashboard", self.handle_dashboard)

    async def handle_status(self, request: Request) -> Response:
        connected = self._ws_client is not None
        config = load_config() if Path("config/config.yaml").exists() else None

        return web.json_response({
            "status": "connected" if connected else "disconnected",
            "agent_name": config.agent_name if config else None,
            "cloud_ws_url": config.cloud_ws_url if config else None,
            "gui_port": self._gui_port,
        })

    async def handle_get_config(self, request: Request) -> Response:
        try:
            config = load_config()
            return web.json_response({
                "cloud_ws_url": config.cloud_ws_url,
                "agent_name": config.agent_name,
                "api_key": config.api_key,
                "capabilities": config.capabilities,
                "allowed_dirs": config.allowed_dirs,
                "gui_port": config.gui_port,
            })
        except FileNotFoundError:
            return web.json_response({
                "error": "Configuration not found"
            }, status=404)

    async def handle_set_config(self, request: Request) -> Response:
        try:
            data = await request.json()
            config_path = Path("config/config.yaml")
            config_path.parent.mkdir(parents=True, exist_ok=True)

            config_data = {
                "cloud_ws_url": data.get("cloud_ws_url", "ws://localhost:8000/ws/agent"),
                "api_key": data.get("api_key", ""),
                "agent_name": data.get("agent_name", "MyPC"),
                "capabilities": data.get("capabilities", ["shell.exec"]),
                "allowed_dirs": data.get("allowed_dirs", []),
                "gui_port": data.get("gui_port", 8080),
            }

            with open(config_path, "w") as f:
                yaml.dump(config_data, f)

            return web.json_response({"success": True, "message": "Configuration saved"})
        except Exception as exc:
            logger.error("[ApiServer] Failed to save config: %s", exc)
            return web.json_response({"error": str(exc)}, status=500)

    async def handle_test_connection(self, request: Request) -> Response:
        try:
            data = await request.json()
            ws_url = data.get("ws_url", "")

            if not ws_url:
                return web.json_response({"success": False, "error": "No URL provided"})

            import asyncio
            import websockets

            try:
                async with websockets.connect(ws_url, open_timeout=5) as ws:
                    return web.json_response({"success": True, "message": "Connection successful"})
            except Exception as exc:
                return web.json_response({"success": False, "error": str(exc)})

        except Exception as exc:
            logger.error("[ApiServer] Connection test failed: %s", exc)
            return web.json_response({"success": False, "error": str(exc)})

    async def handle_get_tasks(self, request: Request) -> Response:
        return web.json_response({
            "tasks": self._task_history[-50:]
        })

    async def handle_get_logs(self, request: Request) -> Response:
        log_file = Path("logs/agent.log")
        if log_file.exists():
            lines = request.query.get("lines", "100")
            with open(log_file) as f:
                all_lines = f.readlines()
                return web.json_response({
                    "logs": "".join(all_lines[-int(lines):])
                })
        return web.json_response({"logs": ""})

    async def handle_index(self, request: Request) -> Response:
        config_path = Path("config/config.yaml")
        if not config_path.exists():
            return web.HTTPFound("/setup")

        return web.HTTPFound("/dashboard")

    async def handle_setup(self, request: Request) -> Response:
        html = """<!DOCTYPE html>
<html>
<head>
    <title>OpenClaw Agent - Setup</title>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <style>
        * { box-sizing: border-box; margin: 0; padding: 0; }
        body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; background: #f5f5f5; min-height: 100vh; display: flex; align-items: center; justify-content: center; }
        .container { background: white; padding: 2rem; border-radius: 12px; box-shadow: 0 2px 10px rgba(0,0,0,0.1); width: 100%; max-width: 500px; }
        h1 { margin-bottom: 1.5rem; color: #333; }
        .form-group { margin-bottom: 1rem; }
        label { display: block; margin-bottom: 0.5rem; color: #555; font-weight: 500; }
        input { width: 100%; padding: 0.75rem; border: 1px solid #ddd; border-radius: 6px; font-size: 1rem; }
        input:focus { outline: none; border-color: #007bff; }
        .btn { width: 100%; padding: 0.75rem; background: #007bff; color: white; border: none; border-radius: 6px; font-size: 1rem; cursor: pointer; margin-top: 1rem; }
        .btn:hover { background: #0056b3; }
        .btn-secondary { background: #6c757d; }
        .btn-secondary:hover { background: #545b62; }
        .test-result { margin-top: 1rem; padding: 0.75rem; border-radius: 6px; }
        .success { background: #d4edda; color: #155724; }
        .error { background: #f8d7da; color: #721c24; }
        .hint { font-size: 0.875rem; color: #666; margin-top: 0.25rem; }
    </style>
</head>
<body>
    <div class="container">
        <h1>OpenClaw Agent - Setup</h1>
        <form id="setup-form">
            <div class="form-group">
                <label>Cloud WebSocket URL</label>
                <input type="text" id="ws_url" placeholder="wss://your-vps.com/ws/agent" required>
                <div class="hint">The WebSocket URL of your cloud server</div>
            </div>
            <div class="form-group">
                <label>API Key</label>
                <input type="password" id="api_key" placeholder="Your API key" required>
            </div>
            <div class="form-group">
                <label>Agent Name</label>
                <input type="text" id="agent_name" placeholder="MyPC" value="MyPC" required>
            </div>
            <div class="form-group">
                <label>Allowed Directories (one per line)</label>
                <textarea id="allowed_dirs" rows="3" style="width:100%;padding:0.75rem;border:1px solid #ddd;border-radius:6px;font-size:1rem;" placeholder="~/projects&#10;~/documents"></textarea>
            </div>
            <button type="button" class="btn btn-secondary" onclick="testConnection()">Test Connection</button>
            <div id="test-result"></div>
            <button type="submit" class="btn">Save & Start</button>
        </form>
    </div>
    <script>
        async function testConnection() {
            const wsUrl = document.getElementById('ws_url').value;
            const resultDiv = document.getElementById('test-result');
            resultDiv.innerHTML = 'Testing...';
            resultDiv.className = 'test-result';

            try {
                const resp = await fetch('/api/test-connection', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({ws_url: wsUrl})
                });
                const data = await resp.json();
                if (data.success) {
                    resultDiv.innerHTML = '✅ Connection successful!';
                    resultDiv.className = 'test-result success';
                } else {
                    resultDiv.innerHTML = '❌ ' + data.error;
                    resultDiv.className = 'test-result error';
                }
            } catch(e) {
                resultDiv.innerHTML = '❌ ' + e.message;
                resultDiv.className = 'test-result error';
            }
        }

        document.getElementById('setup-form').onsubmit = async (e) => {
            e.preventDefault();
            const dirs = document.getElementById('allowed_dirs').value.split('\\n').filter(d => d.trim());
            const data = {
                cloud_ws_url: document.getElementById('ws_url').value,
                api_key: document.getElementById('api_key').value,
                agent_name: document.getElementById('agent_name').value,
                allowed_dirs: dirs,
                capabilities: ['shell.exec'],
                gui_port: 8080
            };

            const resp = await fetch('/api/config', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify(data)
            });

            if (resp.ok) {
                window.location.href = '/dashboard';
            } else {
                alert('Failed to save configuration');
            }
        };
    </script>
</body>
</html>"""
        return Response(text=html, content_type="text/html")

    async def handle_dashboard(self, request: Request) -> Response:
        html = """<!DOCTYPE html>
<html>
<head>
    <title>OpenClaw Agent - Dashboard</title>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <style>
        * { box-sizing: border-box; margin: 0; padding: 0; }
        body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; background: #f5f5f5; min-height: 100vh; }
        .header { background: white; padding: 1rem 2rem; box-shadow: 0 1px 3px rgba(0,0,0,0.1); display: flex; justify-content: space-between; align-items: center; }
        .header h1 { font-size: 1.25rem; color: #333; }
        .status { display: flex; align-items: center; gap: 0.5rem; }
        .status-dot { width: 10px; height: 10px; border-radius: 50%; }
        .connected { background: #28a745; }
        .disconnected { background: #dc3545; }
        .container { max-width: 1200px; margin: 0 auto; padding: 2rem; }
        .card { background: white; border-radius: 8px; padding: 1.5rem; margin-bottom: 1.5rem; box-shadow: 0 1px 3px rgba(0,0,0,0.1); }
        .card h2 { font-size: 1rem; color: #555; margin-bottom: 1rem; }
        .stats { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 1rem; }
        .stat { text-align: center; padding: 1rem; background: #f8f9fa; border-radius: 6px; }
        .stat-value { font-size: 1.5rem; font-weight: bold; color: #333; }
        .stat-label { font-size: 0.875rem; color: #666; }
        .logs { background: #1e1e1e; color: #d4d4d4; padding: 1rem; border-radius: 6px; font-family: monospace; font-size: 0.875rem; max-height: 300px; overflow-y: auto; white-space: pre-wrap; }
        .btn { padding: 0.5rem 1rem; background: #007bff; color: white; border: none; border-radius: 4px; cursor: pointer; }
        .btn:hover { background: #0056b3; }
        .settings-link { color: #007bff; text-decoration: none; }
    </style>
</head>
<body>
    <div class="header">
        <h1>OpenClaw Agent</h1>
        <div class="status">
            <span class="status-dot" id="status-dot"></span>
            <span id="status-text">Connecting...</span>
        </div>
    </div>
    <div class="container">
        <div class="card">
            <h2>System Status</h2>
            <div class="stats">
                <div class="stat">
                    <div class="stat-value" id="cpu">-</div>
                    <div class="stat-label">CPU %</div>
                </div>
                <div class="stat">
                    <div class="stat-value" id="mem">-</div>
                    <div class="stat-label">Memory %</div>
                </div>
                <div class="stat">
                    <div class="stat-value" id="disk">-</div>
                    <div class="stat-label">Disk (GB free)</div>
                </div>
                <div class="stat">
                    <div class="stat-value" id="uptime">-</div>
                    <div class="stat-label">Uptime</div>
                </div>
            </div>
        </div>
        <div class="card">
            <h2>Recent Logs</h2>
            <div class="logs" id="logs">Loading...</div>
        </div>
    </div>
    <script>
        let startTime = Date.now();

        async function updateStatus() {
            try {
                const resp = await fetch('/api/status');
                const data = await resp.json();

                const dot = document.getElementById('status-dot');
                const text = document.getElementById('status-text');

                if (data.status === 'connected') {
                    dot.className = 'status-dot connected';
                    text.textContent = 'Connected to ' + (data.cloud_ws_url || 'server');
                } else {
                    dot.className = 'status-dot disconnected';
                    text.textContent = 'Disconnected';
                }
            } catch(e) {
                console.error(e);
            }
        }

        async function updateLogs() {
            try {
                const resp = await fetch('/api/logs?lines=50');
                const data = await resp.json();
                document.getElementById('logs').textContent = data.logs || 'No logs yet';
            } catch(e) {
                console.error(e);
            }
        }

        function updateUptime() {
            const elapsed = Math.floor((Date.now() - startTime) / 1000);
            const hours = Math.floor(elapsed / 3600);
            const mins = Math.floor((elapsed % 3600) / 60);
            document.getElementById('uptime').textContent = hours + 'h ' + mins + 'm';
        }

        setInterval(updateStatus, 5000);
        setInterval(updateLogs, 3000);
        updateStatus();
        updateLogs();
        updateUptime();
        setInterval(updateUptime, 60000);
    </script>
</body>
</html>"""
        return Response(text=html, content_type="text/html")

    def run(self) -> None:
        logger.info("[ApiServer] Starting GUI server on port %d", self._gui_port)
        web.run_app(self._app, host="0.0.0.0", port=self._gui_port, print=None)
