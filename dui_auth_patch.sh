#!/bin/sh
# DUI 授权绕过 - 设备端补丁脚本
# 在设备 telnet 中执行: sh /var/upgrade/dui_auth_patch.sh
#
# 功能:
#   1. 对 /usr/lib/libsair_asr.so 打 4 字节补丁
#   2. 复制 saveprofile.txt 到 /tmp/
#   3. 修改 test.sh 添加 profile 复制行
#   4. 验证补丁结果

set -e

SO_SRC="/usr/lib/libsair_asr.so"
SO_DST="/var/upgrade/libsair_asr.so"
PROFILE="/var/upgrade/saveprofile.txt"
TEST_SH="/var/upgrade/test.sh"

echo "=== DUI 授权绕过补丁 ==="

# 步骤 1: 复制原始 .so
echo "[1] 复制原始 libsair_asr.so..."
cp "$SO_SRC" "$SO_DST"
chmod 755 "$SO_DST"

# 步骤 2: 打 4 字节补丁 (偏移 8816, 0-based)
# 原始: 49 03 00 1A (ARM 条件跳转)
# 补丁: 00 00 A0 E1 (NOP: MOV R0, R0)
echo "[2] 应用 4 字节补丁..."
printf '\x00\x00\xA0\xE1' | dd of="$SO_DST" bs=1 seek=8816 conv=notrunc 2>/dev/null

# 验证
MD5=$(md5sum "$SO_DST" | cut -d' ' -f1)
echo "    MD5: $MD5"
if [ "$MD5" = "abd002f7a873d03860933588f6e08572" ]; then
    echo "    MD5 校验通过"
else
    echo "    WARNING: MD5 不匹配"
fi

# 步骤 3: 复制 profile
echo "[3] 复制 saveprofile.txt..."
if [ -f "$PROFILE" ]; then
    cp "$PROFILE" /tmp/saveprofile.txt
    echo "    已复制到 /tmp/saveprofile.txt"
else
    echo "    saveprofile.txt 不存在, 跳过"
fi

# 步骤 4: 修改 test.sh
echo "[4] 修改 test.sh..."
if ! grep -q 'saveprofile.txt /tmp/saveprofile.txt' "$TEST_SH" 2>/dev/null; then
    sed -i '/busybox telnetd/i\\[ -f /var/upgrade/saveprofile.txt \\] && cp /var/upgrade/saveprofile.txt /tmp/saveprofile.txt' "$TEST_SH"
    echo "    已添加 profile 复制行"
else
    echo "    test.sh 已包含 profile 复制行, 跳过"
fi

# 步骤 5: 验证
echo "[5] 验证..."
echo "    libsair_asr.so: $(md5sum "$SO_DST" | cut -d' ' -f1)"
echo "    saveprofile.txt: $(md5sum "$PROFILE" 2>/dev/null | cut -d' ' -f1 || echo 'N/A')"
echo "    test.sh: $(grep -c saveprofile "$TEST_SH") 处引用"

echo "=== 补丁完成, 请重启 sair ==="
echo "    kill -9 \$(pidof sair)"
