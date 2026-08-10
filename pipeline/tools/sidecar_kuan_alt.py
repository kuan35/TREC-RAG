#!/usr/bin/env python3
"""用**我們自己的 Codex 帳號**再起一份原作者的 sidecar，不動他正在跑的那個。

為什麼需要這支
--------------
重現 W5Final 需要他 sidecar 的四個端點（/passages、/rerank、/sentence_evidence、/llm），
而我們自己的 tools/sidecar_own.py 只做 /llm 橋接。直接用他 8765 那個又不行 ——
它的 /llm 走預設 CODEX_HOME，那個帳號額度已經用盡（伺服器回的解封時間比截止日還晚）。

他的 sidecar 把 PORT 寫死在 8765，所以這裡不改他的檔案，改成 import 進來、
換一個埠起第二個實例。他的 /llm 是 `subprocess.run(...)` 沒有指定 env，會繼承本行程的
環境變數，所以啟動時設好 CODEX_HOME 就會導到我們自己的憑證。

用法
    CODEX_HOME=/path/to/.codex-you PORT=8767 python3 tools/sidecar_kuan_alt.py

⚠️ 不要在沒有 CODEX_HOME 的情況下跑 —— 那會用到共用的 ~/.codex/auth.json。
"""
import os
import sys
from http.server import ThreadingHTTPServer

KUAN_ROOT = os.environ.get("KUAN_TREC_RAG", "/tmp2/intern/wei/team-copies/kuan/TREC-RAG")

# ── 多帳號輪替 ────────────────────────────────────────────
# CODEX_HOMES 逗號分隔，依序使用；偵測到額度用盡就換下一個，**不會中斷整趟跑**。
# 為什麼需要：一趟 22 題約 200 次呼叫、實測吃掉週用量的 18%，單一帳號常常不夠。
# 額度用完的徵兆是 stderr 出現 usage limit 字樣（伺服器會明講到什麼時候才恢復）。
HOMES = [h.strip() for h in os.environ.get("CODEX_HOMES", os.environ.get("CODEX_HOME", "")).split(",") if h.strip()]
if not HOMES:
    sys.exit("要設 CODEX_HOME 或 CODEX_HOMES，否則會用到共用憑證。見本檔說明。")
for h in HOMES:
    if not os.path.isdir(h):
        sys.exit(f"CODEX_HOME 不存在：{h}")
os.environ["CODEX_HOME"] = HOMES[0]

# ⚠️ 只放「額度真的用盡」才會出現的字樣。
# 曾經把 "429" / "rate limit" / "too many requests" / "quota" 也列進來，結果一次瞬間的
# 暫時性限流就讓它**永久切換帳號** —— 實測祥偉的帳號其實還能用，卻已經切到備援去燒
# 別人剩下的 2% 額度。真正的額度用盡訊息是有解封日期的：
#   "You've hit your usage limit ... try again at Aug 8th, 2026 11:08 PM"
# 暫時性錯誤交給原本的重試邏輯處理，不要動帳號。
QUOTA_MARKERS = ("usage limit", "purchase more credits", "upgrade to pro")

sys.path.insert(0, KUAN_ROOT)
os.chdir(KUAN_ROOT)          # 他的 config.py / load_token() 都相對這裡解析

from src import sidecar      # noqa: E402

PORT = int(os.environ.get("PORT", "8767"))

# ── 推理強度 ──────────────────────────────────────────────
# Codex CLI 吃 `-c model_reasoning_effort=low|medium|high|xhigh`，而且**伺服器端會驗證**
# （亂填 banana 會回 ERROR，不是靜默忽略）—— 所以設了就真的有生效。
# 他的 sidecar 沒有送這個參數，這裡不改他的檔案，改成在 import 之後包一層。
EFFORT = os.environ.get("CODEX_EFFORT", "").strip()
if EFFORT:
    if EFFORT not in ("low", "medium", "high", "xhigh"):
        sys.exit(f"CODEX_EFFORT 只能是 low/medium/high/xhigh，收到：{EFFORT}")
    import subprocess
    _run = subprocess.run

    def _run_with_effort(cmd, *a, **kw):
        # 只動 codex exec 那一條；其他 subprocess（如 Claude CLI）原樣放行。
        if isinstance(cmd, list) and cmd and cmd[0].endswith("codex") and "exec" in cmd:
            cmd = cmd[:2] + ["-c", f"model_reasoning_effort={EFFORT}"] + cmd[2:]
        return _run(cmd, *a, **kw)

    subprocess.run = _run_with_effort
    sidecar.subprocess = subprocess  # 他的 handler 是函式內 import，這行保險用


# ── 額度用盡就換帳號 ──────────────────────────────────────
# 他的 /llm 是 `subprocess.run(...)` 沒有指定 env，會繼承本行程的環境變數，
# 所以換帳號只要改 os.environ["CODEX_HOME"] 再重跑一次那個 subprocess 就好。
# 這裡包一層：回應是空的、而且 stderr 有額度關鍵字時，切到下一個帳號重試。
if len(HOMES) > 1:
    import subprocess
    _run = subprocess.run
    _idx = [0]

    def _run_failover(cmd, *a, **kw):
        if not (isinstance(cmd, list) and cmd and cmd[0].endswith("codex") and "exec" in cmd):
            return _run(cmd, *a, **kw)
        while True:
            proc = _run(cmd, *a, **kw)
            err = (getattr(proc, "stderr", "") or "").lower()
            # 只有「額度用盡」才換帳號。其他錯誤（逾時、暫時性失敗）交給他原本的重試邏輯，
            # 否則一次網路抖動就會把所有帳號一輪燒掉。
            if not any(m in err for m in QUOTA_MARKERS) or _idx[0] + 1 >= len(HOMES):
                return proc
            _idx[0] += 1
            os.environ["CODEX_HOME"] = HOMES[_idx[0]]
            print(f"⚠️ 帳號額度用盡，切換到 {HOMES[_idx[0]]}", flush=True)

    subprocess.run = _run_failover


def main():
    sidecar.get_encoder()    # 先載入 cross-encoder，讓 /health 反映真正的就緒狀態
    print(f"帳號順序：{' → '.join(HOMES)}", flush=True)
    print(f"推理強度：{EFFORT or '（未設定，用 CLI 預設）'}", flush=True)
    print(f"聽 127.0.0.1:{PORT}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", PORT), sidecar.Handler).serve_forever()


if __name__ == "__main__":
    main()
