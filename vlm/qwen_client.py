"""
VLM client for grounded answering.

QWEN_BACKEND=api -> calls a hosted OpenAI-compatible endpoint (Together AI /
Fireworks) serving Qwen2-VL — no GPU needed, this is what you're using now.
QWEN_BACKEND=local -> loads Qwen2-VL directly via transformers, needs a real GPU.
"""
import os
import base64
from io import BytesIO
from PIL import Image

from dotenv import load_dotenv
load_dotenv()


BACKEND = os.getenv("QWEN_BACKEND", "api")  # "api" | "local"

GROUNDED_ANSWER_PROMPT = """You are analyzing one page of a document. Answer the
question using ONLY what is visible in the image. If the answer involves a table,
read it carefully cell by cell. If the answer isn't on this page, say so explicitly
instead of guessing.

Question: {question}

Respond in this exact format:
ANSWER: <your answer>
GROUNDING: <the exact text/row/cell from the image that supports your answer>
CONFIDENCE: <high|medium|low>
"""


def _image_to_base64(image: Image.Image) -> str:
    buf = BytesIO()
    image.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode("utf-8")


def _get_grounded_answer_api(image: Image.Image, question: str) -> str:
    from openai import OpenAI

    client = OpenAI(
        api_key=os.environ["VLM_API_KEY"],
        base_url=os.getenv("VLM_API_BASE", "https://api.together.xyz/v1"),
    )
    b64 = _image_to_base64(image)
    response = client.chat.completions.create(
        model=os.getenv("VLM_MODEL_NAME", "Qwen/Qwen2-VL-7B-Instruct"),
        messages=[{
            "role": "user",
            "content": [
                {"type": "text", "text": GROUNDED_ANSWER_PROMPT.format(question=question)},
                {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
            ],
        }],
        max_tokens=512,
        temperature=0.1,  # low temp — extraction/grounding, not creative generation
    )
    return response.choices[0].message.content


_local_model = None
_local_processor = None


def _load_local_model():
    global _local_model, _local_processor
    if _local_model is None:
        import torch
        from transformers import Qwen2VLForConditionalGeneration, AutoProcessor

        model_name = os.getenv("VLM_MODEL_NAME", "Qwen/Qwen2-VL-7B-Instruct")
        _local_model = Qwen2VLForConditionalGeneration.from_pretrained(
            model_name, torch_dtype=torch.bfloat16, device_map="auto"
        )
        _local_processor = AutoProcessor.from_pretrained(model_name)
    return _local_model, _local_processor


def _get_grounded_answer_local(image: Image.Image, question: str) -> str:
    model, processor = _load_local_model()
    messages = [{
        "role": "user",
        "content": [
            {"type": "image"},
            {"type": "text", "text": GROUNDED_ANSWER_PROMPT.format(question=question)},
        ],
    }]
    text_prompt = processor.apply_chat_template(messages, add_generation_prompt=True)
    inputs = processor(text=[text_prompt], images=[image], return_tensors="pt").to(model.device)
    output_ids = model.generate(**inputs, max_new_tokens=512)
    generated = output_ids[:, inputs["input_ids"].shape[1]:]
    return processor.batch_decode(generated, skip_special_tokens=True)[0]


def get_grounded_answer(image: Image.Image, question: str) -> str:
    if BACKEND == "local":
        return _get_grounded_answer_local(image, question)
    return _get_grounded_answer_api(image, question)


if __name__ == "__main__":
    import fitz
    doc = fitz.open("test_data/sample_doc.pdf")
    page = doc[1]  # the table page
    pix = page.get_pixmap(matrix=fitz.Matrix(2, 2))
    img = Image.open(BytesIO(pix.tobytes("png")))
    print(get_grounded_answer(img, "What was the dropout rate at Site C?"))