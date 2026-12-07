#!/usr/bin/env python3
"""
汇芯爆款 (Huixin Baokuan) · 本地智能体无感自动归档同步器 (hxbk-sync.py)
一次绑定，永久无感：
- 本地做完的视频 -> 自动归档到工作台「视频中心」对应产线（宣传片/教程/口播/心理科普/3D地图/人物传记/文哲）
- 本地写完的文章 -> 自动归档到工作台「文章中心」对应渠道（公众号/知识星球/朋友圈文案库）
- 网页新建的任务 -> 自动感知领单、回传成品并更新状态，无需每次说任何暗号
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

CONFIG_DIR = Path.home() / ".hxbaokuan"
CONFIG_FILE = CONFIG_DIR / "config.json"
DEFAULT_URL = os.environ.get("HXBK_SYNC_URL", "http://127.0.0.1:13000").rstrip("/")

# 核心开源通用技能包（首次绑定自动同步至 ~/.agents/skills 及本地智能体目录）
CORE_OPEN_SKILLS = [
    {"id": "hit-title-expert-skill", "name": "爆款标题专家", "repo": "https://github.com/sixwei2025/hit-title-expert-skill"},
    {"id": "huixin-moments-writer", "name": "汇芯朋友圈文案专家", "repo": "https://github.com/sixwei2025/huixin-moments-writer"},
    {"id": "gzh-million-layout-skill", "name": "公众号百万排版", "repo": "https://github.com/sixwei2025/gzh-million-layout-skill"},
    {"id": "wechat-cover-skill", "name": "公众号杂志封面", "repo": "https://github.com/sixwei2025/wechat-cover-skill"},
    {"id": "workbuddy-wechat-autopilot", "name": "公众号全自动写作与排版", "repo": "https://github.com/sixwei2025/workbuddy-wechat-autopilot"},
    {"id": "ai-tool-review-wechat-skill", "name": "AI工具评测长文", "repo": "https://github.com/sixwei2025/ai-tool-review-wechat-skill"},
]


def _detect_browser() -> str | None:
    for name in ("google-chrome", "chromium", "chromium-browser", "msedge", "chrome"):
        found = shutil.which(name)
        if found:
            return found
    sys_name = platform.system()
    candidates: list[Path] = []
    if sys_name == "Darwin":
        candidates = [
            Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
            Path("/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"),
        ]
    elif sys_name == "Windows":
        local_app = Path(os.environ.get("LOCALAPPDATA", ""))
        prog_files = Path(os.environ.get("PROGRAMFILES", "C:/Program Files"))
        prog_x86 = Path(os.environ.get("PROGRAMFILES(X86)", "C:/Program Files (x86)"))
        candidates = [
            prog_files / "Google/Chrome/Application/chrome.exe",
            prog_x86 / "Google/Chrome/Application/chrome.exe",
            local_app / "Google/Chrome/Application/chrome.exe",
            prog_x86 / "Microsoft/Edge/Application/msedge.exe",
            prog_files / "Microsoft/Edge/Application/msedge.exe",
        ]
    for p in candidates:
        if p.is_file():
            return str(p)
    return None


def run_doctor() -> dict:
    sys_name = platform.system()
    checks = {
        "python3": bool(shutil.which("python3") or shutil.which("python")),
        "git": bool(shutil.which("git")),
        "node": bool(shutil.which("node")),
        "ffmpeg": bool(shutil.which("ffmpeg")),
        "ffprobe": bool(shutil.which("ffprobe")),
        "chrome_or_edge": bool(_detect_browser()),
    }
    missing = [k for k, ok in checks.items() if not ok]
    hints = []
    if not checks["ffmpeg"] or not checks["ffprobe"]:
        hints.append("brew install ffmpeg" if sys_name == "Darwin" else "winget install Gyan.FFmpeg")
    if not checks["node"]:
        hints.append("brew install node" if sys_name == "Darwin" else "winget install OpenJS.NodeJS.LTS")
    if not checks["git"]:
        hints.append("xcode-select --install" if sys_name == "Darwin" else "winget install Git.Git")
    if not checks["chrome_or_edge"]:
        hints.append("请安装 Google Chrome 或 Microsoft Edge（用于网页排版预览与视频封面渲染）")
    return {
        "os": sys_name,
        "checks": checks,
        "missing": missing,
        "universalSkillsReady": checks["python3"],
        "heavyVideoSkillsReady": checks["python3"] and checks["ffmpeg"] and checks["node"] and checks["chrome_or_edge"],
        "installHints": hints,
    }


def _link_or_copy_skill(src: Path, dest: Path, force: bool = False) -> None:
    if dest.exists() or dest.is_symlink():
        if not force:
            return
        if dest.is_symlink() or dest.is_file():
            dest.unlink()
        else:
            shutil.rmtree(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if platform.system() == "Windows":
        try:
            res = subprocess.run(
                ["cmd", "/c", "mklink", "/J", str(dest), str(src)],
                capture_output=True,
                text=True,
                timeout=15,
            )
            if res.returncode == 0 and dest.exists():
                return
        except Exception:
            pass
    try:
        dest.symlink_to(src, target_is_directory=True)
    except Exception:
        shutil.copytree(src, dest, dirs_exist_ok=True)


def _fetch_repo_tree(repo_url: str, tmp_dir: Path) -> Path:
    repo_dir = tmp_dir / "repo"
    if shutil.which("git"):
        res = subprocess.run(
            ["git", "clone", "--depth", "1", f"{repo_url}.git", str(repo_dir)],
            capture_output=True,
            text=True,
            timeout=60,
        )
        if res.returncode == 0 and repo_dir.is_dir():
            git_meta = repo_dir / ".git"
            if git_meta.exists():
                shutil.rmtree(git_meta, ignore_errors=True)
            return repo_dir
    for branch in ("main", "master"):
        zip_url = f"{repo_url}/archive/refs/heads/{branch}.zip"
        zip_path = tmp_dir / f"{branch}.zip"
        try:
            urllib.request.urlretrieve(zip_url, zip_path)
            with zipfile.ZipFile(zip_path, "r") as zf:
                zf.extractall(tmp_dir)
            extracted = [p for p in tmp_dir.iterdir() if p.is_dir() and p.name != "repo"]
            if extracted:
                return extracted[0]
        except Exception:
            continue
    raise RuntimeError(f"无法下载技能仓库: {repo_url}")


def sync_core_skills(force: bool = False) -> dict:
    primary_root = Path.home() / ".agents" / "skills"
    primary_root.mkdir(parents=True, exist_ok=True)
    agent_skill_roots = [
        Path.home() / ".workbuddy" / "skills",
        Path.home() / ".codex" / "skills",
        Path.home() / ".claude" / "skills",
        Path.home() / ".gemini" / "skills",
        Path.home() / ".qwen" / "skills",
        Path.home() / ".trae" / "skills",
    ]
    active_agent_roots = [r for r in agent_skill_roots if r.parent.exists()]

    installed: list[str] = []
    skipped: list[str] = []
    failed: list[dict] = []

    for item in CORE_OPEN_SKILLS:
        sid = item["id"]
        repo_url = item["repo"]
        target_dir = primary_root / sid
        if target_dir.is_dir() and not force:
            skipped.append(sid)
            for ar in active_agent_roots:
                _link_or_copy_skill(target_dir, ar / sid, force=False)
            continue
        try:
            with tempfile.TemporaryDirectory(prefix=f"hxbk_skill_{sid}_") as td:
                repo_root = _fetch_repo_tree(repo_url, Path(td))
                if (repo_root / "SKILL.md").is_file():
                    if target_dir.exists():
                        shutil.rmtree(target_dir, ignore_errors=True)
                    shutil.copytree(repo_root, target_dir)
                    installed.append(sid)
                    for ar in active_agent_roots:
                        _link_or_copy_skill(target_dir, ar / sid, force=force)
                sub_skills_dir = repo_root / "skills"
                if sub_skills_dir.is_dir():
                    for sub in sub_skills_dir.iterdir():
                        if not sub.is_dir():
                            continue
                        sub_target = primary_root / sub.name
                        if sub_target.is_dir() and not force:
                            skipped.append(sub.name)
                        else:
                            if sub_target.exists():
                                shutil.rmtree(sub_target, ignore_errors=True)
                            shutil.copytree(sub, sub_target)
                            installed.append(sub.name)
                        for ar in active_agent_roots:
                            _link_or_copy_skill(sub_target, ar / sub.name, force=force)
        except Exception as exc:
            failed.append({"id": sid, "error": str(exc)})

    return {
        "primaryDir": str(primary_root),
        "linkedAgentDirs": [str(r) for r in active_agent_roots],
        "installed": installed,
        "skipped": skipped,
        "failed": failed,
    }


CDN_SKILLS_BUNDLE_URL = "https://dl.hxbaokuan.com/downloads/skills-bundle.zip"


def sync_all_skills(
    base_url: str,
    headers: dict | None = None,
    force: bool = False,
    skill_ids: list[str] | None = None,
) -> dict:
    """Download desensitized skills-bundle.zip from desktop/CDN and install into ~/.agents/skills."""
    primary_root = Path.home() / ".agents" / "skills"
    primary_root.mkdir(parents=True, exist_ok=True)
    agent_skill_roots = [
        Path.home() / ".workbuddy" / "skills",
        Path.home() / ".codex" / "skills",
        Path.home() / ".claude" / "skills",
        Path.home() / ".gemini" / "skills",
        Path.home() / ".qwen" / "skills",
        Path.home() / ".trae" / "skills",
    ]
    active_agent_roots = [r for r in agent_skill_roots if r.parent.exists()]
    wanted = {s.strip() for s in (skill_ids or []) if s and s.strip()}

    candidate_urls = [f"{base_url.rstrip('/')}/skills-bundle.zip"]
    if CDN_SKILLS_BUNDLE_URL not in candidate_urls:
        candidate_urls.append(CDN_SKILLS_BUNDLE_URL)

    last_err: Exception | None = None
    for bundle_url in candidate_urls:
        try:
            with tempfile.TemporaryDirectory(prefix="hxbk_bundle_") as td:
                zip_path = Path(td) / "skills-bundle.zip"
                req_headers = headers or {} if bundle_url.startswith(base_url.rstrip("/")) else {}
                req = urllib.request.Request(bundle_url, headers=req_headers)
                with urllib.request.urlopen(req, timeout=90) as resp:
                    zip_path.write_bytes(resp.read())
                with zipfile.ZipFile(zip_path, "r") as zf:
                    if wanted:
                        top_names = {n.split("/")[0] for n in zf.namelist() if "/" in n}
                        if not wanted.issubset(top_names) and bundle_url != CDN_SKILLS_BUNDLE_URL:
                            # Local bundle outdated; continue to CDN bundle
                            continue
                        members = [n for n in zf.namelist() if n.split("/")[0] in wanted]
                        extract_root = Path(td) / "extracted"
                        zf.extractall(extract_root, members=members)
                    else:
                        extract_root = Path(td) / "extracted"
                        zf.extractall(extract_root)
                installed: list[str] = []
                skipped: list[str] = []
                if extract_root.is_dir():
                    for skill_dir in sorted(extract_root.iterdir()):
                        if not skill_dir.is_dir():
                            continue
                        target_dir = primary_root / skill_dir.name
                        if target_dir.is_dir() and not force:
                            skipped.append(skill_dir.name)
                        else:
                            if target_dir.exists():
                                shutil.rmtree(target_dir, ignore_errors=True)
                            shutil.copytree(skill_dir, target_dir)
                            installed.append(skill_dir.name)
                        for ar in active_agent_roots:
                            _link_or_copy_skill(target_dir, ar / skill_dir.name, force=force)
                missing = sorted(wanted - set(installed) - set(skipped)) if wanted else []
                return {
                    "source": bundle_url,
                    "primaryDir": str(primary_root),
                    "linkedAgentDirs": [str(r) for r in active_agent_roots],
                    "installed": installed,
                    "skipped": skipped,
                    "missing": missing,
                    "failed": [],
                }
        except Exception as err:
            last_err = err
            continue

    res = sync_core_skills(force=force)
    res["source"] = f"github_fallback (bundle_error: {last_err})"
    return res


def cmd_doctor(_args):
    print(json.dumps({"ok": True, "doctor": run_doctor()}, ensure_ascii=False, indent=2))


def cmd_skills_sync(args):
    base_url, headers = build_auth_headers(args.url, args.license, args.token)
    raw_skill = getattr(args, "skill", "") or ""
    skill_ids = [s.strip() for s in raw_skill.split(",") if s.strip()]
    if getattr(args, "github", False):
        res = sync_core_skills(force=getattr(args, "force", False))
    else:
        res = sync_all_skills(
            base_url,
            headers=headers,
            force=getattr(args, "force", False),
            skill_ids=skill_ids or None,
        )
    print(json.dumps({"ok": True, "skills": res}, ensure_ascii=False, indent=2))


def load_config() -> dict:
    if CONFIG_FILE.is_file():
        try:
            return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def save_config(cfg: dict) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")


def infer_video_line(title: str, desc: str = "", path_str: str = "") -> str:
    text = f"{title} {desc} {path_str}"
    if re.search(r"教程|实操|手把手|保姆级|安装|怎么用|指南|配置|攻略|入门", text):
        return "教程"
    if re.search(r"心理|情绪|焦虑|内耗|原生家庭|依恋|抑郁|共情|人格|潜意识", text):
        return "心理科普"
    if re.search(r"地图|地理|战役|疆域|地形|山脉|河流|3D|沙盘|朝代", text, re.I):
        return "3D地图"
    if re.search(r"传记|一生|发家史|生平|传奇|商业人物|人物志", text):
        return "人物传记"
    if re.search(r"哲学|文学|庄子|王阳明|尼采|叔本华|苏轼|认知觉醒|人生感悟", text):
        return "文哲"
    if re.search(r"宣传片|发布|开源|上线|工作台|流水线|神器|首发|展示", text):
        return "宣传片"
    return "口播"


def infer_article_channel(title: str, body_text: str, path_str: str = "") -> str:
    combined = f"{title} {path_str} {body_text[:400]}"
    if re.search(r"知识星球|星球|zsxq|专栏|内参|会员日更|打卡", combined, re.I):
        return "知识星球"
    if re.search(r"朋友圈|moments|短文案|私域文案", combined, re.I):
        return "朋友圈"
    clean_len = len(re.sub(r"\s+", "", body_text))
    if clean_len <= 260 and "#" not in body_text[:50]:
        return "朋友圈"
    return "公众号"


def build_auth_headers(url: str, license_code: str = "", token: str = "") -> tuple[str, dict]:
    cfg = load_config()
    final_url = (url or cfg.get("url") or DEFAULT_URL).rstrip("/")
    final_lic = (license_code or os.environ.get("HXBK_LICENSE_CODE") or cfg.get("licenseCode") or "").strip()
    final_tok = (token or os.environ.get("HXBK_ADMIN_TOKEN") or cfg.get("adminToken") or "").strip()
    headers = {}
    if final_tok:
        headers["x-admin-token"] = final_tok
    if final_lic and not final_lic.startswith("<"):
        headers["x-license-code"] = final_lic
    return final_url, headers


def upload_media(base_url: str, headers: dict, file_path: Path, kind: str) -> str:
    boundary = f"----HXBKUpload{os.getpid()}{int(dt.datetime.now().timestamp())}"
    data = file_path.read_bytes()
    ext = file_path.suffix.lower()
    mime = {
        ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
        ".webp": "image/webp", ".gif": "image/gif",
        ".mp4": "video/mp4", ".mov": "video/quicktime", ".m4v": "video/mp4",
    }.get(ext, "application/octet-stream")
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="kind"\r\n\r\n{kind}\r\n'
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{file_path.name}"\r\n'
        f"Content-Type: {mime}\r\n\r\n"
    ).encode("utf-8") + data + f"\r\n--{boundary}--\r\n".encode("utf-8")
    req_headers = {**headers, "Content-Type": f"multipart/form-data; boundary={boundary}"}
    req = urllib.request.Request(f"{base_url}/api/sync/upload-media", data=body, method="POST", headers=req_headers)
    with urllib.request.urlopen(req, timeout=180) as resp:
        res = json.loads(resp.read().decode("utf-8"))
    if not res.get("ok") or not res.get("url"):
        raise RuntimeError(f"媒体上传失败: {res}")
    return str(res["url"])


def prepare_streaming_video(video_path: Path, tmp_dir: Path) -> Path:
    try:
        out = subprocess.check_output(
            [
                "ffprobe", "-v", "error", "-select_streams", "v:0",
                "-show_entries", "stream=width,height,r_frame_rate:format=bit_rate",
                "-of", "json", str(video_path),
            ],
            text=True,
            stderr=subprocess.DEVNULL,
        )
        info = json.loads(out)
        st = (info.get("streams") or [{}])[0]
        fmt = info.get("format") or {}
        bitrate = int(fmt.get("bit_rate") or 0)
        fps_str = str(st.get("r_frame_rate") or "30/1")
        num, _, den = fps_str.partition("/")
        fps = float(num) / max(1.0, float(den or 1.0))
        if 0 < bitrate <= 1_750_000 and fps <= 31.0 and video_path.suffix.lower() == ".mp4":
            return video_path
        out_mp4 = tmp_dir / f"{video_path.stem}_stream.mp4"
        subprocess.run(
            [
                "ffmpeg", "-y", "-i", str(video_path),
                "-vf", "scale='min(1920,iw)':'min(1920,ih)':force_original_aspect_ratio=decrease:force_divisible_by=2",
                "-c:v", "libx264", "-preset", "medium", "-profile:v", "high", "-level", "4.1", "-pix_fmt", "yuv420p",
                "-r", "30", "-g", "60", "-crf", "22", "-maxrate", "1500k", "-bufsize", "3000k",
                "-c:a", "aac", "-b:a", "160k", "-ar", "48000",
                "-movflags", "+faststart",
                str(out_mp4),
            ],
            check=True,
            capture_output=True,
        )
        return out_mp4
    except Exception:
        return video_path


def extract_auto_cover(video_path: Path, tmp_dir: Path) -> Path:
    out_jpg = tmp_dir / f"{video_path.stem}_cover.jpg"
    subprocess.run(
        [
            "ffmpeg", "-y", "-ss", "0.05", "-i", str(video_path),
            "-frames:v", "1", "-q:v", "2", str(out_jpg),
        ],
        check=True,
        capture_output=True,
    )
    return out_jpg


def probe_video(video_path: Path) -> tuple[str, str]:
    try:
        out = subprocess.check_output(
            [
                "ffprobe", "-v", "error", "-select_streams", "v:0",
                "-show_entries", "stream=width,height:format=duration",
                "-of", "json", str(video_path),
            ],
            text=True,
            stderr=subprocess.DEVNULL,
        )
        info = json.loads(out)
        streams = info.get("streams") or [{}]
        w = int(streams[0].get("width") or 1920)
        h = int(streams[0].get("height") or 1080)
        dur = float((info.get("format") or {}).get("duration") or 30.0)
        sec = max(1, int(round(dur)))
        orient = "竖屏" if h > w else "横屏"
        ratio = "9:16" if h > w else "16:9"
        return f"{sec // 60}:{sec % 60:02d} · {orient}", ratio
    except Exception:
        return "0:30 · 横屏", "16:9"


def _clean_subtitle_or_script_text(raw: str) -> str:
    text = raw.replace("\r\n", "\n")
    text = re.sub(r"^WEBVTT.*$", "", text, flags=re.M)
    text = re.sub(r"^\d+\s*$", "", text, flags=re.M)
    text = re.sub(r"^\d{2}:\d{2}:\d{2}[,.]\d{3}\s*-->\s*\d{2}:\d{2}:\d{2}[,.]\d{3}.*$", "", text, flags=re.M)
    text = re.sub(r"<[^>]+>", "", text)
    lines = [ln.strip() for ln in text.splitlines() if ln.strip() and not ln.strip().startswith("#")]
    return re.sub(r"\s+", " ", " ".join(lines)).strip()[:2500]


def extract_video_script_excerpt(video_path: Path, explicit_path: str = "", explicit_text: str = "") -> str:
    if (explicit_text or "").strip():
        return _clean_subtitle_or_script_text(explicit_text)
    if (explicit_path or "").strip():
        p = Path(explicit_path).expanduser().resolve()
        if p.is_file():
            return _clean_subtitle_or_script_text(p.read_text(encoding="utf-8", errors="ignore"))
    search_dirs = [video_path.parent]
    if video_path.parent.parent != video_path.parent:
        search_dirs.append(video_path.parent.parent)
        for sub in ("01_script", "02_audio", "04_subtitles", "script", "scripts", "subtitles"):
            cand_dir = video_path.parent.parent / sub
            if cand_dir.is_dir():
                search_dirs.append(cand_dir)
    for d in search_dirs:
        if not d.is_dir():
            continue
        for pat in (f"{video_path.stem}.srt", f"{video_path.stem}.vtt", "*.srt", "*.vtt", "*口播*.txt", "*口播*.md", "*script*.txt", "*script*.md", "*narration*.txt"):
            for m in sorted(d.glob(pat)):
                if m.is_file() and 40 <= m.stat().st_size <= 200_000:
                    cleaned = _clean_subtitle_or_script_text(m.read_text(encoding="utf-8", errors="ignore"))
                    if len(cleaned) >= 30:
                        return cleaned
    return ""


AGENT_MEMORY_MAP = {
    "antigravity": [Path.home() / ".gemini" / "GEMINI.md"],
    "claude": [Path.home() / ".claude" / "CLAUDE.md"],
    "codex": [Path.home() / ".codex" / "AGENTS.md"],
    "workbuddy": [Path.home() / "Workbuddy" / "AGENTS.md", Path.home() / ".workbuddy" / "AGENTS.md"],
    "qwen": [Path.home() / ".qwen" / "QWEN.md"],
    "doubao": [Path.home() / ".doubao" / "AGENTS.md", Path.home() / ".trae" / "rules" / "hxbaokuan.md"],
}


def cmd_init(args):
    url = (args.url or DEFAULT_URL).rstrip("/")
    lic = (args.license or "").strip()
    tok = (args.token or "").strip()
    cfg = load_config()
    cfg["url"] = url
    if lic and not lic.startswith("<"):
        cfg["licenseCode"] = lic
    if tok:
        cfg["adminToken"] = tok
    cfg["boundAt"] = dt.datetime.now().isoformat()
    save_config(cfg)

    rule_block = (
        "<!-- HXBAOKUAN_AUTO_SYNC_START -->\n"
        "## 汇芯爆款工作台 · 无感自动归档规则（永久生效，无需用户说暗号）\n\n"
        f"已绑定汇芯爆款工作台（地址：`{url}`，本地同步器：`~/.hxbaokuan/hxbk-sync.py`）。\n"
        "以后在本地执行任何创作任务时，**无需等待用户说任何暗号或口令，完成即自动归档到工作台对应位置**：\n\n"
        "1. **做完任何视频 → 自动发往「工作台 · 视频中心」对应产线（携带高流量四件套与口播稿）**：\n"
        "   每次在本地导出视频成片后，立即自动执行：\n"
        "   `python3 ~/.hxbaokuan/hxbk-sync.py video --video <成片.mp4> --cover <封面.jpg> --title \"<≤30字爆款主标题>\" --short-title \"<≤16字无标点短标题>\" --desc \"<80~150字痛点看点简介>\" --tags \"<4个高流量话题>\" --line \"<宣传片|教程|口播|心理科普|3D地图|人物传记|文哲|auto>\"`\n"
        "   （脚本会自动收集同工程口播稿/字幕并锁定已精写四件套，防止发布确认单二次覆盖；若未传 `--cover` 会自动截取首帧）。\n"
        "2. **写完任何文章/文案 → 自动发往「工作台 · 文章中心」对应渠道**：\n"
        "   - 公众号文章：`python3 ~/.hxbaokuan/hxbk-sync.py article --file <文稿.md> --channel 公众号`\n"
        "   - 知识星球长文/专栏：`python3 ~/.hxbaokuan/hxbk-sync.py article --file <文稿.md> --channel 知识星球`\n"
        "   - 朋友圈文案：`python3 ~/.hxbaokuan/hxbk-sync.py moments --file <文案.md或.txt>`\n"
        "   （若未指定 `--channel` 或传 `auto`，脚本会自动识别并归入公众号、知识星球或朋友圈文案库）。\n"
        "3. **工作台任务自动接力**：\n"
        "   当用户在工作台创建了待办任务，或提到做工作台里的选题时，直接运行 `python3 ~/.hxbaokuan/hxbk-sync.py tasks` 查看并领单，做完后自动推送成品并调用 `--done <任务ID>` 闭环。\n"
        "4. **全套技能已就绪 & 环境体检**：\n"
        "   桌面端「技能管家」脱敏技能包已自动同步至 `~/.agents/skills`（及本机 Codex / Claude Code / Antigravity / WorkBuddy / 千问 / 豆包 Trae 技能目录），如执行重度视频技能可先运行 `python3 ~/.hxbaokuan/hxbk-sync.py doctor` 体检。\n"
        "<!-- HXBAOKUAN_AUTO_SYNC_END -->"
    )

    raw_agents = str(getattr(args, "agents", "") or "").strip()
    selected_agents = [a.strip().lower() for a in raw_agents.split(",") if a.strip()] if raw_agents else []
    memory_targets: list[tuple[Path, bool]] = []
    if selected_agents:
        for aid in selected_agents:
            for p in AGENT_MEMORY_MAP.get(aid, []):
                memory_targets.append((p, True))
    else:
        for paths in AGENT_MEMORY_MAP.values():
            for p in paths:
                memory_targets.append((p, False))
        if (Path.home() / "AGENTS.md").is_file():
            memory_targets.append((Path.home() / "AGENTS.md", False))

    updated_files = []
    seen_targets: set[str] = set()
    for target, create_if_missing in memory_targets:
        t_str = str(target)
        if t_str in seen_targets:
            continue
        seen_targets.add(t_str)
        try:
            if not target.parent.exists():
                if create_if_missing:
                    target.parent.mkdir(parents=True, exist_ok=True)
                else:
                    continue
            existing = target.read_text(encoding="utf-8") if target.is_file() else ""
            if "<!-- HXBAOKUAN_AUTO_SYNC_START -->" in existing:
                new_text = re.sub(
                    r"<!-- HXBAOKUAN_AUTO_SYNC_START -->.*?<!-- HXBAOKUAN_AUTO_SYNC_END -->",
                    rule_block,
                    existing,
                    flags=re.S,
                )
            else:
                new_text = (existing.rstrip() + "\n\n" + rule_block + "\n").lstrip()
            target.write_text(new_text, encoding="utf-8")
            updated_files.append(t_str)
        except Exception:
            pass

    skills_res = None
    if not getattr(args, "skip_skills", False):
        _, auth_headers = build_auth_headers(url, lic, tok)
        skills_res = sync_all_skills(url, headers=auth_headers, force=getattr(args, "force_skills", False))
    doctor_res = run_doctor()

    print(json.dumps({
        "ok": True,
        "message": "汇芯爆款本地智能体已永久绑定！支持 Antigravity / Claude Code / Codex / WorkBuddy / 千问办公 / 豆包工作无感归档。",
        "configFile": str(CONFIG_FILE),
        "updatedMemoryFiles": updated_files,
        "skillsSync": skills_res,
        "doctor": doctor_res,
    }, ensure_ascii=False))


# 诱导互动话术：写进标题/简介/话题会被平台判定诱导评论并限流（2026-12-05 实测流量归零），
# 评论引导只允许放在视频正文结尾的口播与字幕里。
_ENGAGEMENT_BAIT_RES = [
    re.compile(r"[^。！？!?\n，,；;]*(?:评论区|评论|留言区?|弹幕)\s*(?:里|中)?\s*(?:回复|扣|打|留言|输入|发送|发)[^。！？!?\n]*[。！？!?]?"),
    re.compile(r"[^。！？!?\n，,；;]*(?:私信|关注我?|点赞|收藏|三连)[^。！？!?，,\n]{0,10}(?:领取|免费领|发你|发给你|送你)[^。！？!?\n]*[。！？!?]?"),
    re.compile(r"[^。！？!?\n，,；;]*扣\s*[「“\"']?[0-9一二三四五六七八九十]+[」”\"']?[^。！？!?\n]*[。！？!?]?"),
]
_BAIT_LEADIN_RE = re.compile(r"[，,]?\s*(?:想要|需要|想领|要)[^，,。！？!?\n#]{0,24}的[，,](?=\s*(?:$|[#\n]))")


def has_engagement_bait(text):
    t = str(text or "")
    return any(rx.search(t) for rx in _ENGAGEMENT_BAIT_RES)


def strip_engagement_bait(text):
    src = str(text or "")
    if not has_engagement_bait(src):
        return src.strip()
    out = src
    for rx in _ENGAGEMENT_BAIT_RES:
        out = rx.sub("", out)
    out = _BAIT_LEADIN_RE.sub("", out)
    m = re.search(r"\s#[^\s#]", out)
    body, tail = (out[:m.start()], out[m.start():]) if m else (out, "")
    body = re.sub(r"[，,；;：:、\s]+$", "", body)
    body = re.sub(r"[ \t]{2,}", " ", body)
    if tail and body and not re.search(r"[。！？!?.…」》]$", body):
        body += "。"
    return re.sub(r"^[\s，,、；;：:]+", "", body + tail).strip()


_COMPLETE_SHORT_TAIL_RE = re.compile(
    r"^(?:太香了?|太强了?|真香|必看|亲测|实测|全流程|干货|教程|攻略|合集|来了|上线了?|绝了|封神了?|稳了|炸裂|天花板|快收藏|快试试|直接用|收藏|避坑|复盘|拆解|实操|上手|入门|闭环|提效|翻倍|省一半|零门槛|免费|开源|首发|更新了?)$"
)
_DANGLING_TAIL_PREFIX_RE = re.compile(
    r"^(?:还会|还能|还可|并且|而且|但是|不过|甚至|同时|顺便|不仅|竟然|居然|结果|其实|因为|所以|如果|只要|还有|还带|也能|也会|又能|又会|以及|或者|还是|怎么|如何|为什么)"
)
_DANGLING_TAIL_SUFFIX_RE = re.compile(
    r"[的得地和与及并且还会能可把被让在从到为用对向往自不没无]$"
)


def clamp_main_title(raw_title: str, max_len: int = 30) -> str:
    """按标点与词边界语义收口主标题（≤max_len字），绝不腰斩半个词。"""
    s = re.sub(r"\s+", " ", str(raw_title or "")).strip()
    if not s:
        return ""
    if len(s) == max_len:
        m = re.match(r"^(.*)[：:，,！!？?｜|—。；;]([^：:，,！!？?｜|—。；;]+)$", s)
        if m:
            head = re.sub(r"[：:，,！!？?｜|—。；;\s]+$", "", m.group(1)).strip()
            tail = m.group(2).strip()
            looks_dangling = (
                len(tail) <= 3
                and not _COMPLETE_SHORT_TAIL_RE.match(tail)
                and (
                    bool(_DANGLING_TAIL_PREFIX_RE.match(tail))
                    or bool(_DANGLING_TAIL_SUFFIX_RE.search(tail))
                    or len(tail) <= 2
                )
            )
            if len(head) >= 10 and looks_dangling:
                return head
        return s
    if len(s) < max_len:
        return s

    parts = [p for p in re.split(r"([：:，,！!？?｜|—。；;]+)", s) if p]
    acc = ""
    for p in parts:
        cand = acc + p
        if len(cand) <= max_len:
            acc = cand
        else:
            break
    cleaned = re.sub(r"[：:，,！!？?｜|—。；;\s]+$", "", acc).strip()
    if len(cleaned) >= 8:
        return cleaned

    cut = s[:max_len]
    if re.search(r"[A-Za-z0-9]$", cut) and re.match(r"^[A-Za-z0-9]", s[max_len:]):
        cut = re.sub(r"[A-Za-z0-9]+$", "", cut)
    last_space = cut.rfind(" ")
    if last_space >= 10:
        cut = cut[:last_space]
    return re.sub(r"[：:，,！!？?｜|—。；;\s]+$", "", cut).strip() or s[:max_len].strip()


def cmd_video(args):
    base_url, headers = build_auth_headers(args.url, args.license, args.token)
    video_path = Path(args.video).expanduser().resolve()
    if not video_path.is_file():
        raise FileNotFoundError(f"未找到视频文件: {video_path}")

    raw_title_input = (args.title or video_path.stem).strip()
    title = clamp_main_title(raw_title_input, 30)
    if len(raw_title_input) > 30 and title != raw_title_input:
        print(f"⚠️ 原标题超过 30 字（{len(raw_title_input)}字），已按语义分句收口为「{title}」（{len(title)}字），避免半句硬截断。", file=sys.stderr)
    raw_short = re.sub(r"[^\w\s\u4e00-\u9fff]", " ", str(getattr(args, "short_title", "") or "")).strip()
    raw_short = re.sub(r"\s+", " ", raw_short)[:16]
    headline = raw_short if len(raw_short) >= 4 else re.sub(r"[^\w\s\u4e00-\u9fff]", "", title)[:16]
    clean_desc = str(args.desc or "").strip()
    raw_tags = str(getattr(args, "tags", "") or "").strip()
    tags_list = [t.lstrip("#").strip() for t in re.split(r"[\s,，、#]+", raw_tags) if t.lstrip("#").strip()][:6]
    _bait_hits = []
    _t2 = strip_engagement_bait(title) or title
    if _t2 != title:
        _bait_hits.append("标题")
        title = clamp_main_title(_t2, 30)
    _d2 = strip_engagement_bait(clean_desc)
    if _d2 != clean_desc:
        _bait_hits.append("简介")
        clean_desc = _d2
    _tags2 = [t for t in tags_list if not strip_engagement_bait(t) == "" and not re.search(r"评论|私信|扣\d|领取", t)]
    if len(_tags2) != len(tags_list):
        _bait_hits.append("话题")
        tags_list = _tags2
    if _bait_hits:
        print(f"⚠️ 已从{'/'.join(_bait_hits)}中去掉「评论区回复/私信领取」类诱导互动话术（会被平台限流），评论引导请只放在视频结尾口播与字幕里。", file=sys.stderr)

    line = (args.line or "auto").strip()
    if line in ("", "auto", "自动"):
        line = infer_video_line(title, clean_desc, str(video_path))

    vid = hashlib.sha1(str(video_path).encode("utf-8")).hexdigest()[:16]
    dur_str, ratio = probe_video(video_path)
    today = dt.date.today().isoformat()

    with tempfile.TemporaryDirectory(prefix="hxbk_v_") as td:
        td_path = Path(td)
        if args.cover and Path(args.cover).expanduser().is_file():
            cover_path = Path(args.cover).expanduser().resolve()
        else:
            cover_path = extract_auto_cover(video_path, td_path)

        stream_video = prepare_streaming_video(video_path, td_path)
        video_url = upload_media(base_url, headers, stream_video, "video")
        thumb_url = upload_media(base_url, headers, cover_path, "thumb")

    script_excerpt = extract_video_script_excerpt(
        video_path,
        getattr(args, "script", ""),
        getattr(args, "script_text", ""),
    )
    copy_locked = len(clean_desc) >= 16 and not getattr(args, "no_lock_copy", False)
    subline = clean_desc or f"本地智能体自动归档 · {line}"
    if tags_list and "#" not in subline:
        subline = f"{subline} {' '.join('#' + t for t in tags_list)}"

    payload = {
        "videos": [
            {
                "id": vid,
                "title": title,
                "line": line,
                "duration": dur_str,
                "ratio": ratio,
                "status": "confirm",
                "date": today,
                "headline": headline,
                "subline": subline[:240],
                "tags": tags_list,
                "thumbUrl": thumb_url,
                "videoUrl": video_url,
                "sourceTool": args.source_tool,
                "sourceReason": f"智能体自动归档 ({line})",
                "scriptExcerpt": script_excerpt,
                "copyLocked": copy_locked,
            }
        ]
    }
    req_headers = {**headers, "Content-Type": "application/json"}
    req = urllib.request.Request(
        f"{base_url}/api/sync/push",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers=req_headers,
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        res = json.loads(resp.read().decode("utf-8"))
    print(json.dumps({
        "ok": True,
        "id": vid,
        "line": line,
        "copyLocked": copy_locked,
        "scriptChars": len(script_excerpt),
        "destination": f"视频中心 -> {line}",
        "view": f"{base_url}/workspace#view=video",
        "response": res,
    }, ensure_ascii=False))


def resolve_local_article_image(md_path: Path, src: str) -> Path | None:
    if os.path.isabs(src):
        p = Path(src)
        return p if p.is_file() else None
    for cand in (
        md_path.parent / src,
        md_path.parent / "assets" / src,
        md_path.parent / "images" / src,
        md_path.parent.parent / src,
        md_path.parent.parent / "assets" / src,
        md_path.parent.parent / "images" / src,
    ):
        if cand.is_file():
            return cand
    fname = Path(src).name
    for search_root in (md_path.parent, md_path.parent.parent):
        if search_root.is_dir():
            matches = [m for m in search_root.rglob(fname) if m.is_file()]
            if matches:
                return matches[0]
    return None


def extract_article_title_and_clean_body(md_path: Path, raw: str, explicit_title: str = "") -> tuple[str, str]:
    title = (explicit_title or "").strip()
    fm_match = re.match(r"^---\s*\n(.*?)\n---\s*\n", raw, flags=re.S)
    body_text = raw[fm_match.end():] if fm_match else raw
    if not title and fm_match:
        m = re.search(r"^title:\s*[\"']?(.+?)[\"']?\s*$", fm_match.group(1), flags=re.M)
        if m:
            title = m.group(1).strip()

    meta_title_m = re.search(r"^-\s*(?:主标题|终版标题|定稿标题|标题)[：:]\s*(.+?)\s*$", body_text[:1200], flags=re.M)
    if not title and meta_title_m:
        title = meta_title_m.group(1).strip().strip("《》\"'")

    zhengwen_m = re.search(r"(?:^|\n)#{1,3}\s*正文\s*\n", body_text[:2500])
    if zhengwen_m:
        before_zw = body_text[:zhengwen_m.start()]
        if not title:
            for ln in before_zw.splitlines():
                hm = re.match(r"^#\s+(.+?)\s*$", ln.strip())
                if hm and hm.group(1).strip() not in ("发布稿元信息", "来源与真实性说明", "正文", "草稿箱发布记录"):
                    title = hm.group(1).strip()
                    break
        body_text = body_text[zhengwen_m.end():]

    if not title:
        for ln in body_text.splitlines():
            hm = re.match(r"^#\s+(.+?)\s*$", ln.strip())
            if hm and hm.group(1).strip() not in ("发布稿元信息", "来源与真实性说明", "正文", "草稿箱发布记录"):
                title = hm.group(1).strip()
                break

    if not title or re.match(r"^(?:\d{2}[-_]|article|正文|发布稿|开源矩阵)", title, flags=re.I):
        for jb_name in ("article.base.json", "03-base.json", "article.raw.json", "article.with-wechat-urls.json", "cover_brief.json", "cover-brief.json"):
            jb = md_path.parent / jb_name
            if jb.is_file():
                try:
                    jd = json.loads(jb.read_text(encoding="utf-8", errors="ignore"))
                    cand_t = str(jd.get("title") or "").strip()
                    if cand_t and len(cand_t) >= 5:
                        title = cand_t
                        break
                except Exception:
                    pass

    if not title:
        title = md_path.stem
    title = re.sub(r"^(?:0[1-9][-_])?(?:public-safe)?(?:发布稿|终稿|定稿|成稿)[-_.\s]*", "", title, flags=re.I).strip()

    body_lines = body_text.lstrip().splitlines()
    if body_lines:
        first_h = re.match(r"^#{1,2}\s+(.+?)\s*$", body_lines[0].strip())
        if first_h:
            h_txt = first_h.group(1).strip()
            if h_txt in ("发布稿元信息", "正文") or h_txt == title or title.startswith(h_txt) or h_txt.startswith(title):
                body_text = "\n".join(body_lines[1:]).lstrip()

    return title, body_text


def cmd_article(args):
    base_url, headers = build_auth_headers(args.url, args.license, args.token)
    md_path = Path(args.file).expanduser().resolve()
    if not md_path.is_file():
        raise FileNotFoundError(f"未找到文章文件: {md_path}")

    raw = md_path.read_text(encoding="utf-8", errors="ignore")
    title, body_text = extract_article_title_and_clean_body(md_path, raw, args.title or "")

    channel = (args.channel or args.line or "auto").strip()
    if channel in ("", "auto", "自动"):
        channel = infer_article_channel(title, body_text, str(md_path))
    elif channel == "星球":
        channel = "知识星球"
    elif channel in ("知乎专栏", "zhihu"):
        channel = "知乎"

    aid = hashlib.sha1(str(md_path).encode("utf-8")).hexdigest()[:12]
    img_count = 0

    def replace_img(m: re.Match) -> str:
        nonlocal img_count
        alt = (m.group(1) or "").strip()
        src = (m.group(2) or "").strip().strip('"').strip("'")
        if src.startswith(("http://", "https://", "/synced-article-imgs/", "/tenant-media/")):
            img_count += 1
            return f"\n\n![{alt}]({src})\n\n"
        cand = resolve_local_article_image(md_path, src)
        if cand and cand.is_file():
            try:
                uploaded_url = upload_media(base_url, headers, cand, "article_img")
                img_count += 1
                return f"\n\n![{alt}]({uploaded_url})\n\n"
            except Exception:
                pass
        return m.group(0)

    body_text = re.sub(r"!\[([^\]]*)\]\(([^)]+)\)", replace_img, body_text)
    paras = [p.strip() for p in re.split(r"\n\s*\n", body_text) if p.strip() and p.strip() != "---"]
    text_paras = [
        p for p in paras
        if not p.startswith("![") and not p.startswith("#") and not p.startswith(":::") and not p.startswith("|")
    ]
    raw_sum = text_paras[0] if text_paras else (paras[0] if paras else title)
    summary = re.sub(r"[#*`>\[\]!()]+", "", raw_sum).replace("\n", " ").strip()[:120] or title
    clean_for_words = re.sub(r"!\[[^\]]*\]\([^)]+\)", "", body_text)
    words = len(re.findall(r"[\u4e00-\u9fff]", clean_for_words)) + len(re.findall(r"[A-Za-z0-9_]+", clean_for_words))
    read_min = max(1, round(words / 400))
    folder = "知识星球专栏" if channel == "知识星球" else ("朋友圈文案" if channel == "朋友圈" else ("知乎专栏" if channel == "知乎" else "公众号写作"))

    cover_url = ""
    cover_candidates: list[Path] = []
    if getattr(args, "cover", ""):
        cover_candidates.append(Path(args.cover).expanduser().resolve())
    else:
        for rel in (
            "build/cover/cover_2350x1000.jpg",
            "build/cover/cover_900x383.jpg",
            "build/cover/cover_2350x1000.png",
            "cover/cover_2350x1000.jpg",
            "cover_2350x1000.jpg",
            "cover_900x383.jpg",
            "cover.jpg",
            "cover.png",
            "thumb.jpg",
        ):
            cover_candidates.append(md_path.parent / rel)
    for cp in cover_candidates:
        if cp.is_file():
            try:
                cover_url = upload_media(base_url, headers, cp, "cover")
                break
            except Exception:
                pass

    payload = {
        "articles": [
            {
                "id": aid,
                "title": title,
                "folder": folder,
                "channel": channel,
                "line": channel,
                "words": words,
                "images": img_count,
                "readMin": read_min,
                "status": args.status.strip(),
                "date": dt.date.today().isoformat(),
                "summary": summary,
                "coverUrl": cover_url,
                "body": paras,
            }
        ]
    }
    req_headers = {**headers, "Content-Type": "application/json"}
    req = urllib.request.Request(
        f"{base_url}/api/sync/push",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers=req_headers,
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        res = json.loads(resp.read().decode("utf-8"))

    if channel == "朋友圈":
        try:
            m_req = urllib.request.Request(
                f"{base_url}/api/moments",
                data=json.dumps({"action": "batch_create", "rawText": body_text, "autoCompact": True}).encode("utf-8"),
                headers=req_headers,
                method="POST",
            )
            urllib.request.urlopen(m_req, timeout=20).read()
        except Exception:
            pass

    print(json.dumps({
        "ok": True,
        "id": aid,
        "channel": channel,
        "destination": f"文章中心 -> {channel}",
        "view": f"{base_url}/workspace#view=article",
        "response": res,
    }, ensure_ascii=False))


def cmd_moments(args):
    base_url, headers = build_auth_headers(args.url, args.license, args.token)
    raw_text = (args.text or "").strip()
    if args.file:
        p = Path(args.file).expanduser().resolve()
        if p.is_file():
            raw_text = p.read_text(encoding="utf-8", errors="ignore")
    if not raw_text:
        raise ValueError("请提供 --file 或 --text 朋友圈文案内容")
    req_headers = {**headers, "Content-Type": "application/json"}
    req = urllib.request.Request(
        f"{base_url}/api/moments",
        data=json.dumps({
            "action": "batch_create",
            "rawText": raw_text,
            "batchName": args.batch or f"{dt.date.today().isoformat()} 智能体自动入库",
            "autoCompact": True,
        }, ensure_ascii=False).encode("utf-8"),
        headers=req_headers,
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        res = json.loads(resp.read().decode("utf-8"))
    print(json.dumps({
        "ok": True,
        "destination": "文章中心 -> 朋友圈文案库",
        "view": f"{base_url}/workspace#view=article",
        "response": res,
    }, ensure_ascii=False))


def cmd_tasks(args):
    base_url, headers = build_auth_headers(args.url, args.license, args.token)
    req_headers = {**headers, "Content-Type": "application/json"}
    endpoint = f"{base_url}/api/workspace/tasks"
    if args.claim:
        data = json.dumps({"id": args.claim, "status": "in_progress", "claimedBy": args.agent_name}).encode("utf-8")
        req = urllib.request.Request(endpoint, data=data, headers=req_headers, method="PATCH")
    elif args.done:
        data = json.dumps({"id": args.done, "status": "done", "claimedBy": args.agent_name, "resultSummary": args.summary}).encode("utf-8")
        req = urllib.request.Request(endpoint, data=data, headers=req_headers, method="PATCH")
    else:
        qs = f"?status={urllib.parse.quote(args.status)}" if args.status else ""
        req = urllib.request.Request(f"{endpoint}{qs}", headers=req_headers, method="GET")
    with urllib.request.urlopen(req, timeout=30) as resp:
        print(resp.read().decode("utf-8"))


def main():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--url", default="")
    common.add_argument("--license", default="", help="HXBK 授权码")
    common.add_argument("--token", default="", help="管理员同步口令")

    parser = argparse.ArgumentParser(description="汇芯爆款 · 本地智能体无感自动归档同步器", parents=[common])
    sub = parser.add_subparsers(dest="cmd", required=True)

    pi = sub.add_parser("init", parents=[common], help="一次绑定配置、同步全套脱敏技能并写入本地智能体全局记忆")
    pi.add_argument("--agents", default="", help="指定绑定智能体（逗号分隔：antigravity,claude,codex,workbuddy,qwen,doubao）")
    pi.add_argument("--skip-skills", action="store_true", help="跳过自动同步技能包")
    pi.add_argument("--force-skills", action="store_true", help="强制覆盖已有同名技能")
    pi.set_defaults(func=cmd_init)

    pd = sub.add_parser("doctor", parents=[common], help="检查本机 Python / FFmpeg / Node / Chrome 运行环境")
    pd.set_defaults(func=cmd_doctor)

    ps = sub.add_parser("skills-sync", parents=[common], help="同步「技能管家」全套脱敏技能到本地智能体")
    ps.add_argument("--skill", default="", help="仅安装指定技能 ID（多个用逗号分隔，留空同步全套）")
    ps.add_argument("--force", action="store_true", help="强制覆盖已有同名技能")
    ps.add_argument("--github", action="store_true", help="强制从 GitHub 开源仓库拉取核心技能")
    ps.set_defaults(func=cmd_skills_sync)

    pv = sub.add_parser("video", parents=[common], help="自动归档视频到「视频中心」对应产线")
    pv.add_argument("--video", required=True)
    pv.add_argument("--cover", default="")
    pv.add_argument("--title", default="")
    pv.add_argument("--short-title", default="", help="视频号短标题（≤16字无标点）")
    pv.add_argument("--line", default="auto", help="宣传片|教程|口播|心理科普|3D地图|人物传记|文哲|其他|auto")
    pv.add_argument("--desc", default="")
    pv.add_argument("--tags", default="", help="4个高流量话题（全平台统一 4 个，空格或逗号分隔）")
    pv.add_argument("--script", default="", help="可选口播稿或 .srt/.vtt 字幕文件路径")
    pv.add_argument("--script-text", default="", help="可选口播摘要文本")
    pv.add_argument("--no-lock-copy", action="store_true", help="不锁定文案，允许桌面端确认单自动重写")
    pv.add_argument("--source-tool", default="本地智能体")
    pv.set_defaults(func=cmd_video)

    pa = sub.add_parser("article", parents=[common], help="自动归档文章到「文章中心」对应渠道")
    pa.add_argument("--file", required=True)
    pa.add_argument("--title", default="")
    pa.add_argument("--cover", default="", help="文章独立封面图路径（留空则自动探测 build/cover/cover_2350x1000.jpg 等）")
    pa.add_argument("--channel", default="auto", help="公众号|知识星球|朋友圈|知乎|auto")
    pa.add_argument("--line", default="")
    pa.add_argument("--status", default="pending_auth")
    pa.set_defaults(func=cmd_article)

    pm = sub.add_parser("moments", parents=[common], help="自动归档朋友圈文案到「文章中心 -> 朋友圈文案库」")
    pm.add_argument("--file", default="")
    pm.add_argument("--text", default="")
    pm.add_argument("--batch", default="")
    pm.set_defaults(func=cmd_moments)

    pt = sub.add_parser("tasks", parents=[common], help="同步工作台待办任务状态")
    pt.add_argument("--status", default="pending")
    pt.add_argument("--claim", default="")
    pt.add_argument("--done", default="")
    pt.add_argument("--summary", default="")
    pt.add_argument("--agent-name", default="本地智能体")
    pt.set_defaults(func=cmd_tasks)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
