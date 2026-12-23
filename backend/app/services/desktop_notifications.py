"""No UI dependencies in a Web or Windows process."""

import os
import sys
import threading
import uuid
import logging

logger = logging.getLogger(__name__)


def result(sent, detail):
    return {"sent": sent, "channel": "desktop_macos", "detail": detail}


def _wait(start, timeout=15, *, pair=False):
    event = threading.Event()
    values = []

    def callback(value):
        values.append(value)
        event.set()

    def authorization(granted, error):
        values.extend((granted, error))
        event.set()

    start(authorization if pair else callback)
    if not event.wait(timeout):
        raise TimeoutError
    return values


def deliver(center, kit, title, message, *, interactive):
    """Called on a FastAPI/scheduler worker. Never wait on the Cocoa main thread."""
    (settings,) = _wait(center.getNotificationSettingsWithCompletionHandler_)
    state = settings.authorizationStatus()
    if state == kit.UNAuthorizationStatusNotDetermined:
        if not interactive:
            return result(False, "请先测试桌面通知 / Use Test notification to request access.")
        granted, error = _wait(
            lambda callback: center.requestAuthorizationWithOptions_completionHandler_(
                kit.UNAuthorizationOptionAlert, callback
            ),
            timeout=60,
            pair=True,
        )
        if error:
            return result(False, "通知授权失败 / Authorization failed.")
        state = kit.UNAuthorizationStatusAuthorized if granted else kit.UNAuthorizationStatusDenied
    if state == kit.UNAuthorizationStatusDenied:
        return result(False, "已拒绝，请检查系统设置 → 通知 / Denied. Check System Settings → Notifications.")
    if state not in (kit.UNAuthorizationStatusAuthorized, kit.UNAuthorizationStatusProvisional):
        return result(False, "通知不可用 / Notifications unavailable.")
    content = kit.UNMutableNotificationContent.alloc().init()
    content.setTitle_(title[:100])
    content.setBody_(message[:220])
    request = kit.UNNotificationRequest.requestWithIdentifier_content_trigger_(str(uuid.uuid4()), content, None)
    (error,) = _wait(lambda callback: center.addNotificationRequest_withCompletionHandler_(request, callback))
    if error:
        return result(False, "系统未接受通知 / Submission failed.")
    return result(
        True, "系统已接收，显示取决于通知设置 / Accepted by macOS. Display depends on notification settings."
    )


def mac_notification(title, message, *, interactive=False):
    if not (
        sys.platform == "darwin"
        and getattr(sys, "frozen", False)
        and os.environ.get("UQT_MAC_DESKTOP") == "1"
        and not os.environ.get("UQT_SMOKE")
    ):
        return result(False, "请使用 macOS 应用包 / Requires the macOS app bundle.")
    try:
        import UserNotifications as kit
        from Foundation import NSBundle

        if NSBundle.mainBundle().bundleIdentifier() != "io.github.imba-zzc.USQuantTerminal":
            return result(False, "Invalid application bundle.")
        center = kit.UNUserNotificationCenter.currentNotificationCenter()
        return deliver(center, kit, title, message, interactive=interactive)
    except TimeoutError:
        return result(False, "请求超时，请检查通知设置 / Timed out. Check notification settings.")
    except Exception as e:
        logger.warning("mac_notification_failed: %s", type(e).__name__)
        return {**result(False, "系统通知不可用 / System notifications unavailable."), "warnings": ["mac_notification_failed"]}
