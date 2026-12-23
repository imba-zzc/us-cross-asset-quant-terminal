"""The Cocoa adapter is loaded only on Darwin. Integration targets pywebview 6.2.1."""

from __future__ import annotations

import json
import logging
import sys
import threading
from pathlib import Path

from .exports import download, navigation
from .preferences import Preferences

RECOVERY = (
    "无法启动本地引擎。请检查用户目录权限、可用空间和日志，备份后检查配置及数据库。"
    "如端口不可用，请关闭冲突的本地服务后重试。\n"
    "Local engine unavailable. Check storage permissions, disk space, logs and loopback access. "
    "Back up settings and SQLite before repair.\n"
    "~/Library/Application Support/USQuantTerminal/\n~/Library/Logs/USQuantTerminal/"
)
FRONTEND = (
    "缺少界面文件，请重新安装。源码调试请执行以下命令。\n"
    "Missing frontend. Reinstall the app or build from source.\n"
    "NEXT_OUTPUT_EXPORT=true npm run build --prefix frontend"
)


def alert(message):
    import AppKit

    panel = AppKit.NSAlert.alloc().init()
    panel.setMessageText_("USQuantTerminal")
    panel.setInformativeText_(message)
    panel.runModal()


def activate(pid):
    import AppKit

    owner = AppKit.NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
    if owner and owner.executableURL() and Path(owner.executableURL().path()).name == Path(sys.executable).name:
        owner.activateWithOptions_(AppKit.NSApplicationActivateIgnoringOtherApps)


def install_cocoa():
    import AppKit

    info = (
        AppKit.NSBundle.mainBundle().localizedInfoDictionary() or AppKit.NSBundle.mainBundle().infoDictionary()
    )
    original = info.get("NSAppTransportSecurity")
    try:
        from webview.platforms.cocoa import BrowserView
    finally:
        # 6.2.1 injects a global ATS exception on import. Restore before creating any WKWebView.
        if original is None:
            info.removeObjectForKey_("NSAppTransportSecurity")
        else:
            info["NSAppTransportSecurity"] = original
    return BrowserView


class Exports:
    """The only possible destination comes from NSSavePanel. Tests are confined to scratch."""

    def __init__(self, window, runtime, scratch=None):
        self.window = window
        self.runtime = runtime
        self.scratch = scratch
        self.completed = threading.Event()
        self.cancel = False
        self.result = None
        self.busy = False

    def begin(self, url):
        if not self.busy:
            self.busy = True
            threading.Thread(target=self.fetch, args=(url,), daemon=True).start()

    def fetch(self, url):
        from PyObjCTools import AppHelper

        try:
            AppHelper.callAfter(self.present, *download(url, self.runtime.port))
        except Exception:
            AppHelper.callAfter(self.finish, "failed")

    def finish(self, status):
        self.busy = False
        self.result = status
        self.completed.set()
        if status == "failed" and not self.scratch:
            alert("导出失败，请检查本地数据及目标目录权限 / Export failed. Check data and folder permissions.")

    def present(self, name, body):
        import AppKit
        from PyObjCTools import AppHelper

        if self.runtime.stopping.is_set():
            return
        panel = AppKit.NSSavePanel.savePanel()
        panel.setNameFieldStringValue_(name)
        panel.setAllowedFileTypes_([Path(name).suffix[1:]])
        panel.setCanCreateDirectories_(True)

        def complete(response):
            if response != AppKit.NSModalResponseOK:
                self.finish("cancelled")
                return
            if self.scratch and Path(panel.URL().path()).resolve() != (self.scratch / name).resolve():
                self.finish("failed")
                return
            data = AppKit.NSData.dataWithBytes_length_(body, len(body))
            self.finish("saved" if data.writeToURL_atomically_(panel.URL(), True) else "failed")

        if self.scratch:
            panel.setDirectoryURL_(AppKit.NSURL.fileURLWithPath_(str(self.scratch)))
        panel.beginSheetModalForWindow_completionHandler_(self.window.native, complete)
        if self.scratch:

            def choose():
                if self.cancel:
                    panel.cancel_(None)
                else:
                    self.window.native.endSheet_returnCode_(panel, AppKit.NSModalResponseOK)

            AppHelper.callLater(1.25, choose)


def run(runtime, paths, args, report, title, splash):
    import AppKit
    import WebKit
    import objc
    import webview
    from PyObjCTools import AppHelper
    from webview.menu import Menu, MenuAction

    BrowserView = install_cocoa()
    prefs = Preferences(paths.root)
    screen = AppKit.NSScreen.mainScreen().visibleFrame().size
    width, height = min(int(screen.width * 0.96), 1680), min(int(screen.height * 0.94), 1080)
    webview.settings["ALLOW_FILE_URLS"] = False
    webview.settings["ALLOW_DOWNLOADS"] = False
    webview.settings["SHOW_DEFAULT_MENUS"] = True

    # Private roots must not inherit another user's defaults or old watchlist migrations
    # from a reused loopback origin. Avoid pywebview's private_mode (clears the shared store).
    initialize = BrowserView.WebKitHost.instanceMethodForSelector_(b"initWithFrame:configuration:")

    def initWithFrame_configuration_(self, frame, config):
        config.setWebsiteDataStore_(WebKit.WKWebsiteDataStore.nonPersistentDataStore())
        return initialize(self, frame, config)

    BrowserView.WebKitHost.initWithFrame_configuration_ = initWithFrame_configuration_

    def install_script(controller):
        controller.removeAllUserScripts()
        script = WebKit.WKUserScript.alloc().initWithSource_injectionTime_forMainFrameOnly_(
            prefs.script(runtime.url), WebKit.WKUserScriptInjectionTimeAtDocumentStart, True
        )
        controller.addUserScript_(script)

    class TerminalDelegate(BrowserView.BrowserDelegate):
        def userContentController_didReceiveScriptMessage_(self, controller, message):
            if message.name() != "uqt":
                return objc.super(TerminalDelegate, self).userContentController_didReceiveScriptMessage_(
                    controller, message
                )
            frame = message.frameInfo()
            if not frame.isMainFrame() or navigation(str(frame.request().URL()), runtime.url) != "page":
                return
            try:
                prefs.update(json.loads(str(message.body())))
                install_script(controller)
            except (ValueError, TypeError, OSError):
                alert("偏好未保存，请检查配置目录 / Cannot save preferences. Check the config folder.")

        def webView_decidePolicyForNavigationAction_decisionHandler_(self, view, action, handler):
            url = str(action.request().URL().absoluteString())
            policy = navigation(url, runtime.url)
            frame = action.targetFrame()
            if (url == "about:blank" or policy == "page") and frame and frame.isMainFrame():
                handler(WebKit.WKNavigationActionPolicyAllow)
                return
            handler(WebKit.WKNavigationActionPolicyCancel)
            if not action.sourceFrame().isMainFrame() or navigation(str(view.URL()), runtime.url) != "page":
                return
            if policy == "export":
                exports.begin(url)
            elif policy == "external" and action.navigationType() == WebKit.WKNavigationTypeLinkActivated:
                AppKit.NSWorkspace.sharedWorkspace().openURL_(action.request().URL())

        def webView_createWebViewWithConfiguration_forNavigationAction_windowFeatures_(
            self, view, config, action, features
        ):
            return None  # target=_blank and window.open are handled by the navigation policy.

        def webView_decidePolicyForNavigationResponse_decisionHandler_(self, view, response, handler):
            url = str(response.response().URL())
            allowed = url == "about:blank" or navigation(url, runtime.url) == "page"
            handler(
                WebKit.WKNavigationResponsePolicyAllow if allowed else WebKit.WKNavigationResponsePolicyCancel
            )

    class TerminalAppDelegate(BrowserView.AppDelegate):
        def applicationShouldTerminate_(self, app):
            # NSApp.terminate would exit before Python's finally blocks run.
            if window.native.attachedSheet():
                window.native.attachedSheet().cancel_(None)
            AppHelper.callAfter(window.native.performClose_, None)
            return AppKit.NSTerminateCancel

        def applicationShouldHandleReopen_hasVisibleWindows_(self, app, visible):
            window.native.makeKeyAndOrderFront_(None)
            return True

    BrowserView._shared_app_delegate = TerminalAppDelegate.alloc().init()
    window = webview.create_window(
        f"{title} v{report['version']}",
        html=splash,
        width=width,
        height=height,
        min_size=(min(860, width), min(560, height)),
        resizable=True,
        text_select=True,
        zoomable=True,
        background_color="#060b16",
    )
    exports = Exports(window, runtime, paths.root if args.ui_smoke_test else None)
    closed = runtime.stopping
    installed = threading.Event()
    errors = []

    def configure():
        browser = BrowserView.instances[window.uid]
        delegate = TerminalDelegate.alloc().init()
        browser.terminal_delegate = delegate
        view = browser.webview
        view.setNavigationDelegate_(delegate)
        view.setUIDelegate_(delegate)
        controller = view.configuration().userContentController()
        controller.addScriptMessageHandler_name_(delegate, "uqt")
        install_script(controller)
        installed.set()

    def menus():
        if closed.is_set():
            return
        menu = BrowserView.app.mainMenu().itemAtIndex_(0).submenu()
        close = menu.addItemWithTitle_action_keyEquivalent_("关闭窗口 / Close Window", "performClose:", "w")
        close.setTarget_(window.native)
        reload_item = menu.addItemWithTitle_action_keyEquivalent_("刷新 / Reload", "reload:", "r")
        reload_item.setTarget_(BrowserView.instances[window.uid].webview)
        if args.ui_smoke_test:
            actions = {
                str(entry.action())
                for top in BrowserView.app.mainMenu().itemArray()
                if top.submenu()
                for entry in top.submenu().itemArray()
            }
            report["menu"] = {
                "terminate:",
                "performClose:",
                "orderFrontStandardAboutPanel:",
                "cut:",
                "copy:",
                "paste:",
                "selectAll:",
                "reload:",
            } <= actions

    def folder(path):
        def show():
            AppHelper.callAfter(
                AppKit.NSWorkspace.sharedWorkspace().openURL_, AppKit.NSURL.fileURLWithPath_(str(path))
            )

        return show

    def start():
        try:
            if not installed.wait(10) or not window.events.shown.wait(10):
                raise RuntimeError("Cocoa window")
            AppHelper.callAfter(menus)
            if not runtime.ready():
                raise RuntimeError("Engine")
            if closed.is_set():
                return
            report.update(startup="passed", pywebview_ready=True)
            window.load_url(runtime.url + "/")
            if args.ui_smoke_test:
                from .ui_smoke import exercise

                exercise(window, runtime, report, exports, prefs)
                if not report.get("menu"):
                    raise RuntimeError("Missing menu actions")
                report["gui"] = "passed"
                AppHelper.callAfter(BrowserView.app.terminate_, None)
                return
            while not closed.wait(0.5):
                if not runtime.alive():
                    raise RuntimeError("Local engine stopped")
        except Exception as exc:
            if closed.is_set():
                return
            logging.error("Window failure (%s)", type(exc).__name__)
            errors.append(exc)
            if not args.ui_smoke_test:
                AppHelper.callAfter(alert, FRONTEND if runtime.error == "MissingFrontend" else RECOVERY)
            window.destroy()

    window.events.before_show += configure
    window.events.closing += closed.set
    window.events.closed += closed.set
    menu = [
        Menu(
            "__app__",
            [
                MenuAction("显示数据文件夹 / Show Data Folder", folder(paths.root / "data")),
                MenuAction("打开日志文件夹 / Open Logs", folder(paths.logs)),
            ],
        )
    ]
    threading.Thread(target=start, name="desktop-readiness", daemon=True).start()
    webview.start(debug=args.debug, private_mode=False, menu=menu)
    if errors and not args.ui_smoke_test:
        return False
    if errors and args.ui_smoke_test:
        raise errors[0]
    if args.ui_smoke_test and report["gui"] != "passed":
        raise RuntimeError("UI test interrupted")
    return True
