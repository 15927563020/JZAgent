"""jz-agent 命令行入口（PyInstaller: jz-agent-cli.exe）。"""
import sys

from jzagent.cli import main

if __name__ == "__main__":
    sys.exit(main())
