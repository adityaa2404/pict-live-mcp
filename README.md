# PICT Live MCP Server

[![Python 3.12+](https://img.shields.io/badge/python-3.12+-blue.svg)](https://www.python.org/downloads/)
[![MCP Protocol](https://img.shields.io/badge/MCP-FastMCP-green.svg)](https://github.com/jlowin/fastmcp)
[![Browser Automation](https://img.shields.io/badge/Playwright-Chromium-orange.svg)](https://playwright.dev/python/)

**PICT Live MCP Server** (located at `D:\pict_live_mcp`) provides AI assistants (such as VS Code AI, Claude Desktop, Cursor, and ChatGPT) with structured, real-time access to PICT Live placement interview experiences, candidate profiles, company analytics, and question banks.

---

## 🏗️ Architecture

```
                    User / AI Assistant
                             │
                VS Code / Claude / Cursor
                             │
                     MCP Protocol
                             │
                FastMCP Python Server
                             │
         ┌───────────────────┴───────────────────┐
         │                                       │
   Cache Layer                             Browser Pool
(Redis / Async In-Memory)               (Playwright Chromium)
         │                                       │
         └───────────────────┬───────────────────┘
                             │
                     PICT Live Website
                             │
                 DOM Extractor Engine
                             │
                   Structured Pydantic JSON
```

---

## ⚙️ Quick Start

```powershell
cd D:\pict_live_mcp
.\venv\Scripts\Activate.ps1
.\venv\Scripts\python.exe main.py
```

Run tests:
```powershell
.\venv\Scripts\python.exe -m pytest tests/ -v
```

See [working.md](file:///D:/pict_live_mcp/working.md) for full setup, VS Code integration, and command reference.
