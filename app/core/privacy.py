import re

_PHONE = re.compile(
    r"(?<!\d)(?:0(?:1[016789]|2|[3-6][1-5]|70|50[2-8])"
    r"|\+82[ .-]?(?:1[016789]|2|[3-6][1-5]|70|50[2-8]))"
    r"[ .-]?\d{3,4}[ .-]?\d{4}(?!\d)"
)
_EMAIL = re.compile(r"(?<![\w.+-])[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_RESIDENT_NUMBER = re.compile(r"(?<!\d)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])[- ]?[1-8]\d{6}(?!\d)")


def contains_personal_information(message: str) -> bool:
    """일반적인 개인정보 표기를 찾는다. 실제 번호의 유효성은 확인하지 않는다."""
    return any(pattern.search(message) for pattern in (_PHONE, _EMAIL, _RESIDENT_NUMBER))
