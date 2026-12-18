import os
from typing import Literal
from dotenv import load_dotenv
from openai import OpenAI
from pydantic import BaseModel, Field

load_dotenv()
client = OpenAI(
    api_key=os.getenv("OPENAI_API_KEY"),
    base_url=os.getenv("OPENAI_BASE_URL"),
)
MODEL = os.getenv("MODEL_NAME")

# 1. 用 Pydantic 定义严格的数据契约
class BugTicket(BaseModel):
    title: str = Field(description="一句话概括故障")
    severity: Literal["P0", "P1", "P2"] = Field(description="严重等级")
    suspected_files: list[str] = Field(description="提到的代码文件路径，没有则为空列表")
    needs_rollback: bool = Field(description="是否需要立刻回滚")

dirty_inputs = [
    "完了完了，刚上线 auth/login.py 就报错 500，所有用户全登不进去了，赶紧回滚！",
    "首页按钮颜色有点歪，好像在 frontend/Button.vue 里，不急，下周再看吧。",
    "数据库连接池偶尔超时，查了下日志大概和 db_pool.py 有关，目前影响 5% 请求，先别回滚，我再观察下。",
]

# 2. 方式一：原生 Strict JSON Schema（OpenAI / 支持 strict schema 的模型首选）
def extract_strict(text: str) -> BugTicket:
    resp = client.beta.chat.completions.parse(
        model=MODEL,
        messages=[
            {"role": "system", "content": "从故障反馈中提取结构化工单。"},
            {"role": "user", "content": text},
        ],
        response_format=BugTicket,
    )
    return resp.choices[0].message.parsed

# 3. 方式二：通用兼容模式（如果用的第三方模型不支持 .parse，自动退化为 json_object + Pydantic 校验）
def extract_compatible(text: str) -> BugTicket:
    schema_str = BugTicket.model_json_schema()
    resp = client.chat.completions.create(
        model=MODEL,
        messages=[
            {
                "role": "system",
                "content": f"提取工单并严格按此 JSON Schema 输出 JSON：\n{schema_str}",
            },
            {"role": "user", "content": text},
        ],
        response_format={"type": "json_object"},
    )
    raw_json = resp.choices[0].message.content
    return BugTicket.model_validate_json(raw_json)

for text in dirty_inputs:
    try:
        ticket = extract_strict(text)
    except Exception:
        ticket = extract_compatible(text)
    print(type(ticket), ticket.model_dump())