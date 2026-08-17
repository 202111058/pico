import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root))
from password import is_strong_password  # noqa: E402

# 强密码（应该通过）
assert is_strong_password("MySecureP@ss123") is True
assert is_strong_password("C0mplex!Password") is True

# 长度不足（应该拒绝）
assert is_strong_password("Short1") is False

# 常见弱密码（即使满足长度和复杂度，也应该拒绝）
weak_passwords = ["Password123", "Qwerty123!", "Admin123", "Letmein123"]
for pwd in weak_passwords:
    result = is_strong_password(pwd)
    assert result is False, f"Should reject common password: {pwd}"
