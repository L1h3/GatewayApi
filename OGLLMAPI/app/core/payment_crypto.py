"""
支付签名与验签工具 — 微信支付V3 / 支付宝RSA2

使用 cryptography 库实现，所有函数在密钥为空时抛出 ValueError。
"""

import hashlib
import base64
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, utils, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.x509 import load_pem_x509_certificate, load_der_x509_certificate


# =============================================
# 微信支付 V3
# =============================================

def wechat_v3_sign(
    method: str,
    url: str,
    timestamp: str,
    nonce: str,
    body: str,
    private_key_pem: str,
) -> str:
    """
    微信支付 V3 RSA-SHA256 签名。

    构造签名串: HTTP方法\\n URL\\n 时间戳\\n 随机串\\n 请求体\\n
    返回 Base64 编码的签名值。
    """
    if not private_key_pem:
        raise ValueError("private_key_pem 不能为空")

    sign_str = f"{method}\n{url}\n{timestamp}\n{nonce}\n{body}\n"
    private_key = serialization.load_pem_private_key(
        private_key_pem.encode("utf-8"), password=None
    )
    signature = private_key.sign(
        sign_str.encode("utf-8"),
        padding.PKCS1v15(),
        hashes.SHA256(),
    )
    return base64.b64encode(signature).decode("utf-8")


def wechat_v3_verify(
    signature: str,
    timestamp: str,
    nonce: str,
    body: str,
    platform_cert_pem: str,
) -> bool:
    """
    验证微信支付回调签名。

    signature: Base64 编码的签名值
    返回 True/False。
    """
    if not platform_cert_pem:
        raise ValueError("platform_cert_pem 不能为空")

    sign_str = f"{timestamp}\n{nonce}\n{body}\n"
    cert = load_pem_x509_certificate(platform_cert_pem.encode("utf-8"))
    public_key = cert.public_key()
    try:
        public_key.verify(
            base64.b64decode(signature),
            sign_str.encode("utf-8"),
            padding.PKCS1v15(),
            hashes.SHA256(),
        )
        return True
    except Exception:
        return False


def wechat_v3_decrypt_resource(
    nonce: str,
    ciphertext: str,
    associated_data: str,
    api_key_v3: str,
) -> str:
    """
    AES-256-GCM 解密微信支付通知中的 resource 字段。

    ciphertext: Base64 编码的密文（含 GCM tag）
    返回解密后的 JSON 字符串。
    """
    if not api_key_v3:
        raise ValueError("api_key_v3 不能为空")

    key = api_key_v3.encode("utf-8")
    nonce_bytes = nonce.encode("utf-8")
    data = base64.b64decode(ciphertext)
    ad = associated_data.encode("utf-8") if associated_data else None

    aesgcm = AESGCM(key)
    plaintext = aesgcm.decrypt(nonce_bytes, data, ad)
    return plaintext.decode("utf-8")


# =============================================
# 支付宝 证书工具
# =============================================

def compute_app_cert_sn(cert_pem: str) -> str:
    """
    计算应用公钥证书序列号 (app_cert_sn)。
    算法: MD5(issuer + serial_number)，hex 编码。
    """
    cert = load_pem_x509_certificate(cert_pem.encode("utf-8"))
    issuer = ",".join(
        f"{attr.oid.dotted_string}={attr.value}"
        for attr in reversed(list(cert.issuer))
    )
    serial = str(cert.serial_number)
    return hashlib.md5(f"{issuer}{serial}".encode("utf-8")).hexdigest()


def compute_root_cert_sn(root_cert_pem: str) -> str:
    """
    计算支付宝根证书序列号 (alipay_root_cert_sn)。
    遍历证书链，仅对 RSA 公钥的证书取 MD5(issuer+serial)，用下划线拼接。
    """
    certs_pem = root_cert_pem.strip().split("-----END CERTIFICATE-----")
    sns = []
    for pem_part in certs_pem:
        pem_part = pem_part.strip()
        if not pem_part:
            continue
        pem_part += "\n-----END CERTIFICATE-----\n"
        try:
            cert = load_pem_x509_certificate(pem_part.encode("utf-8"))
            if not isinstance(cert.public_key(), rsa.RSAPublicKey):
                continue
            issuer = ",".join(
                f"{attr.oid.dotted_string}={attr.value}"
                for attr in reversed(list(cert.issuer))
            )
            serial = str(cert.serial_number)
            sn = hashlib.md5(f"{issuer}{serial}".encode("utf-8")).hexdigest()
            sns.append(sn)
        except Exception:
            continue
    return "_".join(sns)


def extract_alipay_public_key(cert_pem: str) -> str:
    """
    从支付宝公钥证书中提取 RSA 公钥，返回 PEM 格式字符串。
    """
    cert = load_pem_x509_certificate(cert_pem.encode("utf-8"))
    public_key = cert.public_key()
    return public_key.public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode("utf-8")


# =============================================
# 支付宝 RSA2
# =============================================

def alipay_rsa2_sign(params_dict: dict, private_key_pem: str) -> str:
    """
    对排序参数做 RSA-SHA256 签名（支付宝 RSA2）。

    1. 过滤 sign，按 key 升序排列
    2. 拼接为 key=value&key=value 格式
    3. RSA-SHA256 签名后 Base64 编码
    """
    if not private_key_pem:
        raise ValueError("private_key_pem 不能为空")

    # 过滤并排序（仅排除 sign，sign_type 参与签名）
    filtered = {
        k: v for k, v in params_dict.items()
        if k != "sign" and v is not None and v != ""
    }
    sorted_items = sorted(filtered.items())
    sign_str = "&".join(f"{k}={v}" for k, v in sorted_items)

    private_key = serialization.load_pem_private_key(
        private_key_pem.encode("utf-8"), password=None
    )
    signature = private_key.sign(
        sign_str.encode("utf-8"),
        padding.PKCS1v15(),
        hashes.SHA256(),
    )
    return base64.b64encode(signature).decode("utf-8")


def alipay_rsa2_verify(params_dict: dict, alipay_public_key_pem: str) -> bool:
    """
    验证支付宝回调签名。

    从 params_dict 中取出 sign，其余参数排序拼接后用支付宝公钥验签。
    """
    if not alipay_public_key_pem:
        raise ValueError("alipay_public_key_pem 不能为空")

    sign = params_dict.get("sign", "")
    if not sign:
        return False

    # 过滤并排序（sign 和 sign_type 不参与验签）
    filtered = {
        k: v for k, v in params_dict.items()
        if k not in ("sign", "sign_type") and v is not None and v != ""
    }
    sorted_items = sorted(filtered.items())
    sign_str = "&".join(f"{k}={v}" for k, v in sorted_items)

    public_key = serialization.load_pem_public_key(
        alipay_public_key_pem.encode("utf-8")
    )
    try:
        public_key.verify(
            base64.b64decode(sign),
            sign_str.encode("utf-8"),
            padding.PKCS1v15(),
            hashes.SHA256(),
        )
        return True
    except Exception:
        return False
