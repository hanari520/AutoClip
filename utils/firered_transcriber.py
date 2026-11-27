# -*- coding: utf-8 -*-
"""
FireRedASR2S (小红书开源) 字幕识别模块（外壳）
通过项目内独立虚拟环境 firered_env 的 Python 子进程调用 utils/_firered_asr_worker.py。

用法:
    transcriber = FireRedTranscriber()
    result = transcriber.transcribe_video('video.mp4', 'output.srt', language='zh')
"""
import json
import os
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VENV_SITE = os.path.join(PROJECT_ROOT, 'firered_env', 'Lib', 'site-packages')
WORKER = os.path.join(PROJECT_ROOT, 'utils', '_firered_asr_worker.py')
FFMPEG_BIN = os.environ.get('AUTOCLIP_FFMPEG_BIN', '')
DEFAULT_MODEL = 'FireRedASR2-AED'


class FireRedTranscriber:
    """FireRedASR2S 转录器（子进程外骨骼）"""

    def __init__(self, model_name=DEFAULT_MODEL, device=None, beam_size=3):
        self.model_name = model_name or DEFAULT_MODEL
        self.device = device
        self.beam_size = int(beam_size or 3)
        self._check_env()

    def _check_env(self):
        if not os.path.isdir(VENV_SITE):
            raise RuntimeError(
                f"FireRed 依赖目录未找到: {VENV_SITE}\n"
                f"请先安装 FireRedASR2S 依赖到 firered_env/Lib/site-packages"
            )
        if not os.path.exists(WORKER):
            raise RuntimeError(f"FireRed worker 未找到: {WORKER}")

    def transcribe_video(self, video_path, output_srt_path=None, language="zh",
                         verbose=False, punc_enabled=True):
        """转录视频为 SRT 字幕（VAD + FireRedASR2-AED + FireRedPunc 句级时间戳）"""
        video_path = Path(video_path)
        if not video_path.exists():
            raise FileNotFoundError(f"视频文件不存在: {video_path}")

        if output_srt_path is None:
            output_srt_path = video_path.with_suffix('.srt')
        else:
            output_srt_path = Path(output_srt_path)

        cmd = [
            sys.executable, WORKER,
            '--input', str(video_path),
            '--output', str(output_srt_path),
            '--model-dir', self.model_name,
            '--beam-size', str(self.beam_size),
        ]
        if self.device:
            cmd.extend(['--device', self.device])
        if not punc_enabled:
            cmd.append('--no-punc')

        env = dict(os.environ)
        env['PYTHONUNBUFFERED'] = '1'
        env['PYTHONIOENCODING'] = 'utf-8'
        prev_pp = env.get('PYTHONPATH', '')
        env['PYTHONPATH'] = VENV_SITE + (os.pathsep + prev_pp if prev_pp else '')
        if os.path.isdir(FFMPEG_BIN):
            env['PATH'] = FFMPEG_BIN + os.pathsep + env.get('PATH', '')

        print(f"[FireRedASR2S] 模型: {self.model_name}")
        print(f"[FireRedASR2S] 输入: {video_path.name}")

        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding='utf-8',
            errors='replace',
            env=env,
            creationflags=(subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0),
        )

        result_json = None
        all_lines = []
        for line in proc.stdout:
            line = line.strip()
            all_lines.append(line)
            if not line:
                continue
            if verbose or line.startswith('[FireRed-Worker]'):
                print(f"  {line}")
            if line.startswith('{') and '"status"' in line:
                try:
                    result_json = json.loads(line)
                except Exception:
                    pass

        proc.wait()
        if proc.returncode != 0 or not result_json or result_json.get('status') != 'ok':
            tail = '\n'.join(all_lines[-20:])
            raise RuntimeError(
                f"FireRed worker 异常退出 (code={proc.returncode})\n"
                f"  最后输出:\n{tail}"
            )
        return result_json
