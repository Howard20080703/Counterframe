// Start the local OBS service and open its private desktop controller.
#define WIN32_LEAN_AND_MEAN
#define UNICODE
#define _UNICODE
#include <windows.h>
#include <winhttp.h>
#include <shellapi.h>
#include <pathcch.h>
#include <shlwapi.h>
#include "resource.h"
#ifndef COUNTERFRAME_BACKGROUND
#define COUNTERFRAME_BACKGROUND 0
#endif

static const WCHAR title[] = L"Counterframe";
static const WCHAR studioWindow[] = L"Counterframe.StudioDesktop.3.3";
static const INTERNET_PORT ports[] = {5091, 5092, 5093};
static const WCHAR *const boards[] = {L"http://127.0.0.1:5091/board", L"http://127.0.0.1:5092/board", L"http://127.0.0.1:5093/board"};
static int selected = -1;

static HANDLE child, browser;
static HWND controller;
static ULONGLONG started, nextHeartbeat, pendingControl;
static FILETIME sessionTime;
static char sessionKey[44];
static BOOL ready, startedForConnection;

enum Message {
    STARTING, OPEN_DESK, REOPEN_DESK, PREVIEW_BOARD, OBS_ADDRESS, CLOSE, SWITCHING, CONNECTED,
    NEED_BROWSER, OPEN_URL, RESTARTED, RECONNECTING, LAUNCH_ERROR, PORT_ERROR, NEED_CHANNEL, SETUP_ERROR, BACKGROUND_ERROR, DIALOG_ERROR
};
static const WCHAR *const messages[][2] = {
    [STARTING] = {L"正在啟動本機服務…", L"Starting the local service…"},
    [OPEN_DESK] = {L"桌面工作台 (&C)", L"Open &workspace"},
    [REOPEN_DESK] = {L"重新開啟工作台 (&C)", L"Reopen &workspace"},
    [PREVIEW_BOARD] = {L"預覽看板 (&B)", L"Preview &board"},
    [OBS_ADDRESS] = {L"OBS 瀏覽器來源網址", L"OBS browser source URL"},
    [CLOSE] = {L"關閉 (&X)", L"&Close"},
    [SWITCHING] = {L"本機服務正在切換，連線後請再開啟工作台。", L"The local service is restarting. Open the workspace when it reconnects."},
    [CONNECTED] = {L"已連線。請在桌面工作台設定頻道、外觀及動畫。", L"Connected. Open the workspace to set up your channel and board."},
    [NEED_BROWSER] = {L"桌面工作台需要已安裝的 Microsoft Edge 或 Google Chrome。", L"Install Microsoft Edge or Google Chrome to open the workspace."},
    [OPEN_URL] = {L"請在瀏覽器開啟視窗中的網址。", L"Open the URL shown here in your browser."},
    [RESTARTED] = {L"本機服務已重新啟動，請按「重新開啟工作台」連接新工作階段。", L"The local service restarted. Select Reopen workspace to reconnect."},
    [RECONNECTING] = {L"正在重新連接本機服務…", L"Reconnecting to the local service…"},
    [LAUNCH_ERROR] = {L"啟動失敗。請完整解壓縮 ZIP，再開啟 Counterframe.exe。", L"Extract the entire ZIP, then open Counterframe.exe again."},
    [PORT_ERROR] = {L"工作台無法連線。請確認 5091 至 5093 至少有一個連接埠可供使用，再重新開啟。", L"Cannot connect. Free one of the local ports 5091–5093, then reopen Counterframe."},
    [NEED_CHANNEL] = {L"請先儲存 YouTube 頻道。現在要開啟 Counterframe 工作台嗎？", L"Save a YouTube channel first. Open the Counterframe workspace now?"},
    [SETUP_ERROR] = {L"請完整解壓縮後開啟 Counterframe.exe 設定頻道。", L"Extract the entire ZIP, then open Counterframe.exe to set up your channel."},
    [BACKGROUND_ERROR] = {L"背景服務無法啟動。請完整解壓縮 ZIP，再開啟 Counterframe.exe 檢查本機連線。", L"Could not start the background service. Extract the ZIP and open Counterframe.exe."},
    [DIALOG_ERROR] = {L"無法開啟控制視窗。", L"Could not open the Counterframe launcher."},
};

static BOOL english;
static enum Message statusMessage = STARTING, controlMessage = OPEN_DESK;
static ULONGLONG nextLanguageCheck;

static const WCHAR *ui(enum Message m) { return messages[m][english ? 1 : 0]; }

static int notice(HWND owner, const WCHAR *body, const WCHAR *caption, UINT flags) {
    LANGID language = english ? MAKELANGID(LANG_ENGLISH, SUBLANG_ENGLISH_US)
                              : MAKELANGID(LANG_CHINESE, SUBLANG_CHINESE_TRADITIONAL);
    return MessageBoxExW(owner, body, caption, flags, language);
}

static void showStatus(HWND win, enum Message m) {
    statusMessage = m;
    SetDlgItemTextW(win, CF_STATUS, ui(m));
}

static void showControl(HWND win, enum Message m) {
    controlMessage = m;
    SetDlgItemTextW(win, CF_CONTROL, ui(m));
}

static BOOL headerEquals(HINTERNET request, const WCHAR *key, const WCHAR *expected) {
    WCHAR value[32] = {0};
    DWORD size = sizeof value;
    return WinHttpQueryHeaders(request, WINHTTP_QUERY_CUSTOM, key, value, &size, NULL)
           && lstrcmpW(value, expected) == 0;
}

static BOOL healthy(INTERNET_PORT port) {
    BOOL result = FALSE;
    HINTERNET session = WinHttpOpen(title, WINHTTP_ACCESS_TYPE_NO_PROXY, NULL, NULL, 0);
    if (!session) return 0;
    WinHttpSetTimeouts(session, 500, 500, 500, 500);
    HINTERNET server = WinHttpConnect(session, L"127.0.0.1", port, 0);
    HINTERNET request = server ? WinHttpOpenRequest(server, L"GET", L"/api/health",
                                                    NULL, NULL, NULL, 0) : NULL;
    DWORD disable = WINHTTP_DISABLE_REDIRECTS;
    if (request && WinHttpSetOption(request, WINHTTP_OPTION_DISABLE_FEATURE, &disable, sizeof disable) &&
        WinHttpSendRequest(request, NULL, 0, NULL, 0, 0, 0) && WinHttpReceiveResponse(request, NULL)) {
        DWORD status = 0, statusSize = sizeof status;
        result = WinHttpQueryHeaders(request, WINHTTP_QUERY_STATUS_CODE | WINHTTP_QUERY_FLAG_NUMBER,
                                      NULL, &status, &statusSize, NULL) && status == 200 &&
                  headerEquals(request, L"X-Counterframe", L"local-board") &&
                  headerEquals(request, L"X-Counterframe-Desktop", L"3.3");
    }
    if (request) WinHttpCloseHandle(request);
    if (server) WinHttpCloseHandle(server);
    WinHttpCloseHandle(session);
    return result;
}

static BOOL startServer(BOOL background) {
    static WCHAR base[32768], python[32768], app[32768];
    DWORD len = GetModuleFileNameW(NULL, base, ARRAYSIZE(base));
    if (!len || len == ARRAYSIZE(base) || FAILED(PathCchRemoveFileSpec(base, ARRAYSIZE(base))) ||
        FAILED(PathCchCombineEx(python, ARRAYSIZE(python), base, L"runtime\\pythonw.exe", PATHCCH_ALLOW_LONG_PATHS)) ||
        FAILED(PathCchCombineEx(app, ARRAYSIZE(app), base, L"app", PATHCCH_ALLOW_LONG_PATHS))) return FALSE;
    WCHAR normal[] = L"pythonw.exe -B counter.py --desktop --no-open";
    WCHAR silent[] = L"pythonw.exe -B counter.py --background --desktop --no-open";
    STARTUPINFOW startup = {.cb = sizeof startup};
    PROCESS_INFORMATION process = {0};
    if (!CreateProcessW(python, background ? silent : normal, NULL, NULL, FALSE, CREATE_NO_WINDOW,
                        NULL, app, &startup, &process)) return FALSE;
    CloseHandle(process.hThread);
    child = process.hProcess;
    started = GetTickCount64();
    return TRUE;
}

static BOOL dataPath(WCHAR *path, size_t size, const WCHAR *name) {
    static WCHAR base[32768];
    DWORD length = GetEnvironmentVariableW(L"COUNTERFRAME_DATA_DIR", base, ARRAYSIZE(base));
    if (!length) {
        length = GetEnvironmentVariableW(L"LOCALAPPDATA", base, ARRAYSIZE(base));
        if (!length || length >= ARRAYSIZE(base) ||
            FAILED(PathCchAppendEx(base, ARRAYSIZE(base), L"Counterframe", PATHCCH_ALLOW_LONG_PATHS))) return FALSE;
    } else if (length >= ARRAYSIZE(base)) return FALSE;
    if (FAILED(PathCchAppendEx(base, ARRAYSIZE(base), L"studio-desktop-3.3", PATHCCH_ALLOW_LONG_PATHS))) return FALSE;
    return SUCCEEDED(PathCchCombineEx(path, size, base, name, PATHCCH_ALLOW_LONG_PATHS));
}

static BOOL systemEnglish(void) {
    WCHAR tags[512];
    ULONG count = 0, length = ARRAYSIZE(tags);
    if (GetUserPreferredUILanguages(MUI_LANGUAGE_NAME, &count, tags, &length)) {
        for (const WCHAR *tag = tags; *tag; tag += lstrlenW(tag) + 1) {
            if (lstrlenW(tag) < 2 || (tag[2] && tag[2] != L'-')) continue;
            if (CompareStringOrdinal(tag, 2, L"zh", 2, TRUE) == CSTR_EQUAL) return FALSE;
            if (CompareStringOrdinal(tag, 2, L"en", 2, TRUE) == CSTR_EQUAL) return TRUE;
        }
        return TRUE;
    }
    return PRIMARYLANGID(GetUserDefaultUILanguage()) != LANG_CHINESE;
}

static BOOL useEnglish(void) {
    BOOL system = systemEnglish();
    static WCHAR path[32768];
    if (!dataPath(path, ARRAYSIZE(path), L"interface.json")) return system;
    HANDLE file = CreateFileW(path, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_DELETE, NULL,
                              OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL);
    if (file == INVALID_HANDLE_VALUE) return system;
    // The service writes two short ASCII enum values as a JSON object.
    char json[256];
    DWORD count = 0;
    BOOL ok = ReadFile(file, json, sizeof json, &count, NULL);
    CloseHandle(file);
    if (!ok || count >= sizeof json) return system;
    DWORD n = 0;
    for (DWORD i = 0; i < count; ++i) {
        if (json[i] != ' ' && json[i] != '\t' && json[i] != '\r' && json[i] != '\n') json[n++] = json[i];
    }
    json[n] = 0;
    if (StrStrA(json, "\"language\":\"en\"")) return TRUE;
    if (StrStrA(json, "\"language\":\"zh-Hant\"")) return FALSE;
    return system;
}

static void refreshLanguage(HWND win, BOOL force) {
    ULONGLONG now = GetTickCount64();
    if (!force && now < nextLanguageCheck) return;
    nextLanguageCheck = now + 2000;
    BOOL next = useEnglish();
    if (!force && next == english) return;
    english = next;
    SetDlgItemTextW(win, CF_STATUS, ui(statusMessage));
    SetDlgItemTextW(win, CF_CONTROL, ui(controlMessage));
    SetDlgItemTextW(win, CF_BOARD, ui(PREVIEW_BOARD));
    SetDlgItemTextW(win, CF_ADDRESS_LABEL, ui(OBS_ADDRESS));
    SetDlgItemTextW(win, IDCANCEL, ui(CLOSE));
}

static BOOL readSetting(const WCHAR *name, void *buffer, DWORD expected, FILETIME *modified) {
    static WCHAR path[32768];
    if (!dataPath(path, ARRAYSIZE(path), name)) return FALSE;
    HANDLE file = CreateFileW(path, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_DELETE, NULL,
                              OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL);
    if (file == INVALID_HANDLE_VALUE) return FALSE;
    DWORD count = 0;
    LARGE_INTEGER length;
    BOOL valid = GetFileSizeEx(file, &length) && length.QuadPart == expected &&
                 ReadFile(file, buffer, expected, &count, NULL) && count == expected &&
                 (!modified || GetFileTime(file, NULL, NULL, modified));
    CloseHandle(file);
    return valid;
}

static INTERNET_PORT storedPort(void) {
    char buf[5];
    if (!readSetting(L"port.json", buf, 4, NULL) || buf[0] != '5' || buf[1] != '0' || buf[2] != '9' ||
        buf[3] < '1' || buf[3] > '3') return 0;
    return (INTERNET_PORT)(5090 + buf[3] - '0');
}

static BOOL controlArgs(WCHAR* args, size_t size) {
    static WCHAR profile[32768];
    char bytes[44] = {0};
    if (selected < 0 || !dataPath(profile, ARRAYSIZE(profile), L"browser") ||
        !readSetting(L"control.key", bytes, 43, NULL) || lstrcmpA(bytes, sessionKey) != 0 ||
        storedPort() != ports[selected]) return FALSE;
    WCHAR key[44];
    const DWORD count = 43;
    for (DWORD i = 0; i < count; ++i) {
        char c = bytes[i];
        if (!(c >= 'A' && c <= 'Z') && !(c >= 'a' && c <= 'z') &&
            !(c >= '0' && c <= '9') && c != '-' && c != '_') return FALSE;
        key[i] = (WCHAR)c;
    }
    key[count] = 0;
    const WCHAR prefix[] = L"--no-first-run --disable-sync --disable-extensions --user-data-dir=\"";
    WCHAR launch[96];
    wsprintfW(launch, L"\" --app=http://127.0.0.1:%u/launch/", (unsigned)ports[selected]);
    if (ARRAYSIZE(prefix) + (size_t)lstrlenW(profile) + lstrlenW(launch) + count > size) return FALSE;
    lstrcpyW(args, prefix);
    lstrcatW(args, profile);
    lstrcatW(args, launch);
    lstrcatW(args, key);
    return TRUE;
}

// This hint survives a launcher restart. Check both lifetimes and the exact window before reusing it.
typedef struct { DWORD pid; FILETIME created, session; HWND window; } ControlHint;

static BOOL processCreated(HANDLE process, FILETIME *created) {
    FILETIME exit, kernel, user;
    return GetProcessTimes(process, created, &exit, &kernel, &user);
}

static void rememberControl(HWND win) {
    static WCHAR path[32768];
    ControlHint hint = { .pid = GetProcessId(browser), .session = sessionTime, .window = win };
    if (!processCreated(browser, &hint.created) || !dataPath(path, ARRAYSIZE(path), L"controller.bin")) return;
    HANDLE file = CreateFileW(path, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
    if (file == INVALID_HANDLE_VALUE) return;
    DWORD count;
    WriteFile(file, &hint, sizeof hint, &count, NULL);
    CloseHandle(file);
}

static void restoreControl(void) {
    ControlHint hint;
    FILETIME created;
    if (!readSetting(L"controller.bin", &hint, sizeof hint, NULL) || CompareFileTime(&hint.session, &sessionTime)) return;
    HANDLE process = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION | SYNCHRONIZE, FALSE, hint.pid);
    if (!process) return;
    if (processCreated(process, &created) && !CompareFileTime(&hint.created, &created)) {
        browser = process;
        controller = hint.window;
    } else CloseHandle(process);
}

static BOOL CALLBACK findControl(HWND win, LPARAM result) {
    DWORD pid = 0;
    GetWindowThreadProcessId(win, &pid);
    if (!IsWindowVisible(win) || GetProcessId(browser) != pid) return TRUE;
    WCHAR kind[48], text[128];
    static const WCHAR *const pageTitles[] = {L"Counterframe · 直播工作台", L"Counterframe · Live workspace"};
    if (!GetClassNameW(win, kind, ARRAYSIZE(kind)) || lstrcmpW(kind, L"Chrome_WidgetWin_1") ||
        !GetWindowTextW(win, text, ARRAYSIZE(text))) return TRUE;
    BOOL match = FALSE;
    for (DWORD i = 0; i < ARRAYSIZE(pageTitles); ++i) {
        int len = lstrlenW(pageTitles[i]);
        if (lstrlenW(text) >= len && CompareStringOrdinal(text, len, pageTitles[i], len, FALSE) == CSTR_EQUAL) {
            match = TRUE;
            break;
        }
    }
    if (!match) return TRUE;
    *(HWND *)result = win;
    return FALSE;
}

static HWND existingControl(void) {
    HWND win = NULL;
    if (!browser || WaitForSingleObject(browser, 0) != WAIT_TIMEOUT) return NULL;
    if (controller) findControl(controller, (LPARAM)&win);
    else {
        EnumWindows(findControl, (LPARAM)&win);
        if (win) { controller = win; rememberControl(win); }
    }
    return win;
}

static void activate(HWND win) {
    if (IsIconic(win)) ShowWindow(win, SW_RESTORE);
    SetForegroundWindow(win);
}

// The private controller uses its own app-mode profile. Board links use the user's browser.
static void openPage(HWND win, const WCHAR *url) {
    static const WCHAR *keys[] = {
        L"Software\\Microsoft\\Windows\\CurrentVersion\\App Paths\\chrome.exe",
        L"Software\\Microsoft\\Windows\\CurrentVersion\\App Paths\\msedge.exe"
    };
    const HKEY hives[] = {HKEY_CURRENT_USER, HKEY_LOCAL_MACHINE};
    static WCHAR exe[32768], args[32768];
    if (!url) {
        HWND existing = existingControl();
        if (existing) { activate(existing); return; }
        if (GetTickCount64() < pendingControl) return;
        if (!controlArgs(args, ARRAYSIZE(args))) {
            showStatus(win, SWITCHING);
            nextHeartbeat = 0;
            return;
        }
    }
    for (int i = 0; i < 2; ++i) {
        for (int j = 0; j < 2; ++j) {
            for (int view = 0; view < 2; ++view) {
                DWORD size = sizeof exe;
                DWORD flags = RRF_RT_REG_SZ | (view ? RRF_SUBKEY_WOW6432KEY : RRF_SUBKEY_WOW6464KEY);
                if (RegGetValueW(hives[j], keys[i], NULL, flags, NULL, exe, &size) != ERROR_SUCCESS ||
                    GetFileAttributesW(exe) == INVALID_FILE_ATTRIBUTES) continue;
                if (url) {
                    if ((INT_PTR)ShellExecuteW(win, L"open", exe, url, NULL, SW_SHOWNORMAL) > 32) return;
                } else {
                    SHELLEXECUTEINFOW launch = {.cbSize = sizeof launch, .fMask = SEE_MASK_NOCLOSEPROCESS,
                        .hwnd = win, .lpVerb = L"open", .lpFile = exe, .lpParameters = args, .nShow = SW_SHOWNORMAL};
                    FILETIME before, created;
                    GetSystemTimePreciseAsFileTime(&before);
                    if (ShellExecuteExW(&launch)) {
                        if (browser) CloseHandle(browser);
                        browser = launch.hProcess;
                        if (browser && (!processCreated(browser, &created) || CompareFileTime(&created, &before) < 0)) {
                            CloseHandle(browser);
                            browser = NULL;
                        }
                        controller = NULL;
                        pendingControl = GetTickCount64() + 5000;
                        showControl(win, OPEN_DESK);
                        showStatus(win, CONNECTED);
                        return;
                    }
                }
            }
        }
    }
    if (!url) notice(win, ui(NEED_BROWSER), title, MB_ICONWARNING);
    else if ((INT_PTR)ShellExecuteW(win, L"open", url, NULL, NULL, SW_SHOWNORMAL) <= 32)
        notice(win, ui(OPEN_URL), title, MB_ICONWARNING);
}

static void failed(HWND win, enum Message reason) {
    KillTimer(win, 1);
    showStatus(win, reason);
    EnableWindow(GetDlgItem(win, CF_CONTROL), FALSE);
    EnableWindow(GetDlgItem(win, CF_BOARD), FALSE);
}

static void checkServer(HWND win) {
    ULONGLONG now = GetTickCount64();
    if (ready && pendingControl && now < pendingControl && existingControl()) pendingControl = 0;
    if (ready && now < nextHeartbeat) return;
    INTERNET_PORT expected = storedPort();
    char key[44] = {0};
    FILETIME modified;
    for (int i = 0; i < (int)ARRAYSIZE(ports); ++i) {
        if (ports[i] != expected || !healthy(ports[i]) || !readSetting(L"control.key", key, 43, &modified)) continue;
        BOOL first = !sessionKey[0];
        BOOL changed = selected != i || lstrcmpA(sessionKey, key) != 0;
        nextHeartbeat = now + 20000;
        if (ready && !changed) return;
        if (changed) {
            if (browser) { CloseHandle(browser); browser = NULL; }
            controller = NULL;
            pendingControl = 0;
            lstrcpyA(sessionKey, key);
            sessionTime = modified;
            restoreControl();
        }
        selected = i;
        ready = TRUE;
        startedForConnection = FALSE;
        EnableWindow(GetDlgItem(win, CF_CONTROL), TRUE);
        EnableWindow(GetDlgItem(win, CF_BOARD), TRUE);
        SetDlgItemTextW(win, CF_ADDRESS, boards[i]);
        if (changed && !first) {
            showControl(win, REOPEN_DESK);
            showStatus(win, RESTARTED);
        } else {
            showStatus(win, CONNECTED);
            if (first) {
                HWND existing = existingControl();
                if (existing) activate(existing);
                else if (child && WaitForSingleObject(child, 0) == WAIT_TIMEOUT) openPage(win, NULL);
            }
        }
        return;
    }
    if (ready) {
        ready = FALSE;
        started = now;
        EnableWindow(GetDlgItem(win, CF_CONTROL), FALSE);
        EnableWindow(GetDlgItem(win, CF_BOARD), FALSE);
        showStatus(win, RECONNECTING);
    }
    if (child && WaitForSingleObject(child, 0) == WAIT_OBJECT_0) {
        CloseHandle(child);
        child = NULL;
    }
    if (!child) {
        if (!startedForConnection) {
            if (sessionKey[0] && now - started < 3000) return;
            if (!startServer(FALSE)) failed(win, LAUNCH_ERROR);
            else startedForConnection = TRUE;
        }
    }
    if ((child || startedForConnection) && GetTickCount64() - started > 60000) {
        failed(win, PORT_ERROR);
    }
}

static INT_PTR CALLBACK dialog(HWND win, UINT msg, WPARAM wp, LPARAM lp) {
    (void)lp;
    switch (msg) {
        case WM_INITDIALOG:
            refreshLanguage(win, TRUE);
            SetPropW(win, studioWindow, (HANDLE)(INT_PTR)1);
            SendMessageW(win, WM_SETICON, ICON_BIG, (LPARAM)LoadIconW(GetModuleHandleW(NULL), MAKEINTRESOURCEW(1)));
            SetTimer(win, 1, 500, NULL);
            return TRUE;
        case WM_TIMER: refreshLanguage(win, FALSE); checkServer(win); return TRUE;
        case WM_SETTINGCHANGE: refreshLanguage(win, TRUE); return TRUE;
        case WM_APP + 1:
            if (ready) {
                nextHeartbeat = 0;
                checkServer(win);
                HWND existing = ready ? existingControl() : NULL;
                if (existing) { activate(existing); return TRUE; }
            }
            activate(win);
            return TRUE;
        case WM_COMMAND:
            switch (LOWORD(wp)) {
                case CF_CONTROL:
                    nextHeartbeat = 0;
                    checkServer(win);
                    if (ready) openPage(win, NULL);
                    return TRUE;
                case CF_BOARD: if (ready) openPage(win, boards[selected]); return TRUE;
                case IDCANCEL: EndDialog(win, 0); return TRUE;
            }
            break;
        case WM_CLOSE: EndDialog(win, 0); return TRUE;
        case WM_DESTROY: RemovePropW(win, studioWindow); return FALSE;
    }
    return FALSE;
}

static BOOL CALLBACK findWorkspace(HWND win, LPARAM target) {
    if (!GetPropW(win, studioWindow)) return TRUE;
    *(HWND *)target = win;
    return FALSE;
}

static DWORD startBackground(void) {
    HANDLE mutex = CreateMutexW(NULL, FALSE, L"Local\\CounterframeBackgroundV33");
    if (mutex && GetLastError() == ERROR_ALREADY_EXISTS) { CloseHandle(mutex); return 0; }
    DWORD status = 1;
    char before[44] = {0}, current[44] = {0};
    readSetting(L"control.key", before, 43, NULL);
    if (startServer(TRUE)) {
        // A new owner writes a fresh key. An existing owner handles the request and returns its result.
        while (WaitForSingleObject(child, 300) == WAIT_TIMEOUT && GetTickCount64() - started < 60000) {
            INTERNET_PORT port = storedPort();
            if (port && readSetting(L"control.key", current, 43, NULL) && lstrcmpA(current, before)
                && healthy(port)) break;
        }
        if (GetExitCodeProcess(child, &status) && status == STILL_ACTIVE) status = 0;
        CloseHandle(child);
    }
    if (status == 3) {
        if (notice(NULL, ui(NEED_CHANNEL),
                        title, MB_YESNO | MB_ICONINFORMATION) == IDYES) {
            static WCHAR mainApp[32768];
            DWORD len = GetModuleFileNameW(NULL, mainApp, ARRAYSIZE(mainApp));
            if (!len || len >= ARRAYSIZE(mainApp) || FAILED(PathCchRemoveFileSpec(mainApp, ARRAYSIZE(mainApp))) ||
                FAILED(PathCchAppendEx(mainApp, ARRAYSIZE(mainApp), L"Counterframe.exe", PATHCCH_ALLOW_LONG_PATHS)) ||
                (INT_PTR)ShellExecuteW(NULL, L"open", mainApp, NULL, NULL, SW_SHOWNORMAL) <= 32)
                notice(NULL, ui(SETUP_ERROR), title, MB_ICONWARNING);
        }
    } else if (status != 0) {
        notice(NULL, ui(BACKGROUND_ERROR), title, MB_ICONWARNING);
    }
    if (mutex) CloseHandle(mutex);
    return status;
}

void WINAPI WinMainCRTStartup(void) {
    english = useEnglish();
    if (COUNTERFRAME_BACKGROUND) ExitProcess(startBackground());
    HANDLE mutex = CreateMutexW(NULL, FALSE, L"Local\\CounterframeStudioDesktopV33");
    if (mutex && GetLastError() == ERROR_ALREADY_EXISTS) {
        HWND win = NULL;
        for (int i = 0; i < 15 && !win; ++i) {
            EnumWindows(findWorkspace, (LPARAM)&win);
            if (!win) Sleep(100);
        }
        if (win) {
            DWORD pid;
            GetWindowThreadProcessId(win, &pid);
            AllowSetForegroundWindow(pid);
            PostMessageW(win, WM_APP + 1, 0, 0);
        }
    } else {
        if (DialogBoxParamW(GetModuleHandleW(NULL), MAKEINTRESOURCEW(CF_DIALOG), NULL, dialog, 0) == -1)
            notice(NULL, ui(DIALOG_ERROR), title, MB_ICONERROR);
    }
    if (child) CloseHandle(child);
    if (browser) CloseHandle(browser);
    if (mutex) CloseHandle(mutex);
    ExitProcess(0);
}
