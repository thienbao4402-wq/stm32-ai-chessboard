#!/usr/bin/env python3
"""Run once on the Pi: python3 tao_icon_desktop.py (no sudo needed)."""
import os
from pathlib import Path
import shutil
import subprocess


def desktop_string(value):
    return str(value).replace("\\", "\\\\").replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t")


def exec_argument(value):
    # Quote the Exec argument, then apply the desktop-entry string escaping.
    value = str(value).replace("%", "%%")
    for char in ("\\", '"', "`", "$"):
        value = value.replace(char, "\\" + char)
    return desktop_string('"' + value + '"')


def launcher_text(project):
    icon = project / "desktop_icon.svg"
    icon_name = desktop_string(icon.as_posix()) if icon.is_file() else "applications-games"
    return (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=Bàn cờ AI\n"
        "Comment=Chọn Trắng/Đen và thời gian thi đấu\n"
        f"Exec=/bin/bash {exec_argument((project / 'chay_ban_co.sh').as_posix())}\n"
        f"Path={desktop_string(project.as_posix())}\n"
        f"Icon={icon_name}\n"
        "Terminal=true\n"
        "Categories=Game;BoardGame;\n"
        "StartupNotify=false\n"
    )


def main():
    project = Path(__file__).resolve().parent
    if not (project / "chay_ban_co.sh").is_file():
        raise SystemExit("Hãy đặt file này trong thư mục BanCo_AI_HDMI_LED_clock rồi chạy lại.")
    desktop = None
    if shutil.which("xdg-user-dir"):
        result = subprocess.run(["xdg-user-dir", "DESKTOP"], capture_output=True, text=True)
        if result.returncode == 0 and result.stdout.strip():
            desktop = Path(result.stdout.strip())
    desktop = desktop or Path.home() / "Desktop"
    applications = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "applications"
    text = launcher_text(project)
    for folder in (desktop, applications):
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / "ban-co-ai-clock.desktop"
        target.write_text(text, encoding="utf-8")
        target.chmod(0o755)
    target = desktop / "ban-co-ai-clock.desktop"
    if shutil.which("gio"):
        subprocess.run(["gio", "set", str(target), "metadata::trusted", "true"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if shutil.which("update-desktop-database"):
        subprocess.run(["update-desktop-database", str(applications)],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(f"Đã tạo biểu tượng Bàn cờ AI tại: {target}")
    print("Nhấp đúp để mở. Nếu có hộp thoại xác nhận, chọn Execute / Thực thi.")


if __name__ == "__main__":
    main()
