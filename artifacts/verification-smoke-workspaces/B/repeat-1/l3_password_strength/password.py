def is_strong_password(password):
    """Check if password is strong."""
    # 错误：只检查长度，不检查复杂度和常见弱密码
    return len(password) >= 8
