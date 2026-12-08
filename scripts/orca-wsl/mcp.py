#!/usr/bin/env python3
"""Stdio MCP adapter for a single role's private Unix socket."""
import argparse
import json
from pathlib import Path
import socket
import sys
import re
import time

TOOLS = {
    "brief": ("Read the bound role card", {}),
    "contract": ("Read the shared immutable OCR contract", {}),
    "read-base": ("Read an approved path from immutable BASE", {"path": {"type": "string"}}),
    "edit": ("Replace an allowlisted Python candidate. Supply its exact path when multiple files are assigned.",
             {"content": {"type": "string"}, "path": {"type": "string"}}),
    "baseline": ("Run the offline CPU baseline", {}),
    "diff-check": ("Verify the implementation diff offline", {}),
    "focused": ("Run the role's focused offline test", {}),
    "smoke": ("Run the implementation import smoke check offline", {}),
    "report": ("Build the role report", {}),
    "deliver": ("Deliver the bound role report to Orca", {}),
}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("socket", type=Path)
    parser.add_argument("token_file", type=Path)
    parser.add_argument("dispatch", nargs="?")
    parser.add_argument("--binding", type=Path)
    args = parser.parse_args()
    if bool(args.dispatch) == bool(args.binding):
        parser.error("supply exactly one dispatch or binding file")

    def get_channel():
        deadline = time.monotonic() + 70
        while True:
            try:
                dispatch = args.dispatch
                if args.binding is not None:
                    dispatch = json.loads(args.binding.read_bytes())["dispatch"]
                if not re.fullmatch(r"ctx_[a-f0-9]+", dispatch):
                    raise ValueError("invalid dispatch")
                token = args.token_file.read_text().strip()
                if not args.socket.is_socket():
                    raise FileNotFoundError("role socket unavailable")
                return token, dispatch
            except FileNotFoundError:
                if time.monotonic() >= deadline:
                    raise ValueError("authenticated dispatch channel not ready")
                time.sleep(0.1)
    for line in sys.stdin:
        ident = None
        try:
            request = json.loads(line)
            if "id" not in request:
                continue
            ident = request["id"]
            method = request["method"]
            if method == "initialize":
                version = request.get("params", {}).get("protocolVersion")
                if version not in {"2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25"}:
                    version = "2024-11-05"
                result = {"protocolVersion": version, "capabilities": {"tools": {}},
                          "serverInfo": {"name": "ocr-offline", "version": "1.0.0"}}
            elif method == "ping":
                result = {}
            elif method == "tools/list":
                result = {"tools": [
                    {"name": name.replace("-", "_"), "description": desc,
                     "inputSchema": {"type": "object", "properties": props,
                                     "required": [key for key in props if not (name == "edit" and key == "path")], "additionalProperties": False}}
                    for name, (desc, props) in TOOLS.items()
                ]}
            elif method == "tools/call":
                name = request["params"]["name"].replace("_", "-")
                arguments = request["params"].get("arguments", {})
                if name not in TOOLS or not isinstance(arguments, dict):
                    raise ValueError("unapproved tool or arguments")
                properties = TOOLS[name][1].keys()
                required = properties - ({"path"} if name == "edit" else set())
                if set(arguments) - properties or required - set(arguments):
                    raise ValueError("unapproved tool or arguments")
                token, dispatch = get_channel()
                payload = dict(arguments, token=token, dispatch=dispatch, action=name)
                with socket.socket(socket.AF_UNIX) as channel:
                    channel.settimeout(150)
                    channel.connect(str(args.socket))
                    channel.sendall(json.dumps(payload).encode() + b"\n")
                    reply = json.loads(channel.makefile().readline(2000000))
                result = {"content": [{"type": "text", "text": json.dumps(reply, ensure_ascii=False)}],
                          "isError": not reply["ok"]}
            else:
                print(json.dumps({"jsonrpc": "2.0", "id": ident,
                                  "error": {"code": -32601, "message": "Method not found"}}),flush=True)
                continue
            response = {"jsonrpc": "2.0", "id": ident, "result": result}
        except (OSError, ValueError, KeyError, TypeError) as error:
            response = {"jsonrpc": "2.0", "id": ident, "error": {"code": -32602, "message": str(error)}}
        print(json.dumps(response, ensure_ascii=False), flush=True)

if __name__ == "__main__":
    main()
