# OPC UA Recipe Manager (Python)

## Overview
Desktop application to manage "recipes" (collections of OPC UA node IDs and values). Connect to an OPC UA server, browse nodes, build recipes, save/load locally, import/export Excel (.xlsx), and apply recipes to a server.

## Quickstart
1. Install Python 3.10+.
2. Create a venv (recommended):
   ```
   python -m venv venv
   source venv/bin/activate   # or venv\Scripts\activate on Windows
   ```
3. Install dependencies:
   ```
   pip install -r requirements.txt
   ```
4. Run:
   ```
   python main.py
   ```

## Notes
- The app uses the `opcua` package for OPC UA communication. For secure endpoints requiring certificates or username/password, the UI currently provides a basic flow (you can modify `ui.py` to prompt for credentials and pass to `OPCClient`).
- This is a starting production-ready structure. For industrial deployment, add certificate handling, robust subscription handlers, input validation, and pack the app with PyInstaller.

