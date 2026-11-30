# browser.py
import json
import os
import sys
from urllib.parse import quote_plus

# Set to True to print JavaScript warnings/errors and page load results.
DEBUG = False

APP_NAME = "Nova"
APP_ID = "Nova.Browser"  # Windows taskbar identity, so the Nova icon is shown

if getattr(sys, "frozen", False):
    APP_DIR = os.path.dirname(sys.executable)          # folder containing Nova.exe
    RESOURCE_DIR = getattr(sys, "_MEIPASS", APP_DIR)   # where bundled files are unpacked
else:
    APP_DIR = os.path.dirname(os.path.abspath(__file__))
    RESOURCE_DIR = APP_DIR

SETTINGS_PATH = os.path.join(APP_DIR, "settings.json")
ICON_PATH = os.path.join(RESOURCE_DIR, "nova.ico")
PROFILE_DIR = os.path.join(APP_DIR, "profile")       # cookies, logins, and cache live here


def _gpu_compositing_enabled():
    """Read the saved choice before Qt starts, since Chromium flags are read at launch."""
    try:
        with open(SETTINGS_PATH, "r", encoding="utf-8") as f:
            return bool(json.load(f).get("gpu_compositing", False))
    except (OSError, ValueError):
        return False


# Chromium flags, set BEFORE QtWebEngine starts.
flags = [
    "--use-angle=swiftshader",       # software WebGL for TurboWarp
    "--enable-unsafe-swiftshader",
    "--ignore-gpu-blocklist",
    "--enable-webgl",
]
if not _gpu_compositing_enabled():
    # Software compositing: stable and avoids the D3D11 texture errors, but slower.
    flags.insert(0, "--disable-gpu-compositing")

os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = " ".join(flags)

from PyQt6.QtCore import QCoreApplication, QEvent, QRectF, QSize, QUrl, Qt, pyqtSignal
from PyQt6.QtGui import (
    QAction, QActionGroup, QColor, QFont, QIcon, QKeySequence,
    QPainter, QPen, QPixmap, QShortcut,
)
from PyQt6.QtWebEngineCore import (
    QWebEnginePage, QWebEngineProfile, QWebEngineSettings,
    QWebEngineUrlRequestInfo, QWebEngineUrlRequestInterceptor,
)
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import (
    QAbstractItemView, QApplication, QDialog, QHBoxLayout, QHeaderView,
    QLabel, QLineEdit, QMainWindow, QMenu, QMessageBox, QProgressBar,
    QPushButton, QStackedWidget, QTabBar, QTableWidget, QTableWidgetItem,
    QToolButton, QVBoxLayout, QWidget,
)

SEARCH_URL = "https://duckduckgo.com/?q={}"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

FEATURE_NAMES = {
    QWebEnginePage.Feature.MediaAudioCapture: "your microphone",
    QWebEnginePage.Feature.MediaVideoCapture: "your camera",
    QWebEnginePage.Feature.MediaAudioVideoCapture: "your camera and microphone",
    QWebEnginePage.Feature.Geolocation: "your location",
    QWebEnginePage.Feature.DesktopVideoCapture: "to record your screen",
    QWebEnginePage.Feature.DesktopAudioVideoCapture: "to record your screen and audio",
    QWebEnginePage.Feature.MouseLock: "to lock your mouse pointer",
    QWebEnginePage.Feature.Notifications: "to show notifications",
    QWebEnginePage.Feature.ClipboardReadWrite: "to read and write the clipboard",
}


# ---------------------------------------------------------------------------
# Saved settings
# ---------------------------------------------------------------------------

def load_settings():
    """Read settings.json. Returns an empty dict if it is missing or broken."""
    try:
        with open(SETTINGS_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def update_settings(**values):
    """Merge new values into settings.json, keeping the other saved values."""
    data = load_settings()
    data.update(values)
    try:
        with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
    except OSError as exc:
        print(f"[settings] could not save: {exc}", file=sys.stderr)


# ---------------------------------------------------------------------------
# Themes
# ---------------------------------------------------------------------------

LIGHT = {
    "strip": "#dee1e6", "toolbar": "#ffffff", "tab_sel": "#ffffff",
    "tab_text": "#5f6368", "text": "#202124", "muted": "#5f6368",
    "hover": "#f1f3f4", "tab_hover": "#cfd3d9", "omni": "#f1f3f4",
    "border": "#dadce0", "accent": "#1a73e8",
}

DARK = {
    "strip": "#171717", "toolbar": "#35363a", "tab_sel": "#35363a",
    "tab_text": "#9aa0a6", "text": "#e8eaed", "muted": "#9aa0a6",
    "hover": "#44464a", "tab_hover": "#2a2b2e", "omni": "#202124",
    "border": "#5f6368", "accent": "#8ab4f8",
}


def build_stylesheet(p):
    return f"""
    QWidget {{ font-family: "Segoe UI"; font-size: 10pt; color: {p['text']}; }}
    #root {{ background: {p['toolbar']}; }}
    #strip {{ background: {p['strip']}; }}
    #toolbar {{ background: {p['toolbar']}; }}

    QTabBar {{ background: transparent; }}
    QTabBar::tab {{
        background: transparent; color: {p['tab_text']};
        padding: 7px 10px 7px 12px; margin-top: 6px; margin-right: 2px;
        min-width: 150px; max-width: 220px;
        border-top-left-radius: 8px; border-top-right-radius: 8px;
    }}
    QTabBar::tab:selected {{ background: {p['tab_sel']}; color: {p['text']}; }}
    QTabBar::tab:hover:!selected {{ background: {p['tab_hover']}; }}

    QToolButton#nav {{
        border: none; border-radius: 16px; background: transparent;
        min-width: 32px; max-width: 32px; min-height: 32px; max-height: 32px;
        font-size: 13pt; color: {p['muted']};
    }}
    QToolButton#nav:hover {{ background: {p['hover']}; }}
    QToolButton#nav:disabled {{ color: {p['border']}; }}

    QPushButton#newtab {{
        border: none; border-radius: 14px; background: transparent;
        min-width: 28px; max-width: 28px; min-height: 28px; max-height: 28px;
        font-size: 14pt; color: {p['muted']};
    }}
    QPushButton#newtab:hover {{ background: {p['tab_hover']}; }}

    QLineEdit#omnibox {{
        background: {p['omni']}; border: 1px solid transparent;
        border-radius: 17px; padding: 6px 14px; min-height: 22px;
        selection-background-color: {p['accent']};
    }}
    QLineEdit#omnibox:focus {{
        background: {p['toolbar']}; border: 1px solid {p['accent']};
    }}

    QProgressBar#progress {{ border: none; background: transparent; }}
    QProgressBar#progress {{ max-height: 2px; min-height: 2px; }}
    QProgressBar#progress::chunk {{ background: {p['accent']}; }}

    QStatusBar {{ background: {p['toolbar']}; color: {p['muted']}; font-size: 9pt; }}
    QStatusBar QLabel {{ color: {p['muted']}; padding: 0 8px; }}

    QMenu {{
        background: {p['toolbar']}; color: {p['text']};
        border: 1px solid {p['border']}; border-radius: 6px; padding: 4px;
    }}
    QMenu::item {{ padding: 6px 28px 6px 14px; border-radius: 4px; }}
    QMenu::item:selected {{ background: {p['hover']}; }}
    QMenu::separator {{ height: 1px; background: {p['border']}; margin: 4px 8px; }}

    QTableWidget {{
        background: {p['toolbar']}; gridline-color: {p['border']};
        border: 1px solid {p['border']}; selection-background-color: {p['hover']};
        selection-color: {p['text']};
    }}
    QHeaderView::section {{
        background: {p['omni']}; color: {p['muted']}; border: none;
        border-bottom: 1px solid {p['border']}; padding: 6px;
    }}

    QDialog {{
        background: {p['toolbar']};
        color: {p['text']};
    }}
    QMessageBox QLabel {{
        color: {p['text']};
        background: transparent;
    }}
    QDialog QPushButton {{
        background: {p['omni']};
        color: {p['text']};
        border: 1px solid {p['border']};
        border-radius: 6px;
        padding: 6px 18px;
        min-width: 72px;
    }}
    QDialog QPushButton:hover {{
        background: {p['hover']};
    }}
    QDialog QPushButton:default {{
        border: 1px solid {p['accent']};
        color: {p['accent']};
    }}
    """


NEWTAB_HTML = r"""
<!doctype html><html><head><meta charset="utf-8"><title>New Tab</title>
<style>
  body { margin: 0; font-family: 'Segoe UI', sans-serif; background: __BG__;
         color: __TEXT__; display: flex; flex-direction: column;
         align-items: center; padding-top: 16vh; }
  h1 { font-weight: 400; font-size: 32px; margin: 0 0 26px; }
  form { width: min(580px, 90vw); }
  input { width: 100%; box-sizing: border-box; padding: 14px 22px; border-radius: 24px;
          border: 1px solid __BORDER__; background: __BOX__; color: __TEXT__;
          font-size: 16px; outline: none; }
  input:focus { box-shadow: 0 1px 6px rgba(0,0,0,.3); }
  .tiles { display: flex; gap: 20px; margin-top: 44px; flex-wrap: wrap;
           justify-content: center; width: min(640px, 90vw); }
  .tile { width: 90px; text-align: center; text-decoration: none; color: __TEXT__; font-size: 13px; }
  .icon { width: 56px; height: 56px; margin: 0 auto 8px; border-radius: 50%;
          background: __BOX__; display: flex; align-items: center;
          justify-content: center; font-size: 22px; font-weight: 600; color: __ACCENT__; }
</style></head>
<body>
  <h1>Nova</h1>
  <form id="f"><input id="q" autofocus placeholder="Search or type a URL"></form>
  <div class="tiles">
    <a class="tile" href="https://en.wikipedia.org"><div class="icon">W</div>Wikipedia</a>
    <a class="tile" href="https://www.youtube.com"><div class="icon">Y</div>YouTube</a>
    <a class="tile" href="https://github.com"><div class="icon">G</div>GitHub</a>
    <a class="tile" href="https://news.ycombinator.com"><div class="icon">N</div>News</a>
    <a class="tile" href="https://turbowarp.org"><div class="icon">T</div>TurboWarp</a>
  </div>
<script>
  document.getElementById('f').addEventListener('submit', function (e) {
    e.preventDefault();
    var v = document.getElementById('q').value.trim();
    if (!v) return;
    var hasScheme = v.indexOf('://') > -1;
    var looksLikeUrl = !/\s/.test(v) && (hasScheme || /^[^\s]+\.[a-z]{2,}(\/.*)?$/i.test(v));
    location.href = looksLikeUrl ? (hasScheme ? v : 'https://' + v)
                                 : 'https://duckduckgo.com/?q=' + encodeURIComponent(v);
  });
</script>
</body></html>
"""


def newtab_html(p):
    return (NEWTAB_HTML
            .replace("__BG__", p["toolbar"])
            .replace("__TEXT__", p["text"])
            .replace("__BORDER__", p["border"])
            .replace("__BOX__", p["omni"])
            .replace("__ACCENT__", p["accent"]))


# ---------------------------------------------------------------------------
# Icons (drawn in code so they look the same on every system)
# ---------------------------------------------------------------------------

def lock_icon(color, size=16):
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    c = QColor(color)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(c)
    p.drawRoundedRect(QRectF(3, 7, 10, 7.5), 1.5, 1.5)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(c, 1.6))
    p.drawArc(QRectF(5, 2.5, 6, 8.5), 0, 180 * 16)
    p.end()
    return QIcon(pm)


def info_icon(color, size=16):
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(color))
    p.drawEllipse(QRectF(1, 1, size - 2, size - 2))
    p.setPen(QColor("#ffffff"))
    p.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
    p.drawText(QRectF(0, 0, size, size), Qt.AlignmentFlag.AlignCenter, "i")
    p.end()
    return QIcon(pm)


def normalize_input(text):
    text = text.strip()
    if not text:
        return None
    if "://" in text or text.startswith(("about:", "file:")):
        return text
    if "." in text and " " not in text:
        return "https://" + text
    return SEARCH_URL.format(quote_plus(text))


# ---------------------------------------------------------------------------
# Ad and tracker blocking
# ---------------------------------------------------------------------------

BLOCKED_DOMAINS = {
    "doubleclick.net", "googlesyndication.com", "googleadservices.com",
    "googletagservices.com", "google-analytics.com", "googletagmanager.com",
    "adservice.google.com",
    "adnxs.com", "adsrvr.org", "advertising.com", "adform.net", "criteo.com",
    "criteo.net", "media.net", "openx.net", "pubmatic.com", "rubiconproject.com",
    "casalemedia.com", "indexww.com", "smartadserver.com", "teads.tv",
    "amazon-adsystem.com", "moatads.com", "adsafeprotected.com",
    "serving-sys.com", "2mdn.net", "bidswitch.net", "contextweb.com",
    "taboola.com", "outbrain.com", "revcontent.com", "mgid.com",
    "propellerads.com", "popads.net", "popcash.net", "adsterra.com",
    "exoclick.com", "juicyads.com", "trafficjunky.com",
    "scorecardresearch.com", "quantserve.com", "hotjar.com", "mixpanel.com",
    "chartbeat.com", "crwdcntrl.net", "demdex.net", "omtrdc.net",
    "adobedtm.com", "krxd.net", "bluekai.com", "rlcdn.com",
}

BLOCKED_PATH_FRAGMENTS = (
    "/adserver/", "/adserve/", "/adframe/", "/pagead/", "/doubleclick/",
    "/ads/banner", "/advertisement/",
)


def is_blocked_host(host):
    parts = host.lower().rstrip(".").split(".")
    return any(".".join(parts[i:]) in BLOCKED_DOMAINS for i in range(len(parts) - 1))


class AdBlocker(QWebEngineUrlRequestInterceptor):
    """Runs on Chromium's network thread, so it only counts blocks; no GUI calls."""

    def __init__(self):
        super().__init__()
        self.enabled = True
        self.blocked = 0

    def interceptRequest(self, info):
        if not self.enabled:
            return
        if info.resourceType() == QWebEngineUrlRequestInfo.ResourceType.ResourceTypeMainFrame:
            return
        url = info.requestUrl()
        path = url.path().lower()
        if is_blocked_host(url.host()) or any(f in path for f in BLOCKED_PATH_FRAGMENTS):
            info.block(True)
            self.blocked += 1


# ---------------------------------------------------------------------------
# Cookie helpers
# ---------------------------------------------------------------------------

COOKIE_POLICIES = (
    ("all", "Allow all cookies"),
    ("third", "Block third-party cookies"),
    ("none", "Block all cookies"),
)


def cookie_name(cookie):
    return bytes(cookie.name()).decode("utf-8", errors="replace")


def cookie_key(cookie):
    """Unique identity for a cookie: domain, name and path."""
    return (cookie.domain(), cookie_name(cookie), cookie.path())


def expires_text(cookie):
    if cookie.isSessionCookie():
        return "Session"
    return cookie.expirationDate().toString("yyyy-MM-dd HH:mm")


class CookieDialog(QDialog):
    """Lists stored cookies and lets the user delete some or all of them."""

    def __init__(self, browser):
        super().__init__(browser)
        self.browser = browser
        self.setWindowTitle("Cookies")
        self.resize(780, 480)

        layout = QVBoxLayout(self)
        self.summary = QLabel()
        layout.addWidget(self.summary)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Site", "Name", "Path", "Expires", "Secure"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.table)

        buttons = QHBoxLayout()
        del_btn = QPushButton("Delete selected")
        del_btn.clicked.connect(self.delete_selected)
        all_btn = QPushButton("Delete all")
        all_btn.clicked.connect(self.browser.clear_all_cookies)
        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.close)
        buttons.addWidget(del_btn)
        buttons.addWidget(all_btn)
        buttons.addStretch(1)
        buttons.addWidget(close_btn)
        layout.addLayout(buttons)

        browser.cookies_changed.connect(self.refresh)
        self.refresh()

    def refresh(self):
        cookies = sorted(self.browser.cookies.values(),
                         key=lambda c: (cookie_key(c)[0], cookie_name(c)))
        self.table.setRowCount(0)
        for cookie in cookies:
            row = self.table.rowCount()
            self.table.insertRow(row)
            values = [
                cookie.domain(), cookie_name(cookie), cookie.path(),
                expires_text(cookie), "Yes" if cookie.isSecure() else "No",
            ]
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                if col == 0:
                    item.setData(Qt.ItemDataRole.UserRole, cookie_key(cookie))
                self.table.setItem(row, col, item)
        count = len(cookies)
        self.summary.setText(f"{count} cookie{'s' if count != 1 else ''} stored")

    def delete_selected(self):
        rows = {item.row() for item in self.table.selectedItems()}
        keys = [self.table.item(r, 0).data(Qt.ItemDataRole.UserRole) for r in rows]
        for key in keys:
            self.browser.delete_cookie(key)


# ---------------------------------------------------------------------------
# Permissions and pages
# ---------------------------------------------------------------------------

class PermissionStore:
    def __init__(self):
        self.decisions = {}

    def get(self, origin, feature):
        return self.decisions.get((origin, feature))

    def set(self, origin, feature, policy):
        self.decisions[(origin, feature)] = policy

    def clear(self):
        self.decisions.clear()


class Page(QWebEnginePage):
    def __init__(self, profile, parent, permission_handler):
        super().__init__(profile, parent)
        self.featurePermissionRequested.connect(
            lambda origin, feature: permission_handler(self, origin, feature))

    def javaScriptConsoleMessage(self, level, message, line, source):
        if DEBUG and level != QWebEnginePage.JavaScriptConsoleMessageLevel.InfoMessageLevel:
            print(f"[js] {source}:{line} {message}", file=sys.stderr)


# ---------------------------------------------------------------------------
# Browser window
# ---------------------------------------------------------------------------

class Browser(QMainWindow):
    # Emitted whenever the set of stored cookies changes.
    cookies_changed = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.resize(1100, 760)

        # Restore the saved theme before any widget is built.
        self.dark = bool(load_settings().get("dark", False))
        self.palette = DARK if self.dark else LIGHT

        self.cookie_dialog = None
        self.cookie_policy = "all"
        self.cookies = {}

        # Developer tools: one window, attached to whichever tab is active.
        self.devtools_window = None
        self.devtools_view = None
        self.devtools_target = None

        self.permissions = PermissionStore()

        # A named profile with an explicit folder, so cookies are always
        # written to the same place and survive restarts.
        self.profile = QWebEngineProfile("Nova", self)
        self.profile.setPersistentStoragePath(os.path.join(PROFILE_DIR, "storage"))
        self.profile.setCachePath(os.path.join(PROFILE_DIR, "cache"))
        self.profile.setHttpUserAgent(USER_AGENT)
        self.profile.setHttpAcceptLanguage("en-US,en;q=0.9")
        self.profile.setHttpCacheType(QWebEngineProfile.HttpCacheType.DiskHttpCache)
        self.profile.setPersistentCookiesPolicy(
            QWebEngineProfile.PersistentCookiesPolicy.AllowPersistentCookies)

        self.adblocker = AdBlocker()
        self.profile.setUrlRequestInterceptor(self.adblocker)

        # Cookie store: track cookies, apply the policy, and load what is saved.
        self.cookie_store = self.profile.cookieStore()
        self.cookie_store.cookieAdded.connect(self.on_cookie_added)
        self.cookie_store.cookieRemoved.connect(self.on_cookie_removed)
        self.cookie_store.setCookieFilter(self.filter_cookie)
        self.cookie_store.loadAllCookies()

        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        vbox = QVBoxLayout(root)
        vbox.setContentsMargins(0, 0, 0, 0)
        vbox.setSpacing(0)

        # Tab strip
        strip = QWidget()
        strip.setObjectName("strip")
        srow = QHBoxLayout(strip)
        srow.setContentsMargins(8, 0, 8, 0)
        srow.setSpacing(4)
        self.tabbar = QTabBar()
        self.tabbar.setTabsClosable(True)
        self.tabbar.setExpanding(False)
        self.tabbar.setElideMode(Qt.TextElideMode.ElideRight)
        self.tabbar.setIconSize(QSize(16, 16))
        self.tabbar.setDrawBase(False)
        self.tabbar.setSelectionBehaviorOnRemove(
            QTabBar.SelectionBehavior.SelectPreviousTab)
        self.tabbar.tabCloseRequested.connect(self.close_tab)
        self.tabbar.currentChanged.connect(self.on_tab_changed)
        srow.addWidget(self.tabbar, 1)

        new_btn = QPushButton("+")
        new_btn.setObjectName("newtab")
        new_btn.setToolTip("New tab (Ctrl+T)")
        new_btn.clicked.connect(lambda: self.new_tab())
        srow.addWidget(new_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        vbox.addWidget(strip)

        # Toolbar
        toolbar = QWidget()
        toolbar.setObjectName("toolbar")
        trow = QHBoxLayout(toolbar)
        trow.setContentsMargins(10, 6, 10, 6)
        trow.setSpacing(4)

        self.back_btn = self.nav_button("←", "Back (Alt+Left)", lambda v: v.back())
        self.fwd_btn = self.nav_button("→", "Forward (Alt+Right)", lambda v: v.forward())
        self.reload_btn = self.nav_button("↻", "Reload (F5)", lambda v: v.reload())
        self.home_btn = self.nav_button("⌂", "New tab page", lambda v: self.show_newtab(v))
        for b in (self.back_btn, self.fwd_btn, self.reload_btn, self.home_btn):
            trow.addWidget(b)

        self.omnibox = QLineEdit()
        self.omnibox.setObjectName("omnibox")
        self.omnibox.setPlaceholderText("Search or type a URL")
        self.omnibox.returnPressed.connect(self.navigate_from_bar)
        self.security_act = QAction(self)
        self.omnibox.addAction(self.security_act,
                               QLineEdit.ActionPosition.LeadingPosition)
        trow.addWidget(self.omnibox, 1)

        menu_btn = QToolButton()
        menu_btn.setObjectName("nav")
        menu_btn.setText("⋮")
        menu_btn.setToolTip("Menu")
        menu_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu_btn.setMenu(self.build_menu())
        trow.addWidget(menu_btn)
        vbox.addWidget(toolbar)

        # Thin loading bar under the toolbar
        self.progress = QProgressBar()
        self.progress.setObjectName("progress")
        self.progress.setRange(0, 100)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(2)
        self.progress.hide()
        vbox.addWidget(self.progress)

        # Pages: one widget per tab, index-matched with the tab bar.
        self.stack = QStackedWidget()
        vbox.addWidget(self.stack, 1)

        # Status bar
        self.blocked_label = QLabel()
        self.statusBar().addPermanentWidget(self.blocked_label)
        self.statusBar().showMessage("Ready")

        QShortcut(QKeySequence("Ctrl+T"), self, activated=lambda: self.new_tab())
        QShortcut(QKeySequence("Ctrl+W"), self, activated=self.close_current_tab)
        QShortcut(QKeySequence("Ctrl+L"), self, activated=self.focus_address)
        QShortcut(QKeySequence("Ctrl+Tab"), self, activated=self.next_tab)
        QShortcut(QKeySequence("F5"), self, activated=self.reload_current)
        QShortcut(QKeySequence("Ctrl+R"), self, activated=self.reload_current)
        QShortcut(QKeySequence("F11"), self, activated=self.toggle_fullscreen)
        QShortcut(QKeySequence("Esc"), self, activated=self.exit_fullscreen)
        QShortcut(QKeySequence("F12"), self, activated=self.toggle_devtools)
        QShortcut(QKeySequence("Alt+Left"), self,
                  activated=lambda: self.current_view() and self.current_view().back())
        QShortcut(QKeySequence("Alt+Right"), self,
                  activated=lambda: self.current_view() and self.current_view().forward())

        self.apply_theme()
        self.update_blocked_label()
        self.new_tab()

    # ----- helpers -----

    def nav_button(self, text, tip, action):
        b = QToolButton()
        b.setObjectName("nav")
        b.setText(text)
        b.setToolTip(tip)
        b.clicked.connect(lambda: self.current_view() and action(self.current_view()))
        return b

    def current_view(self):
        return self.stack.currentWidget()

    def focus_address(self):
        self.omnibox.setFocus()
        self.omnibox.selectAll()

    def reload_current(self):
        view = self.current_view()
        if view:
            view.reload()

    def next_tab(self):
        n = self.tabbar.count()
        if n > 1:
            self.tabbar.setCurrentIndex((self.tabbar.currentIndex() + 1) % n)

    # ----- fullscreen and developer tools -----

    def toggle_fullscreen(self):
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    def exit_fullscreen(self):
        if self.isFullScreen():
            self.showNormal()

    def toggle_devtools(self):
        """F12: open developer tools for the current tab, or hide them."""
        if self.devtools_window is None:
            self.devtools_window = QWidget()
            self.devtools_window.setWindowTitle(f"{APP_NAME} Developer Tools")
            self.devtools_window.resize(960, 640)
            layout = QVBoxLayout(self.devtools_window)
            layout.setContentsMargins(0, 0, 0, 0)
            self.devtools_view = QWebEngineView()
            layout.addWidget(self.devtools_view)

        if self.devtools_window.isVisible():
            self.detach_devtools()
            self.devtools_window.hide()
            return

        view = self.current_view()
        if view is None:
            return
        self.attach_devtools(view)
        self.devtools_window.show()
        self.devtools_window.raise_()
        self.devtools_window.activateWindow()

    def attach_devtools(self, view):
        """Point the developer tools at this tab's page."""
        if self.devtools_view is None:
            return
        if self.devtools_target is not None and self.devtools_target is not view:
            self.devtools_target.page().setDevToolsPage(None)
        view.page().setDevToolsPage(self.devtools_view.page())
        self.devtools_target = view
        self.statusBar().showMessage("Developer tools attached", 2000)

    def detach_devtools(self):
        if self.devtools_target is not None:
            self.devtools_target.page().setDevToolsPage(None)
            self.devtools_target = None

    def build_menu(self):
        menu = QMenu(self)
        menu.addAction("New tab", self.new_tab)
        menu.addSeparator()

        menu.addAction("Full screen (F11)", self.toggle_fullscreen)
        menu.addAction("Developer tools (F12)", self.toggle_devtools)
        menu.addSeparator()

        self.adblock_act = QAction("Block ads and trackers", menu, checkable=True)
        self.adblock_act.setChecked(True)
        self.adblock_act.toggled.connect(self.set_adblock)
        menu.addAction(self.adblock_act)

        # Start in the saved state, then connect, so restoring does not
        # trigger a save.
        self.dark_act = QAction("Dark mode", menu, checkable=True)
        self.dark_act.setChecked(self.dark)
        self.dark_act.toggled.connect(self.set_dark)
        menu.addAction(self.dark_act)

        self.gpu_act = QAction("Hardware compositing (restart to apply)", menu, checkable=True)
        self.gpu_act.setChecked(bool(load_settings().get("gpu_compositing", False)))
        self.gpu_act.toggled.connect(self.set_gpu_compositing)
        menu.addAction(self.gpu_act)

        menu.addSeparator()

        # Cookie policy: a checkable group, so only one option is active.
        policy_menu = menu.addMenu("Cookie policy")
        self.policy_group = QActionGroup(self)
        self.policy_group.setExclusive(True)
        for key, label in COOKIE_POLICIES:
            act = QAction(label, policy_menu, checkable=True)
            act.setData(key)
            act.setChecked(key == self.cookie_policy)
            act.triggered.connect(lambda checked, k=key: self.set_cookie_policy(k))
            self.policy_group.addAction(act)
            policy_menu.addAction(act)

        menu.addAction("Cookies…", self.show_cookies)
        menu.addAction("Clear all cookies", self.clear_all_cookies)

        menu.addSeparator()
        menu.addAction("Clear site permissions", self.clear_permissions)
        return menu

    def set_adblock(self, enabled):
        self.adblocker.enabled = enabled
        self.statusBar().showMessage(f"Ad blocking {'on' if enabled else 'off'}", 3000)
        self.update_blocked_label()

    def set_dark(self, enabled):
        self.dark = enabled
        self.palette = DARK if enabled else LIGHT
        update_settings(dark=enabled)
        self.apply_theme()
        self.statusBar().showMessage(
            f"{'Dark' if enabled else 'Light'} theme saved", 2000)

    def set_gpu_compositing(self, enabled):
        update_settings(gpu_compositing=enabled)
        self.statusBar().showMessage("Saved. Restart the browser to apply.", 4000)

    def apply_theme(self):
        self.setStyleSheet(build_stylesheet(self.palette))
        view = self.current_view()
        if view:
            self.update_security(view.url())

    def clear_permissions(self):
        self.permissions.clear()
        self.statusBar().showMessage("Saved permissions cleared", 3000)

    # ----- cookies -----

    def filter_cookie(self, request):
        """Called by Chromium for each cookie. Returns True to accept it.

        request.thirdParty is True when the cookie belongs to a site other than
        the one the user is viewing (for example, an ad or social widget).
        """
        if self.cookie_policy == "none":
            return False
        if self.cookie_policy == "third" and request.thirdParty:
            return False
        return True

    def set_cookie_policy(self, key):
        self.cookie_policy = key
        label = dict(COOKIE_POLICIES)[key]
        self.statusBar().showMessage(f"Cookie policy: {label}", 3000)

    def on_cookie_added(self, cookie):
        self.cookies[cookie_key(cookie)] = cookie
        self.cookies_changed.emit()
        self.update_blocked_label()

    def on_cookie_removed(self, cookie):
        self.cookies.pop(cookie_key(cookie), None)
        self.cookies_changed.emit()
        self.update_blocked_label()

    def delete_cookie(self, key):
        cookie = self.cookies.get(key)
        if cookie is not None:
            self.cookie_store.deleteCookie(cookie)

    def clear_all_cookies(self):
        answer = QMessageBox.question(
            self, "Clear all cookies",
            "Delete all cookies? You will be signed out of most sites.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.cookie_store.deleteAllCookies()
        self.cookies.clear()
        self.cookies_changed.emit()
        self.update_blocked_label()
        self.statusBar().showMessage("All cookies deleted", 3000)

    def show_cookies(self):
        if self.cookie_dialog is None:
            self.cookie_dialog = CookieDialog(self)
        self.cookie_dialog.show()
        self.cookie_dialog.raise_()
        self.cookie_dialog.activateWindow()

    # ----- permissions -----

    def handle_permission(self, page, origin, feature):
        saved = self.permissions.get(origin.toString(), feature)
        if saved is not None:
            page.setFeaturePermission(origin, feature, saved)
            return

        name = FEATURE_NAMES.get(feature, "a browser feature")
        host = origin.host() or origin.toString()
        answer = QMessageBox.question(
            self, "Permission request",
            f"{host} wants to use {name}.\n\nAllow this site?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        granted = answer == QMessageBox.StandardButton.Yes
        policy = (QWebEnginePage.PermissionPolicy.PermissionGrantedByUser if granted
                  else QWebEnginePage.PermissionPolicy.PermissionDeniedByUser)
        self.permissions.set(origin.toString(), feature, policy)
        page.setFeaturePermission(origin, feature, policy)

    # ----- tabs -----

    def new_tab(self, url=None):
        view = QWebEngineView()
        page = Page(self.profile, view, self.handle_permission)
        view.setPage(page)

        s = view.settings()
        s.setAttribute(QWebEngineSettings.WebAttribute.JavascriptEnabled, True)
        s.setAttribute(QWebEngineSettings.WebAttribute.LocalStorageEnabled, True)
        s.setAttribute(QWebEngineSettings.WebAttribute.AutoLoadImages, True)
        s.setAttribute(QWebEngineSettings.WebAttribute.WebGLEnabled, True)
        s.setAttribute(QWebEngineSettings.WebAttribute.Accelerated2dCanvasEnabled, True)

        view.titleChanged.connect(lambda t, v=view: self.on_title_changed(v, t))
        view.urlChanged.connect(lambda u, v=view: self.on_url_changed(v, u))
        view.loadStarted.connect(lambda v=view: self.on_load_started(v))
        view.loadProgress.connect(lambda p, v=view: self.on_progress(v, p))
        view.iconChanged.connect(lambda ic, v=view: self.on_icon_changed(v, ic))
        page.loadFinished.connect(lambda ok, v=view: self.on_load_finished(v, ok))
        page.linkHovered.connect(lambda link, v=view: self.on_link_hovered(v, link))

        # Add to the page stack first so tab and page indexes always match.
        self.stack.addWidget(view)
        idx = self.tabbar.addTab("New Tab")

        if url:
            view.setUrl(QUrl(normalize_input(url)))
        else:
            self.show_newtab(view)

        self.tabbar.setCurrentIndex(idx)
        if not url:
            self.omnibox.setFocus()
        return view

    def show_newtab(self, view):
        view.setHtml(newtab_html(self.palette), QUrl("about:blank"))

    def close_tab(self, idx):
        if idx < 0 or idx >= self.stack.count():
            return
        view = self.stack.widget(idx)
        if view is self.devtools_target:
            self.detach_devtools()
        self.stack.removeWidget(view)       # remove the page first, then the tab
        self.tabbar.removeTab(idx)
        view.page().setLifecycleState(QWebEnginePage.LifecycleState.Active)
        view.deleteLater()
        if self.tabbar.count() == 0:
            self.new_tab()

    def close_current_tab(self):
        if self.tabbar.count():
            self.close_tab(self.tabbar.currentIndex())

    def on_tab_changed(self, idx):
        if idx < 0 or idx >= self.stack.count():
            return
        self.stack.setCurrentIndex(idx)
        # Freeze background tabs so they stop using CPU.
        for i in range(self.stack.count()):
            state = (QWebEnginePage.LifecycleState.Active if i == idx
                     else QWebEnginePage.LifecycleState.Frozen)
            self.stack.widget(i).page().setLifecycleState(state)

        view = self.stack.widget(idx)
        # Keep developer tools following the active tab.
        if self.devtools_window is not None and self.devtools_window.isVisible():
            self.attach_devtools(view)
        self.progress.hide()
        self.set_omnibox_text(view.url())
        self.update_security(view.url())
        self.update_nav_state(view)
        self.setWindowTitle(f"{self.tabbar.tabText(idx)} - {APP_NAME}")
        self.update_blocked_label()

    # ----- per-view signals -----

    def on_title_changed(self, view, title):
        idx = self.stack.indexOf(view)
        if idx < 0:
            return
        label = title or "New Tab"
        self.tabbar.setTabText(idx, label)
        self.tabbar.setTabToolTip(idx, label)
        if view is self.current_view():
            self.setWindowTitle(f"{label} - {APP_NAME}")

    def on_icon_changed(self, view, icon):
        idx = self.stack.indexOf(view)
        if idx >= 0:
            self.tabbar.setTabIcon(idx, icon)

    def on_url_changed(self, view, url):
        if view is self.current_view():
            self.set_omnibox_text(url)
            self.update_security(url)
        self.update_nav_state(view)

    def set_omnibox_text(self, url):
        text = "" if url.scheme() == "about" else url.toString()
        self.omnibox.setText(text)
        self.omnibox.setCursorPosition(0)

    def update_security(self, url):
        color = self.palette["text"] if url.scheme() == "https" else self.palette["muted"]
        if url.scheme() == "https":
            self.security_act.setIcon(lock_icon(color))
            self.security_act.setToolTip("Connection is secure")
        elif url.scheme() == "about" or not url.scheme():
            self.security_act.setIcon(QIcon())
            self.security_act.setToolTip("")
        else:
            self.security_act.setIcon(info_icon(color))
            self.security_act.setToolTip("Not secure")

    def on_load_started(self, view):
        if view is self.current_view():
            self.progress.setValue(0)
            self.progress.show()
            self.statusBar().showMessage("Loading…")

    def on_progress(self, view, percent):
        if view is not self.current_view():
            return
        self.progress.setValue(percent)
        if percent >= 100:
            self.progress.hide()
            self.statusBar().showMessage("Done", 1500)

    def on_link_hovered(self, view, link):
        if view is self.current_view():
            if link:
                self.statusBar().showMessage(link)
            else:
                self.statusBar().clearMessage()

    def on_load_finished(self, view, ok):
        url = view.url().toString()
        if DEBUG:
            print(f"[load] {'OK' if ok else 'FAILED'}: {url}", file=sys.stderr)
        if not ok:
            view.setHtml(
                "<body style='font-family:Segoe UI,sans-serif;padding:48px;color:#202124'>"
                "<h2 style='font-weight:500'>This page can't be reached</h2>"
                f"<p>{url}</p>"
                "<p>Check your internet connection, proxy, firewall, or antivirus settings.</p>"
                "</body>", QUrl(url))
        if view is self.current_view():
            self.progress.hide()
        self.update_nav_state(view)
        self.update_blocked_label()

    def update_nav_state(self, view):
        if view is not self.current_view():
            return
        history = view.history()
        self.back_btn.setEnabled(history.canGoBack())
        self.fwd_btn.setEnabled(history.canGoForward())

    def update_blocked_label(self):
        ads = f"{self.adblocker.blocked} blocked" if self.adblocker.enabled else "Ads allowed"
        n = len(self.cookies)
        self.blocked_label.setText(f"{ads} · {n} cookie{'s' if n != 1 else ''}")

    def navigate_from_bar(self):
        url = normalize_input(self.omnibox.text())
        view = self.current_view()
        if url and view:
            view.setUrl(QUrl(url))

    # ----- closing -----

    def closeEvent(self, event):
        """Close pages and the profile in order so Chromium writes cookies to disk."""
        self.detach_devtools()
        if self.devtools_window is not None:
            self.devtools_window.close()
        if self.cookie_dialog is not None:
            self.cookie_dialog.close()

        while self.stack.count():
            view = self.stack.widget(0)
            self.stack.removeWidget(view)
            view.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

        self.cookie_store.loadAllCookies  # keep the store referenced until flushed
        self.profile.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        super().closeEvent(event)


if __name__ == "__main__":
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setStyle("Fusion")

    icon = QIcon(ICON_PATH)
    if not icon.isNull():
        app.setWindowIcon(icon)

    window = Browser()
    if not icon.isNull():
        window.setWindowIcon(icon)
    window.show()
    sys.exit(app.exec())