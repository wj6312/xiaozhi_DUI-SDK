# DUI 授权绕过补丁包

> 智伴 1X (GS705B) 小智固件 DUI SDK 授权校验绕过补丁

---

## 背景

DUI SDK 的 ASR 引擎（libsair_asr.so）启动时需向厂商注册服务器
（kiosk.athenamuses.cn）申请设备授权。该服务器已下线，无法在线注册。

本补丁通过修改 libsair_asr.so 的 4 字节授权校验指令为 NOP，
并预置出厂加密 profile，使 DUI SDK 跳过在线授权流程。

---

## 补丁原理

### libsair_asr.so — 4 字节二进制补丁

| 项目 | 值 |
|------|-----|
| 偏移 | 8816 (0-based) |
| 原始字节 | `49 03 00 1A` (0x1A000349) |
| 补丁字节 | `00 00 A0 E1` (0xE1A00000) |
| 原始指令 | ARM 条件跳转（auth check branch） |
| 补丁指令 | ARM NOP 等价（MOV R0, R0, always） |
| 原始 MD5 | 3543714fd4a607be1e9e4db29830859e |
| 补丁 MD5 | abd002f7a873d03860933588f6e08572 |
| 文件大小 | 19,300 字节（不变） |

### saveprofile.txt — 出厂加密 profile

- 252 字节，base64 编码的加密设备 profile
- 从出厂固件中提取，DUI SDK 从 `/tmp/saveprofile.txt` 读取并解密
- MD5: ce17e9cc7ecd2cd72696f179e557d492

### test.sh — 开机 profile 复制

```sh
[ -f /var/upgrade/saveprofile.txt ] && cp /var/upgrade/saveprofile.txt /tmp/saveprofile.txt
```

---

## 文件清单

| 文件 | 说明 |
|------|------|
| patch_libsair_asr.py | Python 补丁工具（本地对 .so 打补丁） |
| deploy.py | Python 一键部署脚本（PC 端，telnet 操作设备） |
| dui_auth_patch.sh | Shell 补丁脚本（设备端直接执行） |
| saveprofile.txt | 出厂加密 profile（252 B） |
| README.md | 本文档 |

---

## 使用方法

### 方法一：设备端直接执行（推荐）

将 `dui_auth_patch.sh` 和 `saveprofile.txt` 上传到设备 `/var/upgrade/`，
然后 telnet 执行：

```sh
sh /var/upgrade/dui_auth_patch.sh
```

脚本会自动完成：复制 .so → 打补丁 → 复制 profile → 修改 test.sh → 验证。

### 方法二：PC 端一键部署

```bash
# 需要原始 libsair_asr.so（从出厂固件备份中提取）
python deploy.py 192.168.111.126 /path/to/original/libsair_asr.so
```

### 方法三：仅本地补丁 .so

```bash
python patch_libsair_asr.py /path/to/original/libsair_asr.so
# 输出: libsair_asr.so.patched (MD5=abd002f7...)
```

然后手动上传补丁版 .so + saveprofile.txt 到设备，修改 test.sh。

---

## 部署后验证

```sh
# 检查 .so MD5
md5sum /var/upgrade/libsair_asr.so
# 期望: abd002f7a873d03860933588f6e08572

# 检查 saveprofile.txt
ls -la /var/upgrade/saveprofile.txt
# 期望: 252 字节

# 检查 test.sh
grep saveprofile /var/upgrade/test.sh
# 期望: 1 行匹配

# 重启 sair
kill -9 $(pidof sair)
# watchdog 会自动拉起新进程
```

---

## 注意事项

- 补丁仅修改 4 字节，不改变文件大小，可逆（恢复原始 4 字节即还原）
- saveprofile.txt 为出厂加密 profile，仅限本设备型号使用
- 恢复原始 .so 即可撤销授权绕过（恢复偏移 8816 的 4 字节为原始值）
- 如需纯净固件，请使用厂商原包，本补丁不适用于其他设备型号
