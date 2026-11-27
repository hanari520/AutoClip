import json
import re
import os
from typing import Dict, List, Optional

# ================= 配置区域 =================
# 在这里填入你要处理的文件夹路径

TARGET_FOLDER = r""
# ===========================================

class FileBasedCorrector:
    def __init__(self, streamer_name: Optional[str] = None):
        """
        初始化纠错器
        streamer_name: 可选主播名；传入时会额外加载 configs/streamers/{name}.json 中的 asr_dict 专属词典
        """
        self.streamer_name = (streamer_name or "").strip()
        self.error_mapping = self._load_dictionary()
        if self.streamer_name:
            self._load_streamer_dictionary(self.streamer_name)
        
        # 按键长度降序排序，确保长词优先匹配
        self.sorted_keys = sorted(
            self.error_mapping.keys(),
            key=len,
            reverse=True
        )
        scope = f"（含主播 {self.streamer_name} 专属词典）" if self.streamer_name else ""
        print(f"[OK] 成功加载纠错字典{scope}，共 {len(self.sorted_keys)} 条规则。")

    def _load_streamer_dictionary(self, streamer_name: str) -> None:
        script_dir = os.path.dirname(os.path.abspath(__file__))
        project_root = os.path.dirname(script_dir)
        cfg_path = os.path.join(project_root, "configs", "streamers", f"{streamer_name}.json")
        if not os.path.exists(cfg_path):
            return
        try:
            with open(cfg_path, "r", encoding="utf-8-sig") as f:
                cfg = json.load(f)
            s_dict = cfg.get("asr_dict")
            if isinstance(s_dict, dict):
                for wrong, right in s_dict.items():
                    w = str(wrong).strip().replace("_", " ")
                    r = str(right).strip().replace("_", " ")
                    if w and r and w != r:
                        self.error_mapping[w] = r
        except Exception as e:
            print(f"[WARN] 加载主播 {streamer_name} 专属纠错词典失败: {e}")

    def _load_dictionary(self) -> Dict[str, str]:
        """读取txt文件并转为字典（含冲突检测）"""
        mapping = {}
        # 获取项目根目录的绝对路径，字典文件在 configs/ 下
        script_dir = os.path.dirname(os.path.abspath(__file__))
        project_root = os.path.dirname(script_dir)
        self.dict_path = os.path.join(project_root, "configs", "asr_dict.txt")
        
        if not os.path.exists(self.dict_path):
            print(f"[ERROR] 警告：找不到字典文件 {self.dict_path}，将使用空字典。")
            return mapping

        print(f"[INFO] 正在加载字典: {self.dict_path} ...")
        with open(self.dict_path, 'r', encoding='utf-8') as f:
            for line_num, line in enumerate(f, 1):
                line = line.strip()
                if not line or line.startswith('#'):
                    continue
                
                parts = line.split(maxsplit=1)
                if len(parts) == 2:
                    wrong, right = parts[0], parts[1]
                    # 处理英文空格占位符
                    wrong = wrong.replace('_', ' ')
                    right = right.replace('_', ' ')

                    # 冲突检测
                    if wrong in mapping:
                        existing = mapping[wrong]
                        if existing != right:
                            print(f"[WARN] [冲突警告] 第{line_num}行: '{wrong}' 此前定义为 -> '{existing}'，将被覆盖为 -> '{right}'")
                    
                    mapping[wrong] = right
        return mapping

    def correct_text(self, text: str) -> str:
        """执行纠错核心逻辑"""
        corrected_text = text
        count = 0
        for error in self.sorted_keys:
            correct = self.error_mapping[error]
            # 使用正则忽略大小写替换
            pattern = re.compile(re.escape(error), re.IGNORECASE)
            
            if pattern.search(corrected_text):
                new_text, n = pattern.subn(correct, corrected_text)
                corrected_text = new_text
                count += n
        return corrected_text

    def process_file(self, input_path: str, output_path: str = None) -> None:
        """处理单个文件"""
        if not os.path.exists(input_path):
            print(f"[ERROR] 错误：找不到文件 {input_path}")
            return

        if output_path is None:
            output_path = input_path

        print(f"[INFO] 正在处理: {os.path.basename(input_path)} ...")
        
        try:
            # 读取文件
            with open(input_path, "r", encoding="utf-8") as f:
                raw_text = f.read()
            
            # 执行纠错
            corrected_text = self.correct_text(raw_text)
            
            # 写入文件
            with open(output_path, "w", encoding="utf-8") as f:
                f.write(corrected_text)
            
            print(f"[OK] 完成！已保存至: {os.path.basename(output_path)}")
            
        except Exception as e:
            print(f"[ERROR] 处理文件 {os.path.basename(input_path)} 时出错: {e}")

    def process_folder(self, folder_path: str) -> None:
        """批量处理文件夹内的所有 txt 和 srt 文件"""
        if not os.path.exists(folder_path):
            print(f"[ERROR] 错误：找不到文件夹路径 {folder_path}")
            print(f"   请在代码顶部的 TARGET_FOLDER 处修改路径配置。")
            return

        print(f"\n[INFO] 开始扫描文件夹: {folder_path}")
        
        processed_count = 0
        # 获取文件夹内所有文件
        try:
            files = os.listdir(folder_path)
        except Exception as e:
            print(f"[ERROR] 无法读取文件夹: {e}")
            return

        for filename in files:
            # 检查文件后缀（不区分大小写）
            if filename.lower().endswith(('.txt', '.srt')):
                full_path = os.path.join(folder_path, filename)
                
                # 排除掉字典文件本身（防止误操作，虽然一般字典不放在这里）
                if os.path.abspath(full_path) == os.path.abspath(self.dict_path):
                    continue
                
                # 执行处理（output_path=full_path 表示直接覆盖原文件）
                self.process_file(full_path, output_path=full_path)
                processed_count += 1
        
        print("-" * 30)
        print(f"[OK] 批量处理结束，共处理了 {processed_count} 个文件。")

if __name__ == "__main__":
    # 实例化
    corrector = FileBasedCorrector()
    
    # 批量处理
    print("-" * 30)
    # 直接使用顶部的全局配置变量
    corrector.process_folder(TARGET_FOLDER)
    print("-" * 30)