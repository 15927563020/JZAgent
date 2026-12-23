"""jz-agent 桌面应用入口（PyInstaller: jz-agent.exe）。"""
import sys

from jzagent.gui import main

if __name__ == "__main__":
    sys.exit(main())
