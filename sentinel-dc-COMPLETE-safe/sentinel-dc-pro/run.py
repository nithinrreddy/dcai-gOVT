#!/usr/bin/env python3
"""
Sentinel DC - Start the server.
Usage: python run.py
"""
import sys, os
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--reload", action="store_true")
    args = parser.parse_args()

    print("""
╔══════════════════════════════════════════════════════════╗
║          SENTINEL DC — Operational Intelligence          ║
║  AI: xAI Grok-3   RAG: ChromaDB   Data: opendata.dc.gov ║
╚══════════════════════════════════════════════════════════╝
""")
    print(f"  Starting server at http://{args.host}:{args.port}")
    print(f"  Open http://localhost:{args.port} in your browser\n")

    import uvicorn
    uvicorn.run(
        "backend.main:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
        log_level="info",
    )

if __name__ == "__main__":
    main()
