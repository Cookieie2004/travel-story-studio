"""Apply one explicit storyboard edit or export prompts for manual use."""

import argparse
import copy
import json
from pathlib import Path


TEXT_FIELDS = ("purpose", "subject", "visual", "style", "motion")
EDITABLE_FIELDS = {*TEXT_FIELDS, "seconds", "reference"}
IMAGE_FIELDS = ("subject", "visual", "style")


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def save_new(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(content)


def positive_int(value):
    return type(value) is int and value > 0


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def validate(story):
    if not isinstance(story, dict):
        raise ValueError("Storyboard must be a JSON object.")
    for field in ("project", "audience", "channel", "format"):
        if not nonempty(story.get(field)):
            raise ValueError(f"Missing storyboard field: {field}.")
    for field in ("total_seconds", "revision"):
        if not positive_int(story.get(field)):
            raise ValueError(f"{field} must be a positive integer.")

    shots = story.get("shots")
    if not isinstance(shots, list) or not shots:
        raise ValueError("Add at least one shot.")
    seen = set()
    for shot in shots:
        if not isinstance(shot, dict) or not nonempty(shot.get("id")):
            raise ValueError("Every shot needs a nonempty ID.")
        shot_id = shot["id"]
        if shot_id in seen:
            raise ValueError(f"Duplicate shot ID: {shot_id}.")
        seen.add(shot_id)
        for field in TEXT_FIELDS:
            if not nonempty(shot.get(field)):
                raise ValueError(f"{shot_id}: invalid {field}.")
        if not positive_int(shot.get("seconds")) or not isinstance(shot.get("reference"), str):
            raise ValueError(f"{shot_id}: invalid duration or reference.")
        locks = shot.get("locked_fields", [])
        if not isinstance(locks, list) or any(
            not isinstance(field, str) or field not in EDITABLE_FIELDS | {"*"} for field in locks
        ):
            raise ValueError(f"{shot_id}: invalid locked_fields.")
    if sum(shot["seconds"] for shot in shots) != story["total_seconds"]:
        raise ValueError("Shot durations must add up to total_seconds.")


def revise(story, edit):
    if not isinstance(edit, dict) or set(edit) != {"shot_id", "changes"}:
        raise ValueError("Edit must contain shot_id and changes.")
    changes = edit["changes"]
    if not isinstance(changes, dict) or not changes or set(changes) - EDITABLE_FIELDS:
        raise ValueError("Only explicitly allowed shot fields can change.")
    revised = copy.deepcopy(story)
    shot = next((item for item in revised["shots"] if item["id"] == edit["shot_id"]), None)
    if shot is None:
        raise ValueError(f"Unknown shot: {edit['shot_id']}.")
    locks = set(shot.get("locked_fields", []))
    if "*" in locks or locks.intersection(changes):
        raise ValueError(f"{shot['id']}: the requested shot or field is locked.")
    if all(shot[field] == value for field, value in changes.items()):
        raise ValueError("No changes to apply.")
    shot.update(changes)
    revised["revision"] += 1
    validate(revised)
    return revised


def export(story):
    lines = [
        f"# {story['project']} v{story['revision']}",
        "",
        f"面向{story['audience']}，用于{story['channel']}，"
        f"{story['format']}，共 {story['total_seconds']} 秒。",
    ]
    for shot in story["shots"]:
        image_prompt = "。".join(shot[field].rstrip("。") for field in IMAGE_FIELDS)
        lines += [
            "", f"## {shot['id']} · {shot['seconds']} 秒", "",
            shot["purpose"], "",
            f"参考素材：{shot['reference'] or '未指定'}", "",
            "**关键帧 Prompt**", "",
            f"{story['format']}。{image_prompt}。", "",
            "**图生视频 Prompt**", "",
            f"使用已选关键帧，保留主体、构图与整体色调。{shot['motion'].rstrip('。')}。"
            f"目标时长 {shot['seconds']} 秒。",
        ]
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("revise", "export"):
        sub = commands.add_parser(command)
        sub.add_argument("storyboard", type=Path)
        if command == "revise":
            sub.add_argument("edit", type=Path)
        sub.add_argument("output", type=Path)
    args = parser.parse_args()

    try:
        story = load(args.storyboard)
        validate(story)
        if args.command == "revise":
            result = revise(story, load(args.edit))
            content = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
        else:
            content = export(story)
        save_new(args.output, content)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Error: {error}\n")


if __name__ == "__main__":
    main()
