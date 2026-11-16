"""P0-3: LLM 초안이 마크다운 없는 평문으로 정리되는지 검증한다.

- strip_markdown: 서식 패턴만 제거하고 일반 문자/숫자는 보존하는지 단위 검증.
- make_llm_draft: 모델이 마크다운을 반환해도 최종 초안에 ** 등이 남지 않는지
  (OpenAI 클라이언트를 Mock으로 대체해 실제 API 호출 없이) 검증.
"""

from unittest.mock import MagicMock, patch

from src.text_sanitize import strip_markdown


# ---------------------------------------------------------
# strip_markdown 단위 테스트
# ---------------------------------------------------------

def test_removes_bold_asterisks():
    assert strip_markdown("**규정 확인**이 필요합니다.") == "규정 확인이 필요합니다."


def test_removes_heading_and_list_markers():
    text = "# 안내\n- 영수증을 첨부하세요\n- 사유를 적으세요"
    out = strip_markdown(text)
    assert "#" not in out
    assert "- " not in out
    assert "영수증을 첨부하세요" in out
    assert "사유를 적으세요" in out


def test_removes_inline_code_backticks():
    assert strip_markdown("금액 `50000`원 확인") == "금액 50000원 확인"


def test_preserves_plain_numbers_and_multiplication():
    # 공백에 둘러싸인 곱셈 기호(* )는 강조로 보지 않고 보존해야 한다.
    text = "한도는 3 * 4 = 12 입니다. 금액 50,000원."
    out = strip_markdown(text)
    assert "3 * 4 = 12" in out
    assert "50,000원" in out


def test_no_stray_asterisk_remains_in_emphasis():
    out = strip_markdown("**김민수**님 **영수증**을 첨부해 주세요.")
    assert "*" not in out
    assert out == "김민수님 영수증을 첨부해 주세요."


def test_non_string_passthrough():
    assert strip_markdown(None) is None


def test_collapses_excessive_blank_lines():
    out = strip_markdown("첫 문장.\n\n\n\n둘째 문장.")
    assert "\n\n\n" not in out


# ---------------------------------------------------------
# make_llm_draft: 모델이 마크다운을 줘도 평문으로 반환
# ---------------------------------------------------------

def test_make_llm_draft_strips_markdown_from_model_output():
    from src.llm_generator import make_llm_draft

    # OpenAI 클라이언트가 마크다운이 섞인 응답을 준다고 가정
    fake_message = MagicMock()
    fake_message.content = "**김민수**님, 영수증을 첨부해 주세요.\n- 규정 3.1 참고"

    fake_choice = MagicMock()
    fake_choice.message = fake_message

    fake_response = MagicMock()
    fake_response.choices = [fake_choice]

    fake_client = MagicMock()
    fake_client.chat.completions.create.return_value = fake_response

    result = {
        "employee": "김민수",
        "amount": 50000,
        "category": "식대",
        "risk_type": "영수증누락",
        "risk_reason": "영수증 없음",
    }

    with patch("src.llm_generator.OpenAI", return_value=fake_client):
        draft_message, draft_source = make_llm_draft(result, "식대 규정 일부")

    assert draft_source == "llm"
    assert "*" not in draft_message
    assert "#" not in draft_message
    assert "김민수님, 영수증을 첨부해 주세요." in draft_message
