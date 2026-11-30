from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import quote, urlencode, urlsplit
from zipfile import ZipFile, ZIP_DEFLATED
import argparse
import json
import mimetypes
import os
import re

import storyboard
from vendor.timecode import time_convert_seconds_to_hmsm as timecode


ROOT = Path(__file__).resolve().parent
MODEL = os.getenv("TRAVEL_MODEL")
MODEL_URL = os.getenv("TRAVEL_MODEL_URL")
COMFY_URL = os.getenv("TRAVEL_COMFY_URL")
WORKFLOW = os.getenv("TRAVEL_COMFY_WORKFLOW")
STATIC = {"index.html", "app.js", "style.css", "assets/bridge.jpg", "assets/lane.jpg",
          "assets/river.jpg", "vendor/lucide.min.js"}
MAX_BODY = 1024 * 1024


def remote(url, payload=None, headers=None):
    request = Request(url, data=None if payload is None else json.dumps(payload).encode(),
                      headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urlopen(request, timeout=25) as response:
            return json.load(response)
    except (OSError, ValueError):
        raise ValueError("连接生成服务失败。请检查服务地址、模型或工作流配置。") from None


def ask_model(instruction, data):
    key = os.getenv("TRAVEL_MODEL_KEY")
    answer = remote(MODEL_URL.rstrip("/") + "/chat/completions", {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": instruction},
            {"role": "user", "content": json.dumps(data, ensure_ascii=False)},
        ],
        "response_format": {"type": "json_object"},
    }, {"Authorization": "Bearer " + key} if key else {})
    try:
        return json.loads(answer["choices"][0]["message"]["content"])
    except (KeyError, IndexError, ValueError, TypeError):
        raise ValueError("模型没有返回可用的 JSON。请重试或手动填写。") from None


def plan(data):
    if not (MODEL and MODEL_URL):
        raise ValueError("当前为离线演示。连接模型后可从新需求生成分镜，也可以导入分镜 JSON。")
    brief = data.get("brief", "").strip()
    if not brief or len(brief) > 3000:
        raise ValueError("请输入 1–3000 字的创作需求。")
    result = ask_model(
        "规划文旅短视频。仅返回一个 JSON 对象，字段 project,audience,channel,format,total_seconds,shots。"
        "shots 每项包含 id,seconds,purpose,subject,visual,style,motion,reference,caption。"
        "id 顺序为 S01 起，秒数为正整数且总和等于要求时长，默认 16 秒 4 镜。"
        "reference 为空串或来自用户的素材说明。caption 是适合该时长的简短字幕。"
        "真实地名和开放时间只使用用户提供的资料，不补编。", {"brief": brief})
    if not isinstance(result, dict):
        raise ValueError("模型没有返回分镜。")
    result.update(revision=1, brief=brief)
    for shot in result.get("shots", []):
        if isinstance(shot, dict):
            shot["locked_fields"] = []
            shot.pop("preview", None)
    validate_story(result)
    return result


def validate_story(story):
    storyboard.validate(story)
    if len(story["shots"]) > 24 or story["total_seconds"] > 300:
        raise ValueError("分镜限 24 镜，总时长限 300 秒。")
    for shot in story["shots"]:
        if not re.fullmatch(r"S[0-9]{2}", shot["id"]):
            raise ValueError("镜头编号须为 S01 形式。")
        caption = shot.get("caption", "")
        if not isinstance(caption, str) or len(caption) > 180:
            raise ValueError("每镜字幕限 180 字。")
        if any(len(shot[k]) > 1200 for k in (*storyboard.TEXT_FIELDS, "reference")):
            raise ValueError("分镜字段过长。")


def shot_for(story, shot_id):
    return next((shot for shot in story["shots"] if shot["id"] == shot_id), None)


def named_shots(text):
    found = [f"S{int(n):02}" for n in re.findall(r"(?<![A-Z0-9])S(\d{1,2})(?![A-Z0-9])", text, re.I)]
    for token in re.findall(r"第\s*([一二两三四五六七八九十0-9]{1,3})\s*(?:个)?(?:镜头|镜)", text):
        if token.isdecimal():
            n = int(token)
        else:
            digits = dict(zip("一二两三四五六七八九", [1, 2, 2, 3, 4, 5, 6, 7, 8, 9]))
            front, divider, back = token.partition("十")
            n = (digits.get(front, 1) * 10 + digits.get(back, 0)) if divider else digits.get(front, 0)
        if n:
            found.append(f"S{n:02}")
    return set(found)


def propose(data):
    story = data.get("story")
    validate_story(story)
    text = data.get("request", "").strip()
    if not text or len(text) > 1000:
        raise ValueError("请输入 1–1000 字的修改要求。")
    named = named_shots(text)
    if len(named) > 1:
        raise ValueError("一次只确认一个镜头，请拆开修改。")
    shot_id = next(iter(named)) if named else data.get("selected")
    shot = shot_for(story, shot_id)
    if not shot:
        raise ValueError("没有找到要修改的镜头。")
    if MODEL and MODEL_URL:
        result = ask_model(
            "只处理这一个镜头的修改。仅返回 JSON {changes:{}}。可修改字段为 purpose,subject,visual,"
            "style,motion,reference。只返回用户明确要求改动的字段。保留、别动、不改的字段禁止返回。"
            "如果不能确定或指令涉及其他镜头，返回空 changes。", {"shot": shot, "request": text})
        if not isinstance(result, dict):
            raise ValueError("模型没有返回可用的修改。")
        changes = result.get("changes")
        method = "模型建议"
    else:
        scope = text.rsplit("只", 1)[-1] if "只" in text else text
        match = re.search(r"(慢|快)\s*(?:一点|一些|点)?", scope)
        if (not match or not re.search(r"运镜|推进|前推|后拉|横移|镜头", scope)
                or re.search(r"改成|换成|去掉|添加|同时|并且|加上|不要|别|不改|不变|保留", scope)
                or (not named and not re.search(r"运镜|推进|前推|后拉|横移", scope))):
            raise ValueError("离线模式只解析单镜运镜快慢。其他字段可在镜头检查器里编辑。")
        pace = "放慢" if match[1] == "慢" else "加快"
        direction = next((name for pattern, name in [
            ("前推|推进|推近", "向前推进"), ("后拉|拉远", "向后拉远"),
            ("横移", "横向移动"),
        ] if re.search(pattern, shot["motion"])), "沿原有方向移动")
        if re.search(r"固定机位|静止", shot["motion"]):
            raise ValueError("当前是固定机位。请先在检查器里设置运镜方向。")
        changes = {"motion": f"保持现有机位和构图，平稳{direction}，速度比原设定{pace[-1]}，避免突然变速或晃动。"}
        method = "离线规则"
    if not isinstance(changes, dict) or set(changes) - (storyboard.EDITABLE_FIELDS - {"seconds"}):
        raise ValueError("没有找到可修改的分镜字段。")
    edit = {"shot_id": shot_id, "changes": changes}
    revised = storyboard.revise(story, edit)
    validate_story(revised)
    return {"edit": edit, "method": method}


def bundle(story, export_version):
    validate_story(story)
    captions, timeline = [], []
    position = 0
    for shot in story["shots"]:
        end = position + shot["seconds"]
        caption = shot.get("caption", "").strip()
        if caption:
            captions.append(f"{len(captions) + 1}\n{timecode(position)} --> {timecode(end)}\n"
                            + " ".join(caption.splitlines()))
        timeline.append({"id": shot["id"], "start": position, "end": end, "reference": shot["reference"]})
        position = end
    output = BytesIO()
    with ZipFile(output, "w", ZIP_DEFLATED) as zipped:
        zipped.writestr("storyboard.json", json.dumps(story, ensure_ascii=False, indent=2))
        zipped.writestr("prompts.md", storyboard.export(story))
        zipped.writestr("timeline.json", json.dumps(timeline, ensure_ascii=False, indent=2))
        zipped.writestr("subtitles.srt", "\n\n".join(captions) + ("\n" if captions else ""))
    return output.getvalue(), f"storyboard-v{export_version}.zip"


def update_lock(data):
    story = data.get("story")
    validate_story(story)
    shot = shot_for(story, data.get("shot_id"))
    field, locked = data.get("field"), data.get("locked")
    if not shot or field not in storyboard.EDITABLE_FIELDS or type(locked) is not bool:
        raise ValueError("锁定请求无效。")
    locks = set(shot.get("locked_fields", []))
    if "*" in locks:
        raise ValueError("该镜头已整镜锁定。")
    if locked:
        locks.add(field)
    else:
        locks.discard(field)
    shot["locked_fields"] = sorted(locks)
    story["revision"] += 1
    return story


def comfy_enabled():
    return bool(COMFY_URL and WORKFLOW)


def render_shot(data):
    if not comfy_enabled():
        raise ValueError("尚未配置 ComfyUI 工作流。")
    story = data.get("story")
    validate_story(story)
    shot = shot_for(story, data.get("shot_id"))
    if not shot:
        raise ValueError("没有找到镜头。")
    try:
        workflow = json.loads(Path(WORKFLOW).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        raise ValueError("无法读取 ComfyUI API 格式工作流。") from None
    slots = {
        "$IMAGE_PROMPT": "。".join([story["format"], shot["subject"], shot["visual"], shot["style"]]),
        "$MOTION_PROMPT": shot["motion"], "$SECONDS": shot["seconds"],
    }
    workflow_inputs = set()

    def inject(value):
        if isinstance(value, dict):
            return {k: inject(v) for k, v in value.items()}
        if isinstance(value, list):
            return [inject(v) for v in value]
        if isinstance(value, str) and value in slots:
            workflow_inputs.add(value)
            return slots[value]
        return value

    graph = inject(workflow)
    if not isinstance(graph, dict) or not any(
        isinstance(node, dict) and "class_type" in node for node in graph.values()
    ) or not workflow_inputs.intersection({"$IMAGE_PROMPT", "$MOTION_PROMPT"}):
        raise ValueError("工作流必须为 API JSON，且至少有一个生成提示词占位项。")
    result = remote(COMFY_URL.rstrip("/") + "/prompt", {"prompt": graph})
    if not result.get("prompt_id"):
        raise ValueError("ComfyUI 未返回任务 ID。")
    return {"id": result["prompt_id"]}


def comfy_status(job):
    if not comfy_enabled() or not re.fullmatch(r"[a-zA-Z0-9-]{1,90}", job):
        raise ValueError("生成任务不可用。")
    run = remote(COMFY_URL.rstrip("/") + "/history/" + quote(job)).get(job)
    if not run:
        return {"state": "pending", "media": []}
    media = []
    for output in run.get("outputs", {}).values():
        for kind in ("images", "gifs", "videos"):
            for item in output.get(kind, []):
                if isinstance(item, dict) and item.get("filename") and item.get("type") in {"output", "temp"}:
                    url = COMFY_URL.rstrip("/") + "/view?" + urlencode({
                        "filename": item["filename"], "subfolder": item.get("subfolder", ""),
                        "type": item["type"],
                    })
                    media.append({"name": item["filename"], "url": url})
    state = "error" if run.get("status", {}).get("status_str") == "error" else "complete"
    return {"state": state, "media": media}


class App(BaseHTTPRequestHandler):
    def send_body(self, status, data, mime, filename=None):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        if filename:
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.end_headers()
        self.wfile.write(data)

    def send_json(self, obj, status=200):
        self.send_body(status, json.dumps(obj, ensure_ascii=False).encode(), "application/json; charset=utf-8")

    def do_GET(self):
        path = urlsplit(self.path).path
        if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
            self.send_json({"error": "请通过本地地址打开工作台。"}, 403)
            return
        try:
            if path == "/api/config":
                self.send_json({"model": bool(MODEL and MODEL_URL), "comfy": comfy_enabled()})
            elif path == "/api/sample":
                self.send_json(storyboard.load(ROOT / "sample.json"))
            elif path.startswith("/api/render/"):
                self.send_json(comfy_status(path.removeprefix("/api/render/")))
            else:
                name = path.lstrip("/") or "index.html"
                if name not in STATIC:
                    self.send_json({"error": "页面不存在。"}, 404)
                    return
                mime = mimetypes.guess_type(name)[0] or "application/octet-stream"
                self.send_body(200, (ROOT / name).read_bytes(), mime)
        except ValueError as exc:
            self.send_json({"error": str(exc)}, 400)

    def do_POST(self):
        try:
            if (self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}"
                    or self.headers.get("Origin") not in {None, f"http://127.0.0.1:{self.server.server_port}"}):
                self.send_json({"error": "请求必须来自本地工作台。"}, 403)
                return
            length = int(self.headers.get("Content-Length", 0))
            if not 0 < length <= MAX_BODY or self.headers.get_content_type() != "application/json":
                raise ValueError("请求大小或格式无效。")
            payload = json.loads(self.rfile.read(length))
            if not isinstance(payload, dict):
                raise ValueError("请求格式无效。")
            route = urlsplit(self.path).path
            if route == "/api/plan":
                self.send_json(plan(payload))
            elif route == "/api/propose":
                self.send_json(propose(payload))
            elif route == "/api/apply":
                validate_story(payload.get("story"))
                revised = storyboard.revise(payload["story"], payload.get("edit"))
                validate_story(revised)
                self.send_json(revised)
            elif route == "/api/validate":
                validate_story(payload.get("story"))
                self.send_json({"ok": True})
            elif route == "/api/lock":
                self.send_json(update_lock(payload))
            elif route == "/api/export":
                data, name = bundle(payload.get("story"), payload["story"]["revision"])
                self.send_body(200, data, "application/zip", name)
            elif route == "/api/render":
                self.send_json(render_shot(payload))
            else:
                self.send_json({"error": "接口不存在。"}, 404)
        except (ValueError, TypeError, KeyError, AttributeError) as exc:
            self.send_json({"error": str(exc)}, 400)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8768)
    with ThreadingHTTPServer(("127.0.0.1", parser.parse_args().port), App) as server:
        print(f"http://127.0.0.1:{server.server_port}", flush=True)
        server.serve_forever()
