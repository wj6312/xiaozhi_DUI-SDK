#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
DUI 授权绕过补丁 - libsair_asr.so 二进制补丁工具

用法:
  python patch_libsair_asr.py <原始libsair_asr.so> [输出路径]

功能:
  对 libsair_asr.so 的授权校验指令打 4 字节补丁，
  将条件跳转指令替换为 NOP (MOV R0, R0)，
  使授权校验函数直接返回成功。

原理:
  原始 4 字节 (偏移 8816, 0-based, 小端序): 49 03 00 1A = 0x1A000349
    → ARM 条件跳转指令 (auth check branch)
  补丁 4 字节:                              00 00 A0 E1 = 0xE1A00000
    → ARM NOP 等价指令 (MOV R0, R0, always)

验证:
  补丁后 MD5 应为 abd002f7a873d03860933588f6e08572 (19,300 字节)
"""

import sys
import hashlib
import struct

# 补丁参数
PATCH_OFFSET = 8816  # 0-based 偏移
ORIGINAL_BYTES = bytes([0x49, 0x03, 0x00, 0x1A])  # 原始 4 字节
PATCHED_BYTES = bytes([0x00, 0x00, 0xA0, 0xE1])   # 补丁 4 字节 (NOP)
EXPECTED_MD5 = "abd002f7a873d03860933588f6e08572"


def patch(input_path, output_path=None):
    if output_path is None:
        output_path = input_path  # 原地补丁

    with open(input_path, 'rb') as f:
        data = bytearray(f.read())

    size = len(data)
    if size != 19300:
        print("WARNING: 文件大小 %d != 19300, 偏移可能不准" % size)

    # 检查原始字节
    actual = bytes(data[PATCH_OFFSET:PATCH_OFFSET + 4])
    if actual == PATCHED_BYTES:
        print("已补丁过 (MD5=%s), 跳过" % hashlib.md5(bytes(data)).hexdigest())
        return
    if actual != ORIGINAL_BYTES:
        print("ERROR: 偏移 %d 处字节 %s != 原始 %s" % (
            PATCH_OFFSET,
            actual.hex(),
            ORIGINAL_BYTES.hex()))
        print("请确认文件是否为原始 libsair_asr.so")
        sys.exit(1)

    # 应用补丁
    data[PATCH_OFFSET:PATCH_OFFSET + 4] = PATCHED_BYTES

    with open(output_path, 'wb') as f:
        f.write(data)

    md5 = hashlib.md5(bytes(data)).hexdigest()
    print("补丁完成: %s" % output_path)
    print("  大小: %d 字节" % len(data))
    print("  MD5:  %s" % md5)
    if md5 == EXPECTED_MD5:
        print("  MD5 校验通过 ✓")
    else:
        print("  WARNING: MD5 不匹配预期 %s" % EXPECTED_MD5)


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    patch(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
