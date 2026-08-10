#!/usr/bin/env bash
# 把 API 金鑰存到只有你讀得到的地方。
#
#   bash tools/setup_api_key.sh              # 存到 $HOME/.trec_api_key
#   bash tools/setup_api_key.sh /path/to/file
#
# 金鑰是你在自己的終端機輸入的：不回顯、不進 shell history、不經過任何人。
# 這支腳本本身不含機密，可以留在 repo 裡。
#
# ⚠️ 這台機器上大家共用 intern 這個 UNIX 帳號。如果 $HOME 是 /home/intern，
#    那裡的檔案 chmod 600 也擋不住組內其他人 —— 因為他們就是同一個使用者。
#    所以要存在你自己的 NIS 帳號家目錄（drwxr-x---），腳本會檢查。
set -euo pipefail

DEST="${1:-$HOME/.trec_api_key}"
DIR="$(dirname "$DEST")"

echo "存放位置：$DEST"
echo

# ── 先擋掉共用帳號 ────────────────────────────────────────────
if [ "$(id -un)" = "intern" ] && [ "$DIR" = "/home/intern" ]; then
  cat <<'MSG'
✗ 這是共用帳號的家目錄。

  組內每個人都是用 intern 登入，所以放在這裡的檔案不管權限設成什麼，
  他們都讀得到 —— chmod 600 擋的是「其他使用者」，而他們跟你是同一個使用者。

  請改用你自己的 NIS 帳號家目錄，例如：
      bash tools/setup_api_key.sh /home/<你的帳號>/.trec_api_key

  先確認那個目錄只有你進得去（應該是 drwxr-x--- 且擁有者是你）：
      ls -ld /home/<你的帳號>
MSG
  exit 1
fi

if [ ! -d "$DIR" ]; then
  echo "✗ 目錄不存在：$DIR"; exit 1
fi

# ── 目錄權限檢查：group / other 不該有 r 或 x ────────────────
PERM="$(stat -c '%a' "$DIR")"
OWNER="$(stat -c '%U' "$DIR")"
if [ "${PERM:1:1}" != "0" ] || [ "${PERM:2:1}" != "0" ]; then
  echo "⚠️  $DIR 的權限是 $PERM（擁有者 $OWNER）—— 別人進得去。"
  echo "    建議先執行：chmod 700 $DIR"
  read -r -p "    還是要繼續嗎？(y/N) " yn
  [ "$yn" = "y" ] || exit 1
fi

# ── 輸入（不回顯、不進 history）────────────────────────────────
echo "貼上金鑰後按 Enter。畫面不會顯示任何字，這是正常的。"
read -r -s -p "OPENAI_API_KEY: " KEY
echo
if [ -z "$KEY" ]; then echo "✗ 沒有輸入，取消。"; exit 1; fi

case "$KEY" in
  sk-*) ;;
  *) echo "⚠️  這看起來不像 OpenAI 的金鑰（通常以 sk- 開頭）。"
     read -r -p "    確定要存嗎？(y/N) " yn; [ "$yn" = "y" ] || exit 1 ;;
esac

# umask 先設好，避免檔案「先被建立成 644、之後才 chmod」的空窗
( umask 077; printf 'export OPENAI_API_KEY=%q\n' "$KEY" > "$DEST" )
chmod 600 "$DEST"
unset KEY

echo
echo "✓ 已寫入 $DEST"
ls -l "$DEST"
echo
cat <<MSG
用法 —— 在你自己的終端機：

    source "$DEST"
    echo \${OPENAI_API_KEY:0:7}...        # 確認讀到了（只印前 7 碼）

之後在同一個 shell 裡跑 pipeline 就行。金鑰只存在那個 shell 的環境變數裡，
不會寫進任何 log，也不會進到 Claude 的對話紀錄。

如果哪天要作廢：
    rm -f "$DEST"
    到 OpenAI 後台把那把金鑰 revoke 掉
MSG
