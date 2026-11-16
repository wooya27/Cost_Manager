import os

from dotenv import load_dotenv
from openai import OpenAI

from src.text_sanitize import strip_markdown


load_dotenv()

def make_llm_draft(result, policy_evidence):

    client = OpenAI(
    api_key=os.getenv("GEMINI_API_KEY"),
    base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
    timeout=10,
    max_retries=0,
)

    employee = result["employee"]
    amount = result["amount"]
    category = result["category"]
    risk_type = result["risk_type"]
    risk_reason = result.get("risk_reason")

    prompt = f"""
너는 회사 비용정산 검수 담당자를 돕는 AI다.

다음 비용 신청과 관련 규정을 보고
직원에게 전달할 짧고 정중한 보완 요청 문장을 작성해라.

신청자: {employee}
금액: {amount}
카테고리: {category}
위험 유형: {risk_type}
위험 사유: {risk_reason}

관련 규정:
{policy_evidence}

[출력 형식]
직원에게 바로 보낼 수 있는 한국어 일반 텍스트만 작성하세요.
마크다운 문법(**굵게**, # 제목, - 목록, 백틱)을 사용하지 마세요.
별표, 불필요한 줄바꿈, 인사말 중복 없이 1~3문장으로 작성하세요.
제공된 규정에 없는 승인 기준·금액·기한을 만들어내지 마세요.
"""

    response = client.chat.completions.create(
        model= "gemini-3.8-flash",
        messages=[
            {
                "role": "user",
                "content": prompt
            }
        ]
    )

    draft_message = response.choices[0].message.content

    # 프롬프트로 금지해도 모델이 마크다운을 넣는 경우가 있어
    # 결과 시트에 ** 같은 서식이 남지 않도록 평문으로 한 번 더 정리한다.
    draft_message = strip_markdown(draft_message)

    return draft_message, "llm"