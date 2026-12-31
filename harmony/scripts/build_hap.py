"""一键构建鸿蒙版 HAP（命令行，无需打开 DevEco Studio）。

用法（项目根目录）：
    .venv/Scripts/python.exe harmony/scripts/build_hap.py            # 仅编译未签名 HAP
    .venv/Scripts/python.exe harmony/scripts/build_hap.py --sign     # 编译 + 本地自签（模拟器/测试用）
    .venv/Scripts/python.exe harmony/scripts/build_hap.py --release  # release 模式编译

流程：
1. 定位 DevEco Studio（环境变量 DEVECO_HOME，或常见安装路径）；
2. hvigor 要求工程路径只含 ASCII 字符：若当前仓库路径含中文，自动把工程复制到
   纯英文临时目录构建（仓库内源码仍是唯一真相源）；
3. 调 hvigorw assembleHap 编译出 entry-default-unsigned.hap；
4. --sign 时用 hap-sign-tool 生成自签三级证书链与调试 profile 并签名（自签包仅用于
   本地模拟器/测试；真机安装请用 DevEco Studio 的自动签名，或已有华为调试证书）；
5. 产物复制到 harmony/dist/。

注意：自签证书与密钥每次构建临时生成，不入库；产物（*.hap）同样不入库。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

HARMONY = Path(__file__).resolve().parents[1]
ROOT = HARMONY.parent

IGNORE = shutil.ignore_patterns(
    ".hvigor", "build", "oh_modules", "node_modules", ".sign", ".sign_local",
    ".idea", "dist", "__pycache__", "*.pyc", ".preview", ".test",
)

DEVECO_CANDIDATES = [
    os.environ.get("DEVECO_HOME", ""),
    r"C:\Program Files\Huawei\DevEco Studio",
    r"D:\Program Files\Huawei\DevEco Studio",
]


def find_deveco() -> Path | None:
    for cand in DEVECO_CANDIDATES:
        if cand:
            p = Path(cand)
            if (p / "tools" / "hvigor" / "bin" / "hvigorw.js").is_file():
                return p
    return None


def is_ascii(path: Path) -> bool:
    return all(ord(ch) < 128 for ch in str(path))


def pick_build_dir() -> Path:
    """工程路径含非 ASCII 时，选择一个纯英文可写目录作为构建副本。"""
    candidates = [
        Path(tempfile.gettempdir()) / "tp_harmony_build",
        Path("C:/tp_harmony_build"),
        Path("D:/tp_harmony_build"),
    ]
    for c in candidates:
        if is_ascii(c):
            try:
                c.mkdir(parents=True, exist_ok=True)
                probe = c / ".write_test"
                probe.write_text("ok", encoding="utf-8")
                probe.unlink()
                return c
            except OSError:
                continue
    raise SystemExit("找不到可用的纯英文构建目录，请设置环境变量 TEMP 为英文路径")


def sync_project(build_dir: Path) -> None:
    """全量同步 harmony/ 到英文构建目录（保留 build_dir/sign 以便复用签名材料）。"""
    if build_dir.exists():
        for child in build_dir.iterdir():
            if child.name == "sign":
                continue
            if child.is_dir():
                shutil.rmtree(child, ignore_errors=True)
            else:
                try:
                    child.unlink()
                except OSError:
                    pass
    build_dir.mkdir(parents=True, exist_ok=True)
    for child in HARMONY.iterdir():
        if child.name in (".hvigor", "build", "dist", ".sign", ".sign_local", ".idea",
                          "oh_modules", "__pycache__"):
            continue
        dst = build_dir / child.name
        if child.is_dir():
            shutil.copytree(child, dst, ignore=IGNORE)
        else:
            shutil.copy2(child, dst)


def build_env(deveco: Path) -> dict[str, str]:
    env = os.environ.copy()
    env["DEVECO_SDK_HOME"] = str(deveco / "sdk")
    env["JAVA_HOME"] = str(deveco / "jbr")
    env["PATH"] = os.pathsep.join([
        str(deveco / "tools" / "node"),
        str(deveco / "jbr" / "bin"),
        env.get("PATH", ""),
    ])
    return env


def run(cmd: list[str], env: dict[str, str], cwd: Path, label: str) -> int:
    print(f"[build_hap] {label}: {' '.join(cmd[:3])} ...")
    proc = subprocess.run(cmd, env=env, cwd=str(cwd))
    return proc.returncode


def read_version() -> str:
    app_json = HARMONY / "AppScope" / "app.json5"
    text = app_json.read_text(encoding="utf-8")
    m = re.search(r'"versionName"\s*:\s*"([^"]+)"', text)
    return m.group(1) if m else "0.0.0"


def java(deveco: Path, jar: Path, args: list[str], env: dict[str, str], cwd: Path) -> bool:
    cmd = [str(deveco / "jbr" / "bin" / "java.exe"), "-jar", str(jar)] + args
    proc = subprocess.run(cmd, env=env, cwd=str(cwd), stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0 or "ERROR" in proc.stdout or "failed" in proc.stdout.lower():
        print(proc.stdout[-1200:])
        return False
    return True


def self_sign(deveco: Path, build_dir: Path, hap_unsigned: Path, env: dict[str, str]) -> Path | None:
    """生成本地自签三级证书链 + 调试 profile，并签名 HAP。"""
    jar = deveco / "sdk" / "default" / "openharmony" / "toolchains" / "lib" / "hap-sign-tool.jar"
    sign_dir = build_dir / "sign"
    sign_dir.mkdir(parents=True, exist_ok=True)
    pwd = "123456"
    ks = ["-keystoreFile", "chain.p12", "-keystorePwd", pwd]
    common = ["-keyPwd", pwd, "-signAlg", "SHA256withECDSA"] + ks

    # 证书链已存在且包含 app/profile 证书时复用（避免每次重建 20 秒）
    if not ((sign_dir / "profile.p7b").is_file() and (sign_dir / "app.cer").is_file()):
        shutil.rmtree(sign_dir, ignore_errors=True)
        sign_dir.mkdir(parents=True, exist_ok=True)
        steps = [
            ["generate-ca", "-keyAlias", "rootKey", "-keyAlg", "ECC", "-keySize", "NIST-P-256",
             "-subject", "C=CN,O=Test,OU=Test,CN=Root CA", "-basicConstraintsPathLen", "4",
             "-validity", "3650", "-outFile", "root.cer"] + common,
            ["generate-ca", "-keyAlias", "subKey", "-keyAlg", "ECC", "-keySize", "NIST-P-256",
             "-issuer", "C=CN,O=Test,OU=Test,CN=Root CA", "-issuerKeyAlias", "rootKey",
             "-issuerKeyPwd", pwd, "-subject", "C=CN,O=Test,OU=Test,CN=Sub CA",
             "-basicConstraintsPathLen", "1", "-validity", "3650", "-outFile", "sub.cer"] + common,
            ["generate-keypair", "-keyAlias", "appKey", "-keyPwd", pwd, "-keyAlg", "ECC",
             "-keySize", "NIST-P-256"] + ks,
            ["generate-keypair", "-keyAlias", "profileKey", "-keyPwd", pwd, "-keyAlg", "ECC",
             "-keySize", "NIST-P-256"] + ks,
            ["generate-app-cert", "-keyAlias", "appKey", "-issuer", "C=CN,O=Test,OU=Test,CN=Sub CA",
             "-issuerKeyAlias", "subKey", "-issuerKeyPwd", pwd, "-subject", "C=CN,O=Test,OU=Test,CN=App",
             "-outForm", "certChain", "-rootCaCertFile", "root.cer", "-subCaCertFile", "sub.cer",
             "-validity", "3650", "-outFile", "app.cer"] + common,
            ["generate-profile-cert", "-keyAlias", "profileKey", "-issuer", "C=CN,O=Test,OU=Test,CN=Sub CA",
             "-issuerKeyAlias", "subKey", "-issuerKeyPwd", pwd, "-subject", "C=CN,O=Test,OU=Test,CN=Profile",
             "-outForm", "certChain", "-rootCaCertFile", "root.cer", "-subCaCertFile", "sub.cer",
             "-validity", "3650", "-outFile", "profile.cer"] + common,
        ]
        for st in steps:
            if not java(deveco, jar, st, env, sign_dir):
                print(f"[build_hap] 自签步骤失败: {st[0]}")
                return None
        chain = (sign_dir / "app.cer").read_text(encoding="utf-8")
        certs = re.findall(r"-----BEGIN CERTIFICATE-----.*?-----END CERTIFICATE-----\s*", chain, flags=re.S)
        if not certs:
            print("[build_hap] app.cer 中没有证书")
            return None
        now = int(time.time())
        profile = {
            "version-name": "2.0.0", "version-code": 2, "uuid": str(uuid.uuid4()),
            "validity": {"not-before": now - 3600, "not-after": now + 365 * 86400},
            "type": "debug",
            "bundle-info": {
                "developer-id": "0",
                "development-certificate": certs[0].strip() + "\n",
                "bundle-name": "com.ghz98315.teleprompter",
                "apl": "normal", "app-feature": "hos_normal_app",
                "app-identifier": "6918751820397509913",
            },
            "baseapp-info": {}, "permissions": {},
            "debug-info": {"device-ids": [], "device-id-type": "udid"},
            "acls": {"allowed-acls": []}, "issuer": "app_gallery",
        }
        (sign_dir / "profile.json").write_text(
            json.dumps(profile, ensure_ascii=False), encoding="utf-8")
        if not java(deveco, jar, ["sign-profile", "-mode", "localSign", "-keyAlias", "profileKey",
                                  "-profileCertFile", "profile.cer", "-inFile", "profile.json",
                                  "-outFile", "profile.p7b"] + common, env, sign_dir):
            print("[build_hap] sign-profile 失败")
            return None

    out = hap_unsigned.parent / "entry-default-signed.hap"
    if not java(deveco, jar, ["sign-app", "-mode", "localSign", "-keyAlias", "appKey",
                              "-appCertFile", "app.cer", "-profileFile", "profile.p7b",
                              "-inFile", str(hap_unsigned), "-outFile", str(out),
                              "-compatibleVersion", "12", "-signCode", "1"] + common,
                   env, sign_dir):
        print("[build_hap] sign-app 失败")
        return None
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description="构建鸿蒙版 HAP")
    parser.add_argument("--sign", action="store_true", help="编译后用本地自签证书签名（模拟器/测试用）")
    parser.add_argument("--release", action="store_true", help="release 模式（默认 debug）")
    parser.add_argument("--build-dir", default="", help="指定英文构建目录")
    args = parser.parse_args()

    deveco = find_deveco()
    if not deveco:
        print("未找到 DevEco Studio，请设置环境变量 DEVECO_HOME 指向安装目录")
        return 1

    if is_ascii(HARMONY):
        build_dir = HARMONY
        print(f"[build_hap] 工程路径为纯英文，原地构建: {build_dir}")
    else:
        build_dir = Path(args.build_dir) if args.build_dir else pick_build_dir()
        print(f"[build_hap] 工程路径含非 ASCII 字符，同步到英文目录构建: {build_dir}")
        sync_project(build_dir)

    env = build_env(deveco)
    hvigor = deveco / "tools" / "hvigor" / "bin" / "hvigorw.js"
    mode = "release" if args.release else "debug"
    rc = run([str(deveco / "tools" / "node" / "node.exe"), str(hvigor), "assembleHap",
              "--mode", "module", "-p", "product=default", "-p", "module=entry@default",
              "-p", f"buildMode={mode}", "--no-daemon"], env, build_dir, "hvigorw assembleHap")
    if rc != 0:
        print("[build_hap] 编译失败")
        return rc

    out_dir = build_dir / "entry" / "build" / "default" / "outputs" / "default"
    unsigned = out_dir / "entry-default-unsigned.hap"
    if not unsigned.is_file():
        print(f"[build_hap] 未找到产物: {unsigned}")
        return 1

    version = read_version()
    dist = HARMONY / "dist"
    dist.mkdir(parents=True, exist_ok=True)
    final_unsigned = dist / f"teleprompter-harmony-{version}-{mode}-unsigned.hap"
    shutil.copy2(unsigned, final_unsigned)
    print(f"[build_hap] 未签名产物: {final_unsigned} ({final_unsigned.stat().st_size} bytes)")

    if args.sign:
        signed = self_sign(deveco, build_dir, unsigned, env)
        if signed is None:
            return 1
        final_signed = dist / f"teleprompter-harmony-{version}-{mode}-local-signed.hap"
        shutil.copy2(signed, final_signed)
        print(f"[build_hap] 自签产物: {final_signed} ({final_signed.stat().st_size} bytes)")
    print("[build_hap] 完成")
    return 0


if __name__ == "__main__":
    sys.exit(main())
