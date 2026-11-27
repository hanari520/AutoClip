# -*- coding: utf-8 -*-
"""
FireRedASR2S (小红书开源) 子进程工作脚本
由 utils/firered_transcriber.py 通过 firered_env/Scripts/python.exe 调用。
支持 FireRedVAD + FireRedASR2-AED (1.1B) + FireRedPunc 一体化转写与句级时间戳输出。
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(PROJECT_ROOT, 'models', 'FireRedASR2S_src')
MODELS_ROOT = os.path.join(PROJECT_ROOT, 'models', 'FireRedASR2S')


def _ms_to_srt_ts(ms: int) -> str:
    ms = max(0, int(ms))
    h = ms // 3600000
    m = (ms % 3600000) // 60000
    s = (ms % 60000) // 1000
    rem = ms % 1000
    return f"{h:02d}:{m:02d}:{s:02d},{rem:03d}"


def _extract_wav_16k(input_media: str, wav_path: str) -> None:
    cmd = [
        'ffmpeg', '-y', '-i', input_media,
        '-vn', '-acodec', 'pcm_s16le', '-ar', '16000', '-ac', '1',
        wav_path,
    ]
    r = subprocess.run(
        cmd, capture_output=True, text=True, encoding='utf-8', errors='replace',
        creationflags=(subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0),
    )
    if r.returncode != 0 or not os.path.exists(wav_path):
        raise RuntimeError(f"FFmpeg 提取 16k WAV 失败: {(r.stderr or '')[-400:]}")


def _resolve_vad_dir(base_dir: str) -> str:
    # ModelScope FireRedTeam/FireRedVAD 的权重位于 VAD 子目录（或根目录）
    cand = os.path.join(base_dir, 'FireRedVAD', 'VAD')
    if os.path.isdir(cand):
        return cand
    return os.path.join(base_dir, 'FireRedVAD')


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description='FireRedASR2S Worker')
    parser.add_argument('--input', required=True, help='输入音视频路径')
    parser.add_argument('--output', required=True, help='输出 SRT 路径')
    parser.add_argument('--model-dir', default='FireRedASR2-AED', help='ASR 模型目录名 (默认 FireRedASR2-AED)')
    parser.add_argument('--device', default=None, help='cuda 或 cpu（默认自动检测）')
    parser.add_argument('--beam-size', type=int, default=3, help='Beam search 宽度')
    parser.add_argument('--no-punc', action='store_true', help='禁用标点恢复')
    args = parser.parse_args()

    if os.path.isdir(SRC_DIR) and SRC_DIR not in sys.path:
        sys.path.insert(0, SRC_DIR)

    import torch
    import torchaudio
    # Windows CUDA 版 torchaudio.functional.forced_align 仅注册 CPU 内核，
    # 推理仍在 GPU 执行，仅强制对齐步骤把张量搬到 CPU，避免回退为均匀切分时间戳
    _orig_forced_align = torchaudio.functional.forced_align

    def _cpu_safe_forced_align(log_probs, targets, *f_args, **f_kwargs):
        if getattr(log_probs, 'is_cuda', False) or getattr(targets, 'is_cuda', False) or getattr(log_probs, 'dtype', None) not in (torch.float32, torch.float64):
            log_probs = log_probs.detach().cpu().float()
            targets = targets.detach().cpu()
        return _orig_forced_align(log_probs, targets, *f_args, **f_kwargs)

    torchaudio.functional.forced_align = _cpu_safe_forced_align

    from fireredasr2s.fireredasr2 import FireRedAsr2Config
    from fireredasr2s.fireredasr2system import FireRedAsr2System, FireRedAsr2SystemConfig
    from fireredasr2s.fireredpunc import FireRedPuncConfig
    from fireredasr2s.fireredvad import FireRedVadConfig

    use_gpu = (args.device == 'cuda') if args.device else torch.cuda.is_available()
    print(f"[FireRed-Worker] Device: {'cuda' if use_gpu else 'cpu'} (torch={torch.__version__})", flush=True)

    vad_dir = _resolve_vad_dir(MODELS_ROOT)
    asr_dir = os.path.join(MODELS_ROOT, args.model_dir)
    punc_dir = os.path.join(MODELS_ROOT, 'FireRedPunc')

    if not os.path.isdir(asr_dir):
        raise FileNotFoundError(f"未找到 FireRedASR2 模型目录: {asr_dir}")

    enable_vad = os.path.isdir(vad_dir)
    enable_punc = (not args.no_punc) and os.path.isdir(punc_dir)

    t0 = time.time()
    with tempfile.TemporaryDirectory(prefix='firered_wav_') as tmpdir:
        wav_path = os.path.join(tmpdir, 'audio_16k.wav')
        _extract_wav_16k(args.input, wav_path)
        print(f"[FireRed-Worker] Audio extracted -> {wav_path}", flush=True)

        sys_cfg = FireRedAsr2SystemConfig(
            vad_model_dir=vad_dir,
            asr_type='aed',
            asr_model_dir=asr_dir,
            punc_model_dir=punc_dir,
            vad_config=FireRedVadConfig(use_gpu=False, speech_threshold=0.4, min_speech_frame=20, max_speech_frame=2000),
            asr_config=FireRedAsr2Config(
                use_gpu=use_gpu,
                use_half=use_gpu,
                beam_size=args.beam_size,
                return_timestamp=True,
                softmax_smoothing=1.25,
                aed_length_penalty=0.6,
            ),
            punc_config=FireRedPuncConfig(use_gpu=use_gpu),
            asr_batch_size=1,
            punc_batch_size=1,
            enable_vad=enable_vad,
            enable_lid=False,
            enable_punc=enable_punc,
        )
        print(f"[FireRed-Worker] Loading FireRedASR2S (VAD={enable_vad}, Punc={enable_punc})...", flush=True)
        system = FireRedAsr2System(sys_cfg)
        t_load = time.time() - t0
        print(f"[FireRed-Worker] Models loaded ({t_load:.1f}s), transcribing...", flush=True)

        result = system.process(wav_path, uttid='clip')
        sentences = result.get('sentences', [])

    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    srt_lines = []
    valid_count = 0
    for seg in sentences:
        text = str(seg.get('text', '')).strip()
        if not text:
            continue
        start_ms = int(seg.get('start_ms', 0))
        end_ms = max(start_ms + 100, int(seg.get('end_ms', start_ms + 500)))
        valid_count += 1
        srt_lines.append(f"{valid_count}\n{_ms_to_srt_ts(start_ms)} --> {_ms_to_srt_ts(end_ms)}\n{text}\n")

    out_path.write_text('\n'.join(srt_lines), encoding='utf-8')
    elapsed = time.time() - t0
    print(f"[FireRed-Worker] SRT written: {valid_count} cues ({elapsed:.1f}s) -> {out_path}", flush=True)
    print(json.dumps({
        'status': 'ok',
        'srt': str(out_path),
        'segments': valid_count,
        'transcribe_time': round(elapsed, 2),
    }, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
