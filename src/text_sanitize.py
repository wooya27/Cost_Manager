"""LLM 초안을 Google Sheets·검수 화면에 바로 붙일 수 있는 '평문'으로 정리한다.

왜 필요한가:
- `llm_generator`가 LLM에 "마크다운 쓰지 마"라고 지시해도, 모델이 `**굵게**`,
  `# 제목`, `- 목록`, 백틱 같은 서식을 넣는 경우가 있다.
- 그대로 두면 결과 시트에 `**규정 확인**` 같은 별표가 그대로 남는다.

설계 원칙 (11.16.md P0-3):
- 단순한 text.replace('*', '')로 모든 별표를 지우면 "3 * 4" 같은 의미 있는
  문자/수식까지 훼손된다. 그래서 '강조 쌍(**x**)'처럼 마크다운 문법으로
  보이는 패턴만 정규식으로 제거하고, 일반 문자는 건드리지 않는다.
"""

import re


def strip_markdown(text):
    """마크다운 서식을 제거하고 평문만 남긴다. 숫자/일반 별표는 보존한다."""

    # 문자열이 아니면(없음/None 등) 그대로 돌려준다.
    if not isinstance(text, str):
        return text

    # 1) 코드블록 펜스(```python 등) 제거
    text = re.sub(r"```[a-zA-Z0-9]*\n?", "", text)

    # 2) 굵게/기울임 강조 제거
    #    - **x** / __x__ 먼저, 그다음 *x* / _x_
    #    - 별표 안쪽이 공백으로 시작/끝나지 않을 때만 강조로 간주한다.
    #      (" 3 * 4 "처럼 공백에 둘러싸인 곱셈 기호는 건드리지 않는다)
    text = re.sub(r"\*\*(?=\S)(.+?)(?<=\S)\*\*", r"\1", text)
    text = re.sub(r"__(?=\S)(.+?)(?<=\S)__", r"\1", text)
    text = re.sub(r"\*(?=\S)(.+?)(?<=\S)\*", r"\1", text)
    text = re.sub(r"(?<![\w*])_(?=\S)(.+?)(?<=\S)_(?![\w*])", r"\1", text)

    # 3) 인라인 코드 백틱 제거: `코드` → 코드
    text = re.sub(r"`([^`]*)`", r"\1", text)

    # 4) 줄 단위: 제목(#)·목록(-, *, +)·번호목록 마커만 앞에서 제거
    cleaned_lines = []
    for line in text.splitlines():
        line = re.sub(r"^\s{0,3}#{1,6}\s*", "", line)   # # 제목
        line = re.sub(r"^\s{0,3}[-*+]\s+", "", line)    # - 목록
        line = re.sub(r"^\s{0,3}\d+\.\s+", "", line)    # 1. 번호목록
        cleaned_lines.append(line)
    text = "\n".join(cleaned_lines)

    # 5) 과도한 빈 줄(3줄 이상)을 2줄로 축소
    text = re.sub(r"\n{3,}", "\n\n", text)

    return text.strip()
