import os
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()
client = OpenAI(
    api_key=os.getenv("OPENAI_API_KEY"),
    base_url=os.getenv("OPENAI_BASE_URL"),
)
MODEL = os.getenv("MODEL_NAME")

# 实验 A：证明大模型绝对“无状态”
print("=== 实验 A：验证无状态 ===")
r1 = client.chat.completions.create(
    model=MODEL,
    messages=[{"role": "user", "content": "记住我的暗语是：蓝鲸42。回复收到即可。"}],
)
print("第1轮回复:", r1.choices[0].message.content)

# 注意：这里故意不把 r1 的内容放进 messages
r2 = client.chat.completions.create(
    model=MODEL,
    messages=[{"role": "user", "content": "我刚才告诉你的暗语是什么？"}],
)
print("第2轮回复（不带历史）:", r2.choices[0].message.content)

# 实验 A2：手动拼接完整历史，验证“多轮对话”的真相
print("\n=== 实验 A2：手动带上历史消息 ===")
history = [
    {"role": "user", "content": "记住我的暗语是：蓝鲸42。回复收到即可。"},
    {"role": "assistant", "content": r1.choices[0].message.content},
    {"role": "user", "content": "我刚才告诉你的暗语是什么？"},
]

r3 = client.chat.completions.create(
    model=MODEL,
    messages=history,
)
print("第3轮回复（带历史）:", r3.choices[0].message.content)


# 实验 B：拆开看 SSE 流式输出的真实数据结构
print("\n=== 实验 B：解剖 SSE 流式分片 ===")
stream = client.chat.completions.create(
    model=MODEL,
    messages=[{"role": "user", "content": "用一句话解释什么是 HTTP 协议。"}],
    stream=True,
    stream_options={"include_usage": True},  # 关键参数：让最后一个包带回 Token 消耗
)

# for idx, chunk in enumerate(stream):
#     if idx < 7:
#         # 只打印前 3 个原始 chunk，看清底层 JSON 长什么样
#         print(f"\n[原始 Chunk {idx}]: {chunk.model_dump_json()}")
#     if chunk.choices and chunk.choices[0].delta.content:
#         print(chunk.choices[0].delta.content, end="", flush=True)
#     if chunk.usage:
#         print(f"\n\n[最终账单 Usage]: {chunk.usage}")

full_reply = []      # 用来收集每一个碎片，最后拼成完整回答
final_usage = None   # 用来留住最终的 Token 账单
total_chunks = 0     # 统计服务器一共切了多少个包

for idx, chunk in enumerate(stream):
    total_chunks += 1

    # 只打印前 3 个原始包结构用于观察（想看更多自己改数字）
    if idx < 3:
        print(f"\n[原始 Chunk {idx}]: {chunk.model_dump_json()}")

    # 1. 提取增量文本：一边打字机输出，一边存进列表
    if chunk.choices and chunk.choices[0].delta.content:
        piece = chunk.choices[0].delta.content
        print(piece, end="", flush=True)
        full_reply.append(piece)

    # 2. 提取账单：用覆盖赋值（不要累加！兼容不同厂商的包格式）
    if chunk.usage:
        final_usage = chunk.usage

# 流结束后，把碎片拼回完整字符串，打印最终统计
complete_text = "".join(full_reply)
print(f"\n\n--- 流式统计 ---")
print(f"共收到分片数: {total_chunks}")
print(f"拼接后的完整文本: {complete_text}")
print(f"最终计费账单: {final_usage}")