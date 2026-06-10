#!/usr/bin/env python3
"""
雨夜檐下_前篇 → ComfyUI Workflow Generator
=============================================
将场景 DSL 转换为可直接在 ComfyUI 中加载的工作流 JSON。

技术栈:
  - AnimateDiff Evolved (Kosinkadink) — 动态模块
  - FizzNodes — 关键帧提示词调度
  - VideoHelperSuite (VHS) — 视频合成输出

必需的自定义节点 (ComfyUI Manager 安装):
  1. AnimateDiff Evolved
  2. FizzNodes
  3. VideoHelperSuite

用法:
  python dramad_comfyui.py > dramad_workflow.json
  # 然后在 ComfyUI 中加载 dramad_workflow.json

色调建议: 使用国风真人模型如 majicMIX realistic、GuoFeng3 或类似 SD1.5 写实模型
"""

import json

# ═══════════════════════════════════════════════════════════════
# 全局配置 (对应 DSL 全局配置块)
# ═══════════════════════════════════════════════════════════════

FPS = 30
TOTAL_DURATION = 10  # 秒
TOTAL_FRAMES = FPS * TOTAL_DURATION  # 300

# 画面尺寸 (SD1.5 推荐 512x512 或 512x768，此处用横版电影比例)
WIDTH = 768
HEIGHT = 512

# AnimateDiff 运动模块
MOTION_MODULE = "mm_sd_v15_v3.ckpt"  # SD1.5 v3 运动模块
CONTEXT_LENGTH = 16
CONTEXT_STRIDE = 1
CONTEXT_OVERLAP = 4
MOTION_SCALE = 0.7  # 低运动量，对应「固定运镜」

# 模型 (用户需根据实际安装替换)
CHECKPOINT = "majicMIX_realistic.safetensors"  # 推荐国风真人模型

# 输出
OUTPUT_PREFIX = "雨夜檐下_前篇"

# ═══════════════════════════════════════════════════════════════
# 提示词定义 (从 DSL 分镜剧情 + 人物 + 环境提取)
# ═══════════════════════════════════════════════════════════════

SHARED_PREFIX = (
    "masterpiece, best quality, photorealistic, ancient Chinese art style, "
    "Tang Dynasty aesthetic, cinematic lighting, soft cold natural light, "
    "rainy night, old wooden eaves, street corner background, "
)

SHARED_SUFFIX = (
    "quiet atmosphere, gentle mood, ancient China, historical drama style, "
    "wet ground reflecting light, rain streaks visible"
)

NEGATIVE_PROMPT = (
    "worst quality, low quality, normal quality, ugly, deformed, blurry, "
    "jpeg artifacts, text, watermark, signature, bad anatomy, bad hands, "
    "extra fingers, missing fingers, fused fingers, disfigured, mutation, "
    "extra limbs, cloned face, malformed, sketch, cartoon, 3D, painting, "
    "oversaturated, modern clothing, modern background, neon, lens flare"
)

# 分镜提示词 (按帧范围定义)
SHOT_PROMPTS = {
    0: (
        "medium shot, fixed camera, soft focus glow effect, a young Chinese girl "
        "with red-rimmed tearful eyes, very sad expression, standing under old "
        "wooden eaves, looking down, rain dripping from roof edge, gentle rain "
        "falling, bokeh rain drops, emotional sorrow, young girl wearing simple "
        "traditional plain clothes, light makeup, natural beauty, holding back tears"
    ),
    90: (
        "close-up shot, fixed camera, no effects, a young Chinese girl's hands "
        "holding a pair of worn-out canvas shoes with both hands, shoe soles visibly "
        "worn through, old fabric texture on shoes, rain drops falling on hands and "
        "shoes, detailed fingers, traditional plain sleeve cuffs visible, intimate detail, "
        "these shoes were bought with saved money, precious object"
    ),
    150: (
        "medium shot, fixed camera, an elderly Chinese man called Chen Bo in simple "
        "traditional plain clothes, kind gentle face, reaching out both hands to "
        "receive a pair of worn canvas shoes, fabric rustling visible, weathered "
        "hands with character, warm eyes, under old wooden eaves, rain continuing, "
        "subtle fabric texture movement, grandfatherly presence"
    ),
    240: (
        "medium shot, fixed camera, no effects, a young Chinese girl and an elderly "
        "Chinese man standing together under old wooden eaves, quiet moment, gentle "
        "rain falling, emotional connection between them, warm within cold rainy scene, "
        "peaceful still composition, cinematic framing, rain streaks, tender atmosphere, "
        "two figures in silhouette-soft lighting"
    ),
}

# DSL 字幕 (Shot 1 使用)
SUBTITLE_TEXT = "雨天，女孩望着破损的鞋子满心难过"


# ═══════════════════════════════════════════════════════════════
# 辅助函数
# ═══════════════════════════════════════════════════════════════

def make_prompt_schedule(shot_prompts, prefix="", suffix=""):
    """将分镜提示词转为 FizzNodes PromptSchedule 格式的 JSON 字符串"""
    schedule = {}
    for frame, prompt in sorted(shot_prompts.items()):
        full = f"{prefix}{prompt}, {suffix}"
        schedule[str(frame)] = full
    return json.dumps(schedule, ensure_ascii=False, indent=0)


def node(id_, class_type, pos, inputs=None, widgets=None, title=None):
    """构建一个 ComfyUI 节点"""
    n = {
        "id": id_,
        "type": class_type,
        "pos": pos,
        "size": [315, 98],
        "flags": {},
        "order": id_,
        "mode": 0,
        "inputs": [],
        "outputs": [],
        "properties": {"Node name for S&R": title or class_type},
    }
    if widgets is not None:
        n["widgets_values"] = widgets
    if inputs is not None:
        n["inputs"] = inputs
    return n


def link(link_id, from_node, from_slot, to_node, to_slot, dtype="*"):
    return [link_id, from_node, from_slot, to_node, to_slot, dtype]


# ═══════════════════════════════════════════════════════════════
# 构建工作流
# ═══════════════════════════════════════════════════════════════

def build_workflow():
    nodes = []
    links = []
    nid = 0   # node ID counter
    lid = 0   # link ID counter

    def next_id():
        nonlocal nid
        nid += 1
        return nid

    def next_link():
        nonlocal lid
        lid += 1
        return lid

    # ── Node 1: CheckpointLoaderSimple ──────────────────────
    N_CHECKPOINT = next_id()
    nodes.append(node(
        N_CHECKPOINT, "CheckpointLoaderSimple",
        [50, 300],
        widgets=[CHECKPOINT],
        title="Load Checkpoint (国风模型)"
    ))

    # ── Node 2: CLIPTextEncode (Negative) ──────────────────
    N_NEG = next_id()
    nodes.append(node(
        N_NEG, "CLIPTextEncode",
        [50, 500],
        widgets=[NEGATIVE_PROMPT],
        title="CLIP Text Encode (Negative)"
    ))

    # ── Node 3: PromptSchedule (FizzNodes) ─────────────────
    N_SCHEDULE = next_id()
    schedule_str = make_prompt_schedule(SHOT_PROMPTS, SHARED_PREFIX, SHARED_SUFFIX)
    nodes.append(node(
        N_SCHEDULE, "PromptSchedule",
        [50, 700],
        widgets=[
            schedule_str,      # text: JSON 格式的关键帧调度
            SHARED_PREFIX,     # pre_text
            f", {SHARED_SUFFIX}",  # app_text
            TOTAL_FRAMES,      # max_frames
            0,                 # current_frame
            False,             # print_output
        ],
        title="PromptSchedule (分镜关键帧)"
    ))

    # ── Node 4: AnimateDiffLoaderV3 ────────────────────────
    N_ADLOADER = next_id()
    nodes.append(node(
        N_ADLOADER, "AnimateDiffLoaderV3",
        [400, 300],
        widgets=[
            MOTION_MODULE,     # motion_module
            TOTAL_FRAMES,      # number_of_frames
            FPS,               # frame_rate
            CONTEXT_LENGTH,    # context_length
            CONTEXT_STRIDE,    # context_stride
            CONTEXT_OVERLAP,   # context_overlap
            MOTION_SCALE,      # motion_scale
        ],
        title="AnimateDiff Loader V3"
    ))

    # ── Node 5: EmptyLatentImage ───────────────────────────
    N_EMPTY = next_id()
    nodes.append(node(
        N_EMPTY, "EmptyLatentImage",
        [400, 550],
        widgets=[
            WIDTH,           # width
            HEIGHT,          # height
            TOTAL_FRAMES,    # batch_size = 总帧数 (AnimateDiff 要求)
        ],
        title=f"Empty Latent ({WIDTH}x{HEIGHT}, {TOTAL_FRAMES}frames)"
    ))

    # ── Node 6: KSampler ───────────────────────────────────
    N_SAMPLER = next_id()
    nodes.append(node(
        N_SAMPLER, "KSampler",
        [750, 450],
        widgets=[
            1234567890,    # seed
            "randomize",  # control_after_generate (每次随机种子)
            20,            # steps
            7.5,         # cfg
            "euler_ancestral",  # sampler_name
            "normal",    # scheduler
            1.0,         # denoise
        ],
        title="KSampler (300 frames)"
    ))

    # ── Node 7: VAEDecode ──────────────────────────────────
    N_VAE = next_id()
    nodes.append(node(
        N_VAE, "VAEDecode",
        [1100, 450],
        title="VAE Decode"
    ))

    # ── Node 8: VHS_VideoCombine ───────────────────────────
    N_VHS = next_id()
    nodes.append(node(
        N_VHS, "VHS_VideoCombine",
        [1450, 450],
        widgets=[
            FPS,                              # frame_rate
            0,                                # loop_count (0 = no loop)
            OUTPUT_PREFIX,                    # filename_prefix
            "video/h264-mp4",                 # format
            "yuv420p",                        # pix_fmt
            19,                               # crf
            True,                             # save_metadata
            False,                            # pingpong
            True,                             # save_output
        ],
        title="VHS Video Combine → MP4"
    ))

    # ═══════════════════════════════════════════════════════
    # 连线 (Links)
    # ═══════════════════════════════════════════════════════

    # CheckpointLoader MODEL(0) → AnimateDiffLoader.model(0)
    links.append(link(next_link(), N_CHECKPOINT, 0, N_ADLOADER, 0, "MODEL"))

    # CheckpointLoader CLIP(1) → PromptSchedule.clip(0)
    links.append(link(next_link(), N_CHECKPOINT, 1, N_SCHEDULE, 0, "CLIP"))

    # CheckpointLoader CLIP(1) → CLIPTextEncode(Neg).clip(0)
    links.append(link(next_link(), N_CHECKPOINT, 1, N_NEG, 0, "CLIP"))

    # AnimateDiffLoader MODEL(0) → KSampler.model(0)
    links.append(link(next_link(), N_ADLOADER, 0, N_SAMPLER, 0, "MODEL"))

    # PromptSchedule CONDITIONING(0) → KSampler.positive(1)
    links.append(link(next_link(), N_SCHEDULE, 0, N_SAMPLER, 1, "CONDITIONING"))

    # CLIPTextEncode(Neg) CONDITIONING(0) → KSampler.negative(2)
    links.append(link(next_link(), N_NEG, 0, N_SAMPLER, 2, "CONDITIONING"))

    # EmptyLatentImage LATENT(0) → KSampler.latent_image(3)
    links.append(link(next_link(), N_EMPTY, 0, N_SAMPLER, 3, "LATENT"))

    # KSampler LATENT(0) → VAEDecode.samples(0)
    links.append(link(next_link(), N_SAMPLER, 0, N_VAE, 0, "LATENT"))

    # CheckpointLoader VAE(2) → VAEDecode.vae(1)
    links.append(link(next_link(), N_CHECKPOINT, 2, N_VAE, 1, "VAE"))

    # VAEDecode IMAGE(0) → VHS_VideoCombine.images(0)
    links.append(link(next_link(), N_VAE, 0, N_VHS, 0, "IMAGE"))

    # ── 组装最终 JSON ──────────────────────────────────────
    workflow = {
        "last_node_id": nid,
        "last_link_id": lid,
        "nodes": nodes,
        "links": links,
        "groups": [
            {
                "title": "雨夜檐下_前篇 — 分镜说明",
                "bounding": [30, 30, 1750, 350],
                "color": "#3a3a5a",
                "font_size": 24,
            },
        ],
        "config": {},
        "extra": {
            "ds": {
                "scale": 0.6,
                "offset": [0, 0],
            }
        },
        "version": 0.4,
    }

    return workflow


# ═══════════════════════════════════════════════════════════════
# Main
# ═══════════════════════════════════════════════════════════════

if __name__ == "__main__":
    wf = build_workflow()
    print(json.dumps(wf, ensure_ascii=False, indent=2))
