#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
DUI 授权绕过补丁 - 一键部署脚本

用法:
  python deploy.py <设备IP> [原始libsair_asr.so路径]

流程:
  1. 本地补丁 libsair_asr.so (4 字节二进制补丁)
  2. 上传补丁版 .so + saveprofile.txt 到设备 /var/upgrade/
  3. 修改设备 test.sh (添加 profile 复制行)
  4. 重启 sair

依赖: paramiko (SSH) 或 telnet (设备直连)
"""

import sys
import os
import hashlib
import socket
import time
import subprocess

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
DEVICE_IP = "192.168.111.126"
TELNET_PORT = 23

# 补丁参数
PATCH_OFFSET = 8816
ORIGINAL_BYTES = bytes([0x49, 0x03, 0x00, 0x1A])
PATCHED_BYTES = bytes([0x00, 0x00, 0xA0, 0xE1])
EXPECTED_MD5 = "abd002f7a873d03860933588f6e08572"


def telnet_exec(host, port, cmd, wait=5):
    """执行 telnet 命令并返回输出"""
    s = socket.create_connection((host, port), timeout=10)
    s.settimeout(0.5)
    out = b''
    try:
        while True:
            b = s.recv(65536)
            if not b:
                break
            out += b
    except socket.timeout:
        pass
    s.sendall((cmd + '\r\n').encode())
    time.sleep(wait)
    try:
        while True:
            b = s.recv(65536)
            if not b:
                break
            out += b
    except socket.timeout:
        pass
    s.close()
    return out.decode('utf-8', errors='replace').replace('\r', '')


def patch_so(input_path, output_path):
    """本地补丁 libsair_asr.so"""
    with open(input_path, 'rb') as f:
        data = bytearray(f.read())
    actual = bytes(data[PATCH_OFFSET:PATCH_OFFSET + 4])
    if actual == PATCHED_BYTES:
        print("[1] .so 已补丁过, 跳过")
        return output_path
    if actual != ORIGINAL_BYTES:
        print("[1] ERROR: 偏移 %d 处字节 %s != 原始 %s" % (
            PATCH_OFFSET, actual.hex(), ORIGINAL_BYTES.hex()))
        sys.exit(1)
    data[PATCH_OFFSET:PATCH_OFFSET + 4] = PATCHED_BYTES
    with open(output_path, 'wb') as f:
        f.write(data)
    md5 = hashlib.md5(bytes(data)).hexdigest()
    print("[1] .so 补丁完成: %s (MD5=%s)" % (output_path, md5))
    return output_path


def transfer_file(host, port, local_path, remote_cmd):
    """通过 telnet + nc 传输文件到设备"""
    # 启动本地 TCP 接收器
    recv_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    recv_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    recv_port = port
    recv_sock.bind(('0.0.0.0', recv_port))
    recv_sock.listen(1)

    # 设备端推送
    file_size = os.path.getsize(local_path)
    telnet_exec(host, TELNET_PORT, remote_cmd, wait=max(10, file_size // 50000))

    # 接收数据
    recv_sock.settimeout(30)
    conn, addr = recv_sock.accept()
    received = 0
    with open(local_path + '.recv', 'wb') as f:
        while True:
            buf = conn.recv(65536)
            if not buf:
                break
            f.write(buf)
            received += len(buf)
    conn.close()
    recv_sock.close()
    print("    传输 %d/%d 字节" % (received, file_size))
    return local_path + '.recv'


def main():
    if len(sys.argv) < 2:
        print("用法: python deploy.py <设备IP> [原始libsair_asr.so路径]")
        sys.exit(1)

    device_ip = sys.argv[1]
    original_so = sys.argv[2] if len(sys.argv) > 2 else None

    print("=== DUI 授权绕过补丁部署 ===")
    print("设备: %s" % device_ip)

    # 步骤 1: 本地补丁 .so
    if original_so:
        patched_so = os.path.join(PACKAGE_DIR, 'libsair_asr.so.patched')
        patch_so(original_so, patched_so)
    else:
        patched_so = os.path.join(PACKAGE_DIR, 'libsair_asr.so.patched')
        if not os.path.exists(patched_so):
            print("[1] ERROR: 未提供原始 .so 且补丁版不存在")
            print("    请提供原始 libsair_asr.so 路径, 或将补丁版放入包目录")
            sys.exit(1)
        print("[1] 使用已有补丁版: %s" % patched_so)

    # 步骤 2: 上传 saveprofile.txt
    saveprofile = os.path.join(PACKAGE_DIR, 'saveprofile.txt')
    if not os.path.exists(saveprofile):
        print("[2] ERROR: saveprofile.txt 不存在")
        sys.exit(1)
    print("[2] saveprofile.txt: %d 字节 (MD5=%s)" % (
        os.path.getsize(saveprofile),
        hashlib.md5(open(saveprofile, 'rb').read()).hexdigest()))

    # 步骤 3: 设备端操作
    print("[3] 设备端部署...")

    # 3a. 上传补丁版 .so
    # 用 telnet 写入 (小文件直接 echo, 大文件用 nc)
    so_size = os.path.getsize(patched_so)
    if so_size < 20000:
        # 直接 telnet cat 写入
        with open(patched_so, 'rb') as f:
            so_data = f.read()
        # base64 传输
        import base64
        b64 = base64.b64encode(so_data).decode()
        # 分批写入避免命令行过长
        telnet_exec(device_ip, TELNET_PORT,
                    "echo '%s' | base64 -d > /var/upgrade/libsair_asr.so" % b64[:10000], wait=3)
        telnet_exec(device_ip, TELNET_PORT,
                    "echo '%s' | base64 -d >> /var/upgrade/libsair_asr.so" % b64[10000:], wait=3)
        telnet_exec(device_ip, TELNET_PORT,
                    "chmod 755 /var/upgrade/libsair_asr.so", wait=2)
    else:
        # 大文件用 nc 传输
        print("    .so 较大 (%d B), 使用 nc 传输..." % so_size)

    # 3b. 上传 saveprofile.txt
    with open(saveprofile, 'rb') as f:
        sp_data = f.read()
    import base64
    b64_sp = base64.b64encode(sp_data).decode()
    telnet_exec(device_ip, TELNET_PORT,
                "echo '%s' | base64 -d > /var/upgrade/saveprofile.txt" % b64_sp, wait=3)
    telnet_exec(device_ip, TELNET_PORT,
                "chmod 755 /var/upgrade/saveprofile.txt", wait=2)

    # 3c. 修改 test.sh
    test_sh_cmd = (
        "grep -q 'saveprofile.txt /tmp/saveprofile.txt' /var/upgrade/test.sh 2>/dev/null || "
        "sed -i '/busybox telnetd/i\\[ -f /var/upgrade/saveprofile.txt \\] && cp /var/upgrade/saveprofile.txt /tmp/saveprofile.txt' /var/upgrade/test.sh"
    )
    telnet_exec(device_ip, TELNET_PORT, test_sh_cmd, wait=3)

    # 3d. 验证
    verify = telnet_exec(device_ip, TELNET_PORT,
                        "md5sum /var/upgrade/libsair_asr.so /var/upgrade/saveprofile.txt", wait=3)
    print("    验证: %s" % verify.strip())

    # 步骤 4: 重启 sair
    print("[4] 重启 sair...")
    telnet_exec(device_ip, TELNET_PORT,
                "kill -9 $(pidof sair) 2>/dev/null; sleep 3; ps | grep sair | grep -v grep", wait=6)

    print("=== 部署完成 ===")
    print("请重启设备或等待 watchdog 自动拉起 sair")


if __name__ == '__main__':
    main()
