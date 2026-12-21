@echo off
chcp 65001 >nul
title 创建美股跨资产量化终端桌面快捷方式
cd /d "%~dp0"
echo 正在创建「美股跨资产量化终端」桌面快捷方式...
python create_desktop_shortcut.py
echo.
pause
