import json
import os
from pathlib import Path
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()
client = OpenAI(
    api_key=os.getenv("OPENAI_API_KEY"),
    base_url=os.getenv("OPENAI_BASE_URL"),
)
MODEL = os.getenv("MODEL_NAME")

# 1. 本地真实干活的 Python 函数
def list_files(directory: str = ".") -> str:
    p = Path(directory)
    if not p.exists():
        return f"错误：目录 {directory} 不存在"
    return json.dumps([item.name for item in p.iterdir()], ensure_ascii=False)

def read_file(file_path: str) -> str:
    p = Path(file_path)
    if not p.is_file():
        return f"错误：文件 {file_path} 不存在"
    return p.read_text(encoding="utf-8")[:2000]  # 先简单截断防止爆窗

TOOL_REGISTRY = {
    "list_files": list_files,
    "read_file": read_file,
}

# 2. 发给大模型的“工具说明书”（JSON Schema）
TOOLS_SCHEMA = [
    {
        "type": "function",
        "function": {
            "name": "list_files",
            "description": "列出指定目录下的所有文件名和子目录名。",
            "parameters": {
                "type": "object",
                "properties": {
                    "directory": {"type": "string", "description": "目录路径，默认为当前目录 '.'"}
                },
                "required": ["directory"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "读取指定文本文件的内容。",
            "parameters": {
                "type": "object",
                "properties": {
                    "file_path": {"type": "string", "description": "要读取的文件路径"}
                },
                "required": ["file_path"],
            },
        },
    },
]

# 3. 完整走一遍“请求 → 模型要求调工具 → 本地执行 → 回传结果 → 最终回答”
messages = [
    {"role": "user", "content": "看看当前目录下有哪些文件？不用猜，用工具查。"}
]

# 第 1 次请求：把工具说明书一起塞给模型
resp1 = client.chat.completions.create(
    model=MODEL,
    messages=messages,
    tools=TOOLS_SCHEMA,
)
assistant_msg = resp1.choices[0].message
print("=== [第1次响应：模型发出的原始指令] ===")
print("content:", assistant_msg.content)
print("tool_calls:", assistant_msg.tool_calls)

# 【最容易踩的坑】：必须把包含 tool_calls 的完整 assistant 消息原样放进历史
messages.append(assistant_msg)

# 如果模型决定调用工具
if assistant_msg.tool_calls:
    for tc in assistant_msg.tool_calls:
        fn_name = tc.function.name
        fn_args = json.loads(tc.function.arguments)
        print(f"\n=== [本地执行] {fn_name}({fn_args}) ===")
        result = TOOL_REGISTRY[fn_name](**fn_args)
        print("执行结果:", result)

        # 【第二个必踩的坑】：必须用 role="tool" 且精确匹配 tool_call_id
        messages.append(
            {
                "role": "tool",
                "tool_call_id": tc.id,
                "content": str(result),
            }
        )

    # 第 2 次请求：带着工具返回值再次请求模型
    resp2 = client.chat.completions.create(
        model=MODEL,
        messages=messages,
        tools=TOOLS_SCHEMA,
    )
    print("\n=== [第2次响应：模型结合工具结果生成的最终回复] ===")
    print(resp2.choices[0].message.content)